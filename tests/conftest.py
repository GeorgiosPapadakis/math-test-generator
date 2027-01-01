import os
import time
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import uuid4

import httpx
import pytest
from alembic import command
from alembic.config import Config
from hypothesis import settings
from sqlalchemy import URL, Connection, Engine, create_engine, text
from sqlalchemy.orm import Session

from mt.bank.db import database_url, make_engine
from mt.render import HttpRenderer, RenderSettings
from mt.storage import S3Settings, s3_client, wait_ready

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_ITEMS = REPO_ROOT / "fixtures" / "items"

# CI sets HYPOTHESIS_PROFILE=ci. Locally the default profile runs.
settings.register_profile("ci", deadline=None, max_examples=200, print_blob=True)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "default"))


@pytest.fixture
def repo_root() -> Path:
    return REPO_ROOT


# --- Postgres (integration) -------------------------------------------------------
# Tests use their own database `mt_test` on the Compose server, recreated once per
# session, so the development database `mt` is never touched.


def recreate_database(name: str) -> URL:
    base = database_url()
    admin = create_engine(base.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    admin.dispose()
    return base.set(database=name)


def alembic_config(connection: Connection) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", "mt.bank:migrations")
    cfg.attributes["connection"] = connection
    return cfg


@pytest.fixture(scope="session")
def test_db_url() -> URL:
    return recreate_database("mt_test")


@pytest.fixture(scope="session")
def engine(test_db_url: URL) -> Iterator[Engine]:
    eng = make_engine(test_db_url)
    with eng.begin() as conn:
        command.upgrade(alembic_config(conn), "head")
    yield eng
    eng.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE item_status_events, items"))
    with Session(engine) as s:
        yield s


# --- SeaweedFS S3 (integration) ---------------------------------------------------
# Each test gets a throw-away bucket, deleted afterwards.


@pytest.fixture(scope="session")
def s3() -> "S3Client":
    client = s3_client(S3Settings.from_env())
    wait_ready(client, timeout_s=60)
    return client


@pytest.fixture
def bucket(s3: "S3Client") -> Iterator[str]:
    name = f"test-{uuid4().hex[:12]}"
    s3.create_bucket(Bucket=name)
    yield name
    empty_and_delete_bucket(s3, name)


def empty_and_delete_bucket(client: "S3Client", name: str) -> None:
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=name):
        for obj in page.get("Contents", []):
            client.delete_object(Bucket=name, Key=obj["Key"])
    client.delete_bucket(Bucket=name)


# --- LaTeX worker (integration) ---------------------------------------------------
# Reached through the dev/CI gateway on 127.0.0.1 (MT-M3 decision E1).


@pytest.fixture(scope="session")
def render_settings() -> RenderSettings:
    return RenderSettings.from_env()


@pytest.fixture(scope="session")
def renderer(render_settings: RenderSettings) -> Iterator[HttpRenderer]:
    url = render_settings.base_url.rstrip("/") + "/healthz"
    deadline = time.monotonic() + 120
    while True:
        try:
            if httpx.get(url, timeout=3).status_code == 200:
                break
        except httpx.HTTPError:
            pass
        if time.monotonic() > deadline:
            pytest.fail(f"LaTeX worker not healthy at {url}; is Compose up?")
        time.sleep(1)
    r = HttpRenderer(render_settings)
    yield r
    r.close()
