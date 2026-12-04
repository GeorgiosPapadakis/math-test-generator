from typing import Any
from uuid import UUID

import pytest
from pydantic import ValidationError

from mt.domain import Item, ItemCategory, ItemKind, ItemStatus


def item_data(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": "00000000-0000-4000-8000-000000000001",
        "external_id": None,
        "kind": "exercise",
        "category": "theme_4",
        "sections": ["3.1", "E.2"],
        "difficulty": 1,
        "body_latex": "[FIXTURE] $x+1=2$",
        "answer_latex": None,
        "assets": [],
        "source": "test",
        "license": "own",
        "status": "published",
    }
    data.update(overrides)
    return data


def test_valid_item_parses_all_fields() -> None:
    item = Item.model_validate(item_data())
    assert item.id == UUID("00000000-0000-4000-8000-000000000001")
    assert item.kind is ItemKind.EXERCISE
    assert item.category is ItemCategory.THEME_4
    assert item.status is ItemStatus.PUBLISHED
    assert item.difficulty == 1


def test_chapters_are_computed_and_never_serialized() -> None:
    item = Item.model_validate(item_data(sections=["3.1", "3.2", "E.2", "12.1"]))
    assert item.chapters == frozenset({"3", "E", "12"})
    dumped = item.model_dump()
    assert "chapters" not in dumped
    assert "chapters" not in item.model_dump_json()
    assert set(dumped) == set(item_data())


def test_own_item_may_have_answer() -> None:
    item = Item.model_validate(item_data(category="own", kind="proof", answer_latex="QED"))
    assert item.answer_latex == "QED"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("kind", "essay"),
        ("category", "theme_3"),
        ("status", "archived"),
        ("difficulty", 0),
        ("difficulty", 4),
        ("difficulty", True),
        ("difficulty", "2"),
        ("sections", []),
        ("sections", ["3"]),
        ("sections", ["3.0"]),
        ("sections", ["Ε.1"]),  # Greek capital Epsilon, not ASCII E
        ("sections", ["0.1"]),
        ("sections", ["3.1.2"]),
        ("sections", [3.1]),
        ("body_latex", ""),
        ("body_latex", "  \n"),
        ("source", ""),
        ("license", ""),
        ("id", "not-a-uuid"),
    ],
)
def test_invalid_field_is_rejected(field: str, value: Any) -> None:
    with pytest.raises(ValidationError):
        Item.model_validate(item_data(**{field: value}))


def test_answer_on_bank_category_is_rejected() -> None:
    with pytest.raises(ValidationError, match="answer_latex"):
        Item.model_validate(item_data(category="theme_2", answer_latex="x=1"))


def test_unknown_field_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Item.model_validate(item_data(chapters=["3"]))


def test_missing_required_field_is_rejected() -> None:
    data = item_data()
    del data["license"]
    with pytest.raises(ValidationError):
        Item.model_validate(data)
