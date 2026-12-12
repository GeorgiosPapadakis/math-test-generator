"""Domain models and rules (pure core).

Dependency rule (MT-D22): this package imports no I/O module.
"""

from mt.domain.constraints import Constraints, DifficultyRange, Theme
from mt.domain.exam import TB1_EXAM, ExamSpec, Selection, Slot, SlotSelection
from mt.domain.item import Item, ItemCategory, ItemKind, ItemStatus
from mt.domain.licenses import FIXTURE_LICENSES, is_fixture_license

__all__ = [
    "FIXTURE_LICENSES",
    "TB1_EXAM",
    "Constraints",
    "DifficultyRange",
    "ExamSpec",
    "Item",
    "ItemCategory",
    "ItemKind",
    "ItemStatus",
    "Selection",
    "Slot",
    "SlotSelection",
    "Theme",
    "is_fixture_license",
]
