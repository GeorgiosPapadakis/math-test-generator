"""`ItemRepository` and the table constraints (integration)."""

from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from mt.bank.repository import ItemRepository, UpsertOutcome
from mt.domain import Item, ItemStatus
from tests.factories import make_item

pytestmark = pytest.mark.integration


def upsert(session: Session, item: Item, subject: str = "giorgos") -> UpsertOutcome:
    with session.begin():
        return ItemRepository(session).upsert_published(item, subject).outcome


def set_status(session: Session, item_id: UUID, status: str) -> None:
    with session.begin():
        session.execute(
            text("UPDATE items SET status = :s WHERE id = :i"), {"s": status, "i": item_id}
        )


def test_round_trip_keeps_every_field_and_sets_published(session: Session) -> None:
    item = make_item(
        1,
        external_id="ext-1",
        kind="exercise",
        category="theme_4",
        sections=["3.1", "E.2"],
        difficulty=2,
        assets=[f"items/{UUID(int=1)}/fig.png"],
        status="draft",  # ignored by the import rule
    )
    assert upsert(session, item) is UpsertOutcome.INSERTED
    own = make_item(2, answer_latex="QED")
    upsert(session, own)

    repo = ItemRepository(session)
    assert repo.get(item.id) == item.model_copy(update={"status": ItemStatus.PUBLISHED})
    assert repo.get(own.id) == own
    assert repo.get(UUID(int=99)) is None


def test_insert_logs_one_event(session: Session) -> None:
    upsert(session, make_item(1), subject="tester")
    events = ItemRepository(session).status_events(UUID(int=1))
    assert [(e.from_status, e.to_status, e.subject) for e in events] == [
        (None, ItemStatus.PUBLISHED, "tester")
    ]
    assert events[0].at is not None


def test_identical_upsert_is_unchanged_without_event(session: Session) -> None:
    upsert(session, make_item(1))
    assert upsert(session, make_item(1)) is UpsertOutcome.UNCHANGED
    assert len(ItemRepository(session).status_events(UUID(int=1))) == 1


def test_changed_content_is_updated_without_event(session: Session) -> None:
    upsert(session, make_item(1))
    assert upsert(session, make_item(1, body_latex="[FIXTURE] new")) is UpsertOutcome.UPDATED
    repo = ItemRepository(session)
    got = repo.get(UUID(int=1))
    assert got is not None
    assert got.body_latex == "[FIXTURE] new"
    assert len(repo.status_events(UUID(int=1))) == 1


@pytest.mark.parametrize("status", ["draft", "verified", "retired"])
def test_non_published_item_is_skipped_and_untouched(session: Session, status: str) -> None:
    upsert(session, make_item(1))
    set_status(session, UUID(int=1), status)
    with session.begin():
        result = ItemRepository(session).upsert_published(
            make_item(1, body_latex="[FIXTURE] new"), "giorgos"
        )
    assert (result.outcome, result.status) == (UpsertOutcome.SKIPPED, ItemStatus(status))
    got = ItemRepository(session).get(UUID(int=1))
    assert got is not None
    assert (got.body_latex, got.status) == ("[FIXTURE] item 1", ItemStatus(status))


def test_list_published_and_statuses(session: Session) -> None:
    for n in (3, 1, 2):
        upsert(session, make_item(n))
    set_status(session, UUID(int=2), "retired")
    repo = ItemRepository(session)
    assert [i.id for i in repo.list_published()] == [UUID(int=1), UUID(int=3)]
    assert repo.statuses([UUID(int=2), UUID(int=3), UUID(int=9)]) == {
        UUID(int=2): ItemStatus.RETIRED,
        UUID(int=3): ItemStatus.PUBLISHED,
    }
    assert repo.count() == 3


def test_external_id_is_unique_when_set(session: Session) -> None:
    upsert(session, make_item(1))
    upsert(session, make_item(2))  # two NULL external ids are fine
    upsert(session, make_item(3, external_id="TT-1"))
    with pytest.raises(IntegrityError, match="uq_items_external_id"):
        upsert(session, make_item(4, external_id="TT-1"))


ROW: dict[str, Any] = {
    "id": "00000000-0000-4000-8000-000000000009",
    "kind": "exercise",
    "category": "theme_4",
    "sections": ["3.1"],
    "difficulty": 1,
    "answer": None,
    "status": "published",
}


@pytest.mark.parametrize(
    ("field", "value", "constraint"),
    [
        ("kind", "essay", "ck_items_kind"),
        ("category", "theme_3", "ck_items_category"),
        ("status", "archived", "ck_items_status"),
        ("difficulty", 4, "ck_items_difficulty"),
        ("sections", [], "ck_items_sections"),
        ("answer", "x", "ck_items_answer_own_only"),
    ],
)
def test_table_checks_reject_bad_rows(
    session: Session, field: str, value: Any, constraint: str
) -> None:
    params = {**ROW, field: value}
    with pytest.raises(IntegrityError, match=constraint), session.begin():
        session.execute(
            text(
                "INSERT INTO items (id, kind, category, sections, difficulty, body_latex,"
                " answer_latex, assets, source, license, status) VALUES (:id, :kind,"
                " :category, CAST(:sections AS text[]), :difficulty, 'b', :answer,"
                " '{}', 's', 'own', :status)"
            ),
            params,
        )


def test_control_valid_row_passes_the_checks(session: Session) -> None:
    # Control for the test above: the same insert with good values succeeds.
    with session.begin():
        session.execute(
            text(
                "INSERT INTO items (id, kind, category, sections, difficulty, body_latex,"
                " answer_latex, assets, source, license, status) VALUES (:id, :kind,"
                " :category, CAST(:sections AS text[]), :difficulty, 'b', :answer,"
                " '{}', 's', 'own', :status)"
            ),
            ROW,
        )
    assert ItemRepository(session).count() == 1
