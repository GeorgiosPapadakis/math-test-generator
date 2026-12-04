"""The committed fixtures are valid and each chapter alone fills every TB-1 slot (D1)."""

from collections.abc import Callable
from pathlib import Path

import pytest

from mt.bank.folders import load_items
from mt.domain import Item, ItemCategory, ItemKind, ItemStatus

Slot = Callable[[Item], bool]

# Minimum items per chapter, so one chapter alone fills one exam (D1 template).
SLOTS: dict[str, tuple[int, Slot]] = {
    "A objective (true_false)": (6, lambda i: i.kind is ItemKind.TRUE_FALSE),
    "A proof": (2, lambda i: i.kind is ItemKind.PROOF),
    "B theme_2": (2, lambda i: i.category is ItemCategory.THEME_2),
    "C theme_4 difficulty 1": (
        2,
        lambda i: i.category is ItemCategory.THEME_4 and i.difficulty == 1,
    ),
    "D theme_4 difficulty 2-3": (
        2,
        lambda i: i.category is ItemCategory.THEME_4 and i.difficulty in (2, 3),
    ),
}


@pytest.fixture(scope="module")
def items() -> list[Item]:
    root = Path(__file__).resolve().parents[1] / "fixtures" / "items"
    return [li.item for li in load_items(root)]


def test_all_fixtures_load(items: list[Item]) -> None:
    assert len(items) == 28


def test_fixtures_are_synthetic_own_and_published(items: list[Item]) -> None:
    for item in items:
        assert item.license == "own"
        assert item.external_id is None
        assert item.status is ItemStatus.PUBLISHED
        assert item.body_latex.startswith("[FIXTURE] ")


@pytest.mark.parametrize("chapter", ["2", "3"])
@pytest.mark.parametrize("slot", list(SLOTS))
def test_each_chapter_fills_every_slot(items: list[Item], chapter: str, slot: str) -> None:
    minimum, matches = SLOTS[slot]
    count = sum(1 for i in items if chapter in i.chapters and matches(i))
    assert count >= minimum, f"chapter {chapter}, slot {slot}: {count} < {minimum}"
