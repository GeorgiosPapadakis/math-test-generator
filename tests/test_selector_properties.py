"""Property tests for the selector over random banks (MT-M2 Verify line, risk MT-R4).

P1: the same seed gives the same result, in any candidate order.
P2: every selected item is published and inside the chosen chapters.
P3: a slot with no eligible item raises UnfillableSlotError naming that slot.
"""

from typing import Any

from hypothesis import given
from hypothesis import strategies as st

from mt.domain import TB1_EXAM, Constraints, Item, ItemCategory, ItemKind, ItemStatus
from mt.selector import SelectionError, UnfillableSlotError, select
from tests.factories import make_item

CHAPTERS = ["E", "1", "2", "3"]
SEEDS = st.integers(min_value=0, max_value=2**63 - 1)
SLOT_NAMES = [s.name for s in TB1_EXAM.slots]
NOT_PUBLISHED = [s for s in ItemStatus if s is not ItemStatus.PUBLISHED]

# One template per slot. Items built from them match exactly one TB1 slot.
TEMPLATES: dict[str, dict[str, Any]] = {
    "A-objective": {"kind": "true_false", "category": "own"},
    "A-proof": {"kind": "proof", "category": "own"},
    "B": {"kind": "exercise", "category": "theme_2"},
    "C": {"kind": "exercise", "category": "theme_4", "difficulty": 1},
    "D": {"kind": "exercise", "category": "theme_4", "difficulty": 2},
}

# Exclusions use paragraphs 1-3; core items live in paragraph 9, so no exclusion hits them.
sections = st.builds(
    lambda ch, n: f"{ch}.{n}", st.sampled_from(CHAPTERS), st.integers(min_value=1, max_value=3)
)


def core(chapter: str, start: int) -> list[Item]:
    """Published items that fill TB1_EXAM once, all in `chapter`."""
    items: list[Item] = []
    for name, slot in zip(SLOT_NAMES, TB1_EXAM.slots, strict=True):
        for _ in range(slot.count):
            n = start + len(items)
            items.append(make_item(n, sections=[f"{chapter}.9"], **TEMPLATES[name]))
    return items


@st.composite
def any_item(draw: st.DrawFn, n: int) -> Item:
    """Any valid item: every kind, category, difficulty, status and chapter mix."""
    return make_item(
        n,
        kind=draw(st.sampled_from(ItemKind)),
        category=draw(st.sampled_from(ItemCategory)),
        difficulty=draw(st.none() | st.integers(min_value=1, max_value=3)),
        sections=draw(st.lists(sections, min_size=1, max_size=3, unique=True)),
        status=draw(st.sampled_from(ItemStatus)),
    )


@st.composite
def slot_item(draw: st.DrawFn, n: int) -> Item:
    """An item made from one slot template, with random status, sections and D difficulty."""
    name = draw(st.sampled_from(SLOT_NAMES))
    fields = dict(TEMPLATES[name])
    if name == "D":
        fields["difficulty"] = draw(st.sampled_from([2, 3, None]))
    return make_item(
        n,
        sections=draw(st.lists(sections, min_size=1, max_size=2, unique=True)),
        status=draw(st.sampled_from(ItemStatus)),
        **fields,
    )


@st.composite
def noise(draw: st.DrawFn, make: Any, start: int) -> list[Item]:
    size = draw(st.integers(min_value=0, max_value=30))
    return [draw(make(start + i)) for i in range(size)]


@st.composite
def difficulty_range(draw: st.DrawFn) -> dict[str, int]:
    bound = st.none() | st.integers(min_value=1, max_value=3)
    low, high = draw(bound), draw(bound)
    if low is not None and high is not None and low > high:
        low, high = high, low
    return {k: v for k, v in (("min", low), ("max", high)) if v is not None}


@st.composite
def constraints(draw: st.DrawFn, *, with_difficulty: bool) -> Constraints:
    data: dict[str, Any] = {
        "chapters": draw(st.lists(st.sampled_from(CHAPTERS), min_size=1, unique=True)),
        "exclude_sections": draw(st.lists(sections, max_size=3, unique=True)),
    }
    if with_difficulty:
        themes = draw(st.lists(st.sampled_from("ABCD"), unique=True))
        data["difficulty"] = {t: draw(difficulty_range()) for t in themes}
    return Constraints.model_validate(data)


def outcome(con: Constraints, bank: list[Item], seed: int) -> object:
    try:
        return select(con, bank, seed)
    except SelectionError as exc:
        return (type(exc), str(exc))


@given(data=st.data(), seed=SEEDS, with_core=st.booleans())
def test_p1_same_seed_same_result_in_any_order(
    data: st.DataObject, seed: int, with_core: bool
) -> None:
    con = data.draw(constraints(with_difficulty=True))
    bank = core(con.chapters[0], 1) if with_core else []
    bank += data.draw(noise(any_item, 100))
    shuffled = data.draw(st.permutations(bank))
    assert outcome(con, bank, seed) == outcome(con, shuffled, seed)


@given(data=st.data(), seed=SEEDS)
def test_p2_selected_items_are_published_and_inside_the_chapters(
    data: st.DataObject, seed: int
) -> None:
    con = data.draw(constraints(with_difficulty=False))
    bank = core(con.chapters[0], 1) + data.draw(noise(any_item, 100))
    sel = select(con, data.draw(st.permutations(bank)), seed)  # the core makes it fillable

    by_id = {i.id: i for i in bank}
    assert len(set(sel.item_ids)) == len(sel.item_ids) == 9
    for spec_slot, chosen in zip(TB1_EXAM.slots, sel.slots, strict=True):
        assert len(chosen.item_ids) == spec_slot.count
        for item_id in chosen.item_ids:
            item = by_id[item_id]
            assert item.status is ItemStatus.PUBLISHED
            assert item.chapters <= set(con.chapters)
            assert not set(item.sections) & set(con.exclude_sections)
            assert spec_slot.matches(item)


@given(data=st.data(), seed=SEEDS, empty=st.sampled_from(SLOT_NAMES))
def test_p3_empty_slot_raises_named_error(data: st.DataObject, seed: int, empty: str) -> None:
    con = data.draw(constraints(with_difficulty=False))
    bank = core(con.chapters[0], 1) + data.draw(noise(slot_item, 100))
    target = next(s for s in TB1_EXAM.slots if s.name == empty)
    # Empty the slot: every item that could fill it becomes unpublished.
    bank = [
        i.model_copy(update={"status": data.draw(st.sampled_from(NOT_PUBLISHED))})
        if target.matches(i)
        else i
        for i in bank
    ]

    try:
        select(con, bank, seed)
    except UnfillableSlotError as exc:
        assert exc.slot == empty
        assert empty in str(exc)
        assert exc.available < exc.needed
    else:
        raise AssertionError(f"slot {empty} is empty but select() succeeded")
