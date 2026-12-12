"""Selector examples: the committed fixtures and each rule of `mt.selector.select`."""

from pathlib import Path
from uuid import UUID

import pytest

from mt.bank.folders import load_items
from mt.domain import TB1_EXAM, Constraints, Item, ItemStatus
from mt.selector import InvalidPinError, UnfillableSlotError, select
from tests.factories import full_bank, make_item


@pytest.fixture(scope="module")
def fixtures() -> list[Item]:
    root = Path(__file__).resolve().parents[1] / "fixtures" / "items"
    return [li.item for li in load_items(root)]


def c(**kwargs: object) -> Constraints:
    return Constraints.model_validate({"chapters": ["3"], **kwargs})


def picked(sel_items: list[Item], ids: list[UUID]) -> list[Item]:
    by_id = {i.id: i for i in sel_items}
    return [by_id[i] for i in ids]


@pytest.mark.parametrize("chapters", [["2"], ["3"], ["2", "3"]])
def test_fixtures_fill_an_exam(fixtures: list[Item], chapters: list[str]) -> None:
    sel = select(Constraints(chapters=chapters), fixtures, seed=1)
    assert [len(s.item_ids) for s in sel.slots] == [s.count for s in TB1_EXAM.slots]
    items = picked(fixtures, sel.item_ids)
    assert len(set(sel.item_ids)) == 7 + 2
    assert all(i.chapters <= set(chapters) for i in items)
    for spec_slot, chosen in zip(TB1_EXAM.slots, sel.slots, strict=True):
        assert all(spec_slot.matches(i) for i in picked(fixtures, list(chosen.item_ids)))


def test_same_seed_same_selection_and_order_does_not_matter(fixtures: list[Item]) -> None:
    a = select(Constraints(chapters=["2"]), fixtures, seed=42)
    b = select(Constraints(chapters=["2"]), list(reversed(fixtures)), seed=42)
    assert a == b


def test_control_other_seed_changes_selection(fixtures: list[Item]) -> None:
    # Control for the test above: the seed really drives the choice.
    sels = {select(Constraints(chapters=["2", "3"]), fixtures, seed=s) for s in range(20)}
    assert len(sels) > 1


def test_minimal_bank_fills() -> None:
    bank = full_bank()
    sel = select(c(), bank, seed=0)
    assert set(sel.item_ids) == {i.id for i in bank}


def test_unpublished_items_are_never_selected() -> None:
    bank = full_bank()
    bank[5] = bank[5].model_copy(update={"status": ItemStatus.DRAFT})  # the only proof
    bank.append(make_item(100, status="retired"))
    with pytest.raises(UnfillableSlotError) as exc:
        select(c(), bank, seed=0)
    assert exc.value.slot == "A-proof"
    assert "A-proof" in str(exc.value)


def test_item_must_be_fully_inside_the_chapters() -> None:
    bank = full_bank()
    bank[6] = bank[6].model_copy(update={"sections": ["3.1", "2.1"]})  # the only theme_2
    with pytest.raises(UnfillableSlotError, match="slot B"):
        select(c(), bank, seed=0)
    assert select(c(chapters=["2", "3"]), bank, seed=0)


def test_excluded_sections() -> None:
    bank = full_bank()
    bank[7] = bank[7].model_copy(update={"sections": ["3.2"]})  # the only difficulty-1
    with pytest.raises(UnfillableSlotError, match="slot C"):
        select(c(exclude_sections=["3.2"]), bank, seed=0)
    assert select(c(exclude_sections=["3.3"]), bank, seed=0)


def test_c_and_d_never_share_and_d_rejects_difficulty_1() -> None:
    bank = full_bank()
    bank[8] = bank[8].model_copy(update={"difficulty": 1})  # now two difficulty-1, no D
    with pytest.raises(UnfillableSlotError) as exc:
        select(c(), bank, seed=0)
    assert (exc.value.slot, exc.value.needed, exc.value.available) == ("D", 1, 0)


def test_d_accepts_missing_difficulty() -> None:
    bank = full_bank()
    bank[8] = bank[8].model_copy(update={"difficulty": None})
    sel = select(c(), bank, seed=0)
    assert sel.slots[4].item_ids == (bank[8].id,)


def test_difficulty_range_filters_its_theme() -> None:
    bank = [*full_bank(), make_item(50, kind="exercise", category="theme_4", difficulty=3)]
    for seed in range(10):
        sel = select(c(difficulty={"D": {"min": 3}}), bank, seed=seed)
        assert sel.slots[4].item_ids == (UUID(int=50),)
    with pytest.raises(UnfillableSlotError, match="slot D"):
        select(c(difficulty={"D": {"max": 1}}), bank, seed=0)


def test_difficulty_range_excludes_items_without_difficulty() -> None:
    # true_false items have no difficulty: a range on theme A empties A-objective.
    with pytest.raises(UnfillableSlotError, match="slot A-objective"):
        select(c(difficulty={"A": {"min": 1}}), full_bank(), seed=0)


def test_empty_difficulty_range_filters_nothing() -> None:
    assert select(c(difficulty={"A": {}}), full_bank(), seed=0)


def test_pins_are_used() -> None:
    bank = [*full_bank(), make_item(60, kind="exercise", category="theme_2")]
    for seed in range(10):
        sel = select(c(pin_items={"B": [str(UUID(int=60))]}), bank, seed=seed)
        assert sel.slots[2].item_ids == (UUID(int=60),)


@pytest.mark.parametrize(
    ("pins", "reason"),
    [
        ({"B": [str(UUID(int=999))]}, "not among the candidates"),
        ({"B": [str(UUID(int=61))]}, "not eligible"),
        ({"B": [str(UUID(int=6))]}, "matches no free slot"),  # a proof pinned to B
        ({"A": [str(UUID(int=6)), str(UUID(int=6))]}, "pinned more than once"),
        ({"B": [str(UUID(int=7)), str(UUID(int=60))]}, "matches no free slot"),  # B is full
    ],
)
def test_invalid_pins(pins: dict[str, list[str]], reason: str) -> None:
    bank = [
        *full_bank(),
        make_item(60, kind="exercise", category="theme_2"),
        make_item(61, kind="exercise", category="theme_2", status="draft"),
    ]
    with pytest.raises(InvalidPinError, match=reason):
        select(c(pin_items=pins), bank, seed=0)


def test_seed_must_match_constraints_seed() -> None:
    with pytest.raises(ValueError, match="differs"):
        select(c(seed=1), full_bank(), seed=2)
    assert select(c(seed=2), full_bank(), seed=2).seed == 2


def test_duplicate_candidate_ids_are_rejected() -> None:
    bank = full_bank()
    with pytest.raises(ValueError, match="duplicate"):
        select(c(), [*bank, bank[0]], seed=0)
