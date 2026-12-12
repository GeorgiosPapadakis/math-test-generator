"""Tables for the bank (architecture section 5): `items` and `item_status_events`.

`items` stores Item schema v1 (MT-I1). The derived `chapters` is never stored.
Enum values are `text` with CHECK constraints built from the domain enums.
"""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    MetaData,
    SmallInteger,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from mt.domain import ItemCategory, ItemKind, ItemStatus

NAMING = {
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def one_of(column: str, enum: type[StrEnum]) -> str:
    values = ", ".join(f"'{v.value}'" for v in enum)
    return f"{column} IN ({values})"


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


class ItemRow(Base):
    __tablename__ = "items"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    external_id: Mapped[str | None] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(Text)
    sections: Mapped[list[str]] = mapped_column(ARRAY(Text))
    difficulty: Mapped[int | None] = mapped_column(SmallInteger)
    body_latex: Mapped[str] = mapped_column(Text)
    answer_latex: Mapped[str | None] = mapped_column(Text)
    assets: Mapped[list[str]] = mapped_column(ARRAY(Text))
    source: Mapped[str] = mapped_column(Text)
    license: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint(one_of("kind", ItemKind), name="kind"),
        CheckConstraint(one_of("category", ItemCategory), name="category"),
        CheckConstraint(one_of("status", ItemStatus), name="status"),
        CheckConstraint("difficulty BETWEEN 1 AND 3", name="difficulty"),
        CheckConstraint("cardinality(sections) >= 1", name="sections"),
        CheckConstraint("answer_latex IS NULL OR category = 'own'", name="answer_own_only"),
        Index("ix_items_status", "status"),
        Index(
            "uq_items_external_id",
            "external_id",
            unique=True,
            postgresql_where=text("external_id IS NOT NULL"),
        ),
    )


class ItemStatusEventRow(Base):
    __tablename__ = "item_status_events"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    item_id: Mapped[UUID] = mapped_column(ForeignKey("items.id"), index=True)
    from_status: Mapped[str | None] = mapped_column(Text)
    to_status: Mapped[str] = mapped_column(Text)
    subject: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint(one_of("to_status", ItemStatus), name="to_status"),
        CheckConstraint(
            f"from_status IS NULL OR {one_of('from_status', ItemStatus)}", name="from_status"
        ),
    )
