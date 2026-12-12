"""Alembic migrations match the models; downgrade and upgrade both work (integration)."""

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine, inspect

from mt.bank.db import database_url
from mt.bank.models import Base
from tests.conftest import alembic_config

pytestmark = pytest.mark.integration


def test_migrations_match_the_models(engine: Engine) -> None:
    with engine.connect() as conn:
        assert compare_metadata(MigrationContext.configure(conn), Base.metadata) == []


def test_items_table_has_no_chapters_column(engine: Engine) -> None:
    columns = {c["name"] for c in inspect(engine).get_columns("items")}
    assert "chapters" not in columns
    assert {"sections", "assets", "status", "difficulty"} <= columns


def test_downgrade_to_base_and_back(engine: Engine) -> None:
    with engine.begin() as conn:
        command.downgrade(alembic_config(conn), "base")
    assert set(inspect(engine).get_table_names()) == {"alembic_version"}
    with engine.begin() as conn:
        command.upgrade(alembic_config(conn), "head")
    assert {"items", "item_status_events"} <= set(inspect(engine).get_table_names())


def test_database_url_defaults_match_compose() -> None:
    url = database_url({})
    assert url.render_as_string(hide_password=False) == (
        "postgresql+psycopg://mt:mt-dev-only@127.0.0.1:5432/mt"
    )
    assert database_url({"MT_POSTGRES_PORT": "6543"}).port == 6543
    assert database_url({"MT_DATABASE_URL": "postgresql+psycopg://u@h/d"}).database == "d"
