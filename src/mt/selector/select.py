"""Item selection for one exam (architecture section 3, decision D1).

Rules:
1. An item is eligible when it is `published` (D9), all its chapters are in
   `constraints.chapters`, and none of its sections is in `exclude_sections`.
2. A difficulty range for a theme applies to every slot of that theme. When the range
   sets `min` or `max`, an item without a difficulty is not eligible for that theme.
3. Pins are placed first, in the first slot of their theme that they match.
4. The other places are filled in spec order with `random.Random(seed)`. An item is
   used at most once. Candidates are sorted by id first, so their input order does
   not change the result.
"""

import random
from collections.abc import Iterable
from uuid import UUID

from mt.domain import (
    TB1_EXAM,
    Constraints,
    DifficultyRange,
    ExamSpec,
    Item,
    ItemStatus,
    Selection,
    Slot,
    SlotSelection,
    Theme,
)


class SelectionError(Exception):
    """The constraints cannot produce an exam from the candidates."""


class UnfillableSlotError(SelectionError):
    def __init__(self, slot: str, theme: Theme, needed: int, available: int) -> None:
        self.slot = slot
        self.theme = theme
        self.needed = needed
        self.available = available
        super().__init__(
            f"slot {slot} (theme {theme}) needs {needed} item(s), {available} available"
        )


class InvalidPinError(SelectionError):
    def __init__(self, item_id: UUID, theme: Theme, reason: str) -> None:
        self.item_id = item_id
        self.theme = theme
        self.reason = reason
        super().__init__(f"pinned item {item_id} for theme {theme}: {reason}")


def select(
    constraints: Constraints,
    candidates: Iterable[Item],
    seed: int,
    spec: ExamSpec = TB1_EXAM,
) -> Selection:
    """Choose the items for `spec`. The same inputs always give the same Selection."""
    if constraints.seed is not None and constraints.seed != seed:
        raise ValueError(f"seed {seed} differs from constraints.seed {constraints.seed}")

    by_id: dict[UUID, Item] = {}
    for item in candidates:
        if item.id in by_id:
            raise ValueError(f"duplicate candidate id {item.id}")
        by_id[item.id] = item
    pool = sorted((i for i in by_id.values() if _eligible(i, constraints)), key=lambda i: i.id)
    eligible_ids = {i.id for i in pool}

    def fits(slot: Slot, item: Item) -> bool:
        return slot.matches(item) and _in_range(item, constraints.difficulty.get(slot.theme))

    chosen: dict[str, list[UUID]] = {slot.name: [] for slot in spec.slots}
    used: set[UUID] = set()

    for theme, pins in constraints.pin_items.items():
        for pin in pins:
            pinned = by_id.get(pin)
            if pinned is None:
                raise InvalidPinError(pin, theme, "not among the candidates")
            if pin in used:
                raise InvalidPinError(pin, theme, "pinned more than once")
            if pin not in eligible_ids:
                raise InvalidPinError(pin, theme, "not eligible (status, chapters or sections)")
            slot = next(
                (
                    s
                    for s in spec.slots
                    if s.theme is theme and len(chosen[s.name]) < s.count and fits(s, pinned)
                ),
                None,
            )
            if slot is None:
                raise InvalidPinError(pin, theme, "matches no free slot of this theme")
            chosen[slot.name].append(pin)
            used.add(pin)

    rng = random.Random(seed)
    for slot in spec.slots:
        need = slot.count - len(chosen[slot.name])
        options = [i.id for i in pool if i.id not in used and fits(slot, i)]
        if len(options) < need:
            raise UnfillableSlotError(
                slot.name, slot.theme, slot.count, len(chosen[slot.name]) + len(options)
            )
        picks = rng.sample(options, need)
        chosen[slot.name].extend(picks)
        used.update(picks)

    return Selection(
        seed=seed,
        slots=tuple(
            SlotSelection(slot=s.name, theme=s.theme, item_ids=tuple(chosen[s.name]))
            for s in spec.slots
        ),
    )


def _eligible(item: Item, constraints: Constraints) -> bool:
    return (
        item.status is ItemStatus.PUBLISHED
        and item.chapters <= set(constraints.chapters)
        and not set(item.sections) & set(constraints.exclude_sections)
    )


def _in_range(item: Item, bounds: DifficultyRange | None) -> bool:
    if bounds is None or (bounds.min is None and bounds.max is None):
        return True
    if item.difficulty is None:
        return False
    low = bounds.min if bounds.min is not None else 1
    high = bounds.max if bounds.max is not None else 3
    return low <= item.difficulty <= high
