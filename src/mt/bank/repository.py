"""Bank repository: items and their status events (D9).

The caller owns the transaction (`with session.begin(): ...`).
"""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from mt.bank.models import ItemRow, ItemStatusEventRow
from mt.domain import Item, ItemStatus


class UpsertOutcome(StrEnum):
    INSERTED = "inserted"
    UPDATED = "updated"
    UNCHANGED = "unchanged"
    SKIPPED = "skipped"


@dataclass(frozen=True)
class UpsertResult:
    outcome: UpsertOutcome
    status: ItemStatus  # the item's status in the database after the call


@dataclass(frozen=True)
class StatusEvent:
    item_id: UUID
    from_status: ItemStatus | None
    to_status: ItemStatus
    subject: str
    at: datetime


class ItemRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, item_id: UUID) -> Item | None:
        row = self.session.get(ItemRow, item_id)
        return None if row is None else _to_item(row)

    def list_published(self) -> list[Item]:
        rows = self.session.scalars(
            select(ItemRow).where(ItemRow.status == ItemStatus.PUBLISHED.value).order_by(ItemRow.id)
        )
        return [_to_item(r) for r in rows]

    def statuses(self, item_ids: list[UUID]) -> dict[UUID, ItemStatus]:
        """Current status of each id that exists in the database."""
        rows = self.session.execute(
            select(ItemRow.id, ItemRow.status).where(ItemRow.id.in_(item_ids))
        )
        return {item_id: ItemStatus(status) for item_id, status in rows}

    def count(self) -> int:
        return self.session.scalar(select(func.count()).select_from(ItemRow)) or 0

    def status_events(self, item_id: UUID) -> list[StatusEvent]:
        rows = self.session.scalars(
            select(ItemStatusEventRow)
            .where(ItemStatusEventRow.item_id == item_id)
            .order_by(ItemStatusEventRow.id)
        )
        return [
            StatusEvent(
                item_id=r.item_id,
                from_status=None if r.from_status is None else ItemStatus(r.from_status),
                to_status=ItemStatus(r.to_status),
                subject=r.subject,
                at=r.at,
            )
            for r in rows
        ]

    def upsert_published(self, item: Item, subject: str) -> UpsertResult:
        """Import rule (D9, MT-M2).

        - New id: insert as `published` and log `None -> published` by `subject`.
        - Existing and `published`: update the content if it differs. No event.
        - Existing with another status: leave the row untouched (SKIPPED).
        The `status` of `item` itself is ignored.
        """
        values = _to_values(item, ItemStatus.PUBLISHED)
        row = self.session.get(ItemRow, item.id, with_for_update=True)
        if row is None:
            self.session.add(ItemRow(**values))
            self.session.flush()  # the event's foreign key needs the item row first
            self.session.add(
                ItemStatusEventRow(
                    item_id=item.id,
                    from_status=None,
                    to_status=ItemStatus.PUBLISHED.value,
                    subject=subject,
                )
            )
            self.session.flush()
            return UpsertResult(UpsertOutcome.INSERTED, ItemStatus.PUBLISHED)
        if row.status != ItemStatus.PUBLISHED.value:
            return UpsertResult(UpsertOutcome.SKIPPED, ItemStatus(row.status))
        changed = {k: v for k, v in values.items() if getattr(row, k) != v}
        if not changed:
            return UpsertResult(UpsertOutcome.UNCHANGED, ItemStatus.PUBLISHED)
        for key, value in changed.items():
            setattr(row, key, value)
        self.session.flush()
        return UpsertResult(UpsertOutcome.UPDATED, ItemStatus.PUBLISHED)


def _to_values(item: Item, status: ItemStatus) -> dict[str, Any]:
    return {
        "id": item.id,
        "external_id": item.external_id,
        "kind": item.kind.value,
        "category": item.category.value,
        "sections": list(item.sections),
        "difficulty": item.difficulty,
        "body_latex": item.body_latex,
        "answer_latex": item.answer_latex,
        "assets": list(item.assets),
        "source": item.source,
        "license": item.license,
        "status": status.value,
    }


def _to_item(row: ItemRow) -> Item:
    return Item.model_validate(
        {
            "id": row.id,
            "external_id": row.external_id,
            "kind": row.kind,
            "category": row.category,
            "sections": row.sections,
            "difficulty": row.difficulty,
            "body_latex": row.body_latex,
            "answer_latex": row.answer_latex,
            "assets": row.assets,
            "source": row.source,
            "license": row.license,
            "status": row.status,
        }
    )
