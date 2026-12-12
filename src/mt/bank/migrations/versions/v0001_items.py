"""Create items and item_status_events (MT-M2).

Revision ID: 0001
Revises:
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KINDS = "'proof', 'true_false', 'objective', 'exercise'"
CATEGORIES = "'theme_2', 'theme_4', 'own'"
STATUSES = "'draft', 'verified', 'published', 'retired'"


def upgrade() -> None:
    op.create_table(
        "items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("external_id", sa.Text(), nullable=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("sections", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("difficulty", sa.SmallInteger(), nullable=True),
        sa.Column("body_latex", sa.Text(), nullable=False),
        sa.Column("answer_latex", sa.Text(), nullable=True),
        sa.Column("assets", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("license", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.CheckConstraint(f"kind IN ({KINDS})", name="ck_items_kind"),
        sa.CheckConstraint(f"category IN ({CATEGORIES})", name="ck_items_category"),
        sa.CheckConstraint(f"status IN ({STATUSES})", name="ck_items_status"),
        sa.CheckConstraint("difficulty BETWEEN 1 AND 3", name="ck_items_difficulty"),
        sa.CheckConstraint("cardinality(sections) >= 1", name="ck_items_sections"),
        sa.CheckConstraint(
            "answer_latex IS NULL OR category = 'own'", name="ck_items_answer_own_only"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_items"),
    )
    op.create_index("ix_items_status", "items", ["status"])
    op.create_index(
        "uq_items_external_id",
        "items",
        ["external_id"],
        unique=True,
        postgresql_where=sa.text("external_id IS NOT NULL"),
    )
    op.create_table(
        "item_status_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("from_status", sa.Text(), nullable=True),
        sa.Column("to_status", sa.Text(), nullable=False),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(f"to_status IN ({STATUSES})", name="ck_item_status_events_to_status"),
        sa.CheckConstraint(
            f"from_status IS NULL OR from_status IN ({STATUSES})",
            name="ck_item_status_events_from_status",
        ),
        sa.ForeignKeyConstraint(
            ["item_id"], ["items.id"], name="fk_item_status_events_item_id_items"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_item_status_events"),
    )
    op.create_index("ix_item_status_events_item_id", "item_status_events", ["item_id"])


def downgrade() -> None:
    op.drop_index("ix_item_status_events_item_id", table_name="item_status_events")
    op.drop_table("item_status_events")
    op.drop_index("uq_items_external_id", table_name="items")
    op.drop_index("ix_items_status", table_name="items")
    op.drop_table("items")
