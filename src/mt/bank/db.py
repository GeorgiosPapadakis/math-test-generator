"""Database connection settings for the bank.

`MT_DATABASE_URL` wins. Without it, the URL matches `infra/compose/compose.yaml`
(user `mt`, database `mt`, `MT_POSTGRES_PASSWORD`, `MT_POSTGRES_PORT`).
"""

import os
from collections.abc import Mapping

from sqlalchemy import URL, Engine, create_engine, make_url


def database_url(env: Mapping[str, str] = os.environ) -> URL:
    if "MT_DATABASE_URL" in env:
        return make_url(env["MT_DATABASE_URL"])
    return URL.create(
        "postgresql+psycopg",
        username="mt",
        password=env.get("MT_POSTGRES_PASSWORD", "mt-dev-only"),
        host="127.0.0.1",
        port=int(env.get("MT_POSTGRES_PORT", "5432")),
        database="mt",
    )


def make_engine(url: URL | str | None = None) -> Engine:
    return create_engine(url if url is not None else database_url(), pool_pre_ping=True)
