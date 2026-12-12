"""Exam template D1 and the Selection type."""

from uuid import UUID

import pytest
from pydantic import ValidationError

from mt.domain import TB1_EXAM, ExamSpec, ItemCategory, ItemKind, Selection, Slot, Theme
from tests.factories import make_item


def slot(name: str) -> Slot:
    return next(s for s in TB1_EXAM.slots if s.name == name)


def test_tb1_template_matches_d1() -> None:
    shape = [(s.name, s.theme, s.count) for s in TB1_EXAM.slots]
    assert shape == [
        ("A-objective", Theme.A, 5),
        ("A-proof", Theme.A, 1),
        ("B", Theme.B, 1),
        ("C", Theme.C, 1),
        ("D", Theme.D, 1),
    ]
    assert slot("A-objective").kind is ItemKind.TRUE_FALSE
    assert slot("A-proof").kind is ItemKind.PROOF
    assert slot("B").category is ItemCategory.THEME_2


@pytest.mark.parametrize(
    ("difficulty", "in_c", "in_d"),
    [(1, True, False), (2, False, True), (3, False, True), (None, False, True)],
)
def test_theme_4_difficulty_splits_c_and_d(difficulty: int | None, in_c: bool, in_d: bool) -> None:
    item = make_item(1, kind="exercise", category="theme_4", difficulty=difficulty)
    assert slot("C").matches(item) is in_c
    assert slot("D").matches(item) is in_d


def test_slot_filters_category_and_kind() -> None:
    theme_2 = make_item(1, kind="exercise", category="theme_2")
    assert slot("B").matches(theme_2)
    assert not slot("C").matches(theme_2)
    assert not slot("A-proof").matches(theme_2)


def test_slot_names_must_be_unique() -> None:
    s = Slot(name="x", theme=Theme.A, count=1)
    with pytest.raises(ValidationError, match="unique"):
        ExamSpec(name="bad", slots=(s, s))


def test_selection_json_round_trip() -> None:
    sel = Selection.model_validate(
        {"seed": 7, "slots": [{"slot": "B", "theme": "B", "item_ids": [str(UUID(int=3))]}]}
    )
    assert Selection.model_validate_json(sel.model_dump_json()) == sel
    assert sel.item_ids == [UUID(int=3)]
