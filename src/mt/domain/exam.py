"""Exam template and selection result (architecture section 3, decision D1).

`ExamSpec` lists the slots of an exam. `Selection` is the selector's output: the
seed and the chosen item ids per slot. It holds ids only, so it can be stored as
JSON (the `generations.selection` column in MT-M4).
"""

from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from mt.domain.constraints import Theme
from mt.domain.item import Item, ItemCategory, ItemKind


class Slot(BaseModel):
    """A group of `count` items for one theme. Unset filters match every item."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    theme: Theme
    count: int = Field(ge=1)
    kind: ItemKind | None = None
    category: ItemCategory | None = None
    # Allowed difficulty values; `None` inside the set allows items without a difficulty.
    difficulties: frozenset[int | None] | None = None

    def matches(self, item: Item) -> bool:
        return (
            (self.kind is None or item.kind is self.kind)
            and (self.category is None or item.category is self.category)
            and (self.difficulties is None or item.difficulty in self.difficulties)
        )


class ExamSpec(BaseModel):
    """Exam template. Slots are filled in list order."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    slots: tuple[Slot, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_slot_names(self) -> Self:
        names = [s.name for s in self.slots]
        if len(set(names)) != len(names):
            raise ValueError("slot names must be unique")
        return self


# D1: Θέμα Α = 5 objective (true_false only in TB-1, MT-D15) + 1 proof; Θέμα Β = one
# theme_2; Θέμα Γ = one theme_4 with difficulty 1; Θέμα Δ = one theme_4 whose difficulty
# is not 1 (2, 3 or unset), settled by Giorgos in MT-M2. Γ and Δ never share an item.
TB1_EXAM = ExamSpec(
    name="tb1",
    slots=(
        Slot(name="A-objective", theme=Theme.A, count=5, kind=ItemKind.TRUE_FALSE),
        Slot(name="A-proof", theme=Theme.A, count=1, kind=ItemKind.PROOF),
        Slot(name="B", theme=Theme.B, count=1, category=ItemCategory.THEME_2),
        Slot(
            name="C",
            theme=Theme.C,
            count=1,
            category=ItemCategory.THEME_4,
            difficulties=frozenset({1}),
        ),
        Slot(
            name="D",
            theme=Theme.D,
            count=1,
            category=ItemCategory.THEME_4,
            difficulties=frozenset({2, 3, None}),
        ),
    ),
)


class SlotSelection(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    slot: str
    theme: Theme
    item_ids: tuple[UUID, ...]


class Selection(BaseModel):
    """Selector output: the seed used and the item ids per slot, in spec order."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    seed: int
    slots: tuple[SlotSelection, ...]

    @property
    def item_ids(self) -> list[UUID]:
        """All selected ids, in slot order."""
        return [i for s in self.slots for i in s.item_ids]
