"""Alembic environment. Online mode only.

The URL comes from `mt.bank.db.database_url()` unless the caller passes an open
connection in `config.attributes["connection"]` (the tests do).
"""

from alembic import context
from sqlalchemy import Connection

from mt.bank.db import make_engine
from mt.bank.models import Base


def run(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    raise RuntimeError("offline (--sql) migrations are not supported")

given = context.config.attributes.get("connection")
if given is not None:
    run(given)
else:
    with make_engine().connect() as conn:
        run(conn)
