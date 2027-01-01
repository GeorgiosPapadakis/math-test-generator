"""Exam layout: how the slots of `TB1_EXAM` (D1) appear on the page, with their points.

One variant in MT-M3, without a ορισμός (decided by Giorgos and the Master):
Θέμα Α = Α1 απόδειξη (10) + Α2 five Σωστό-Λάθος (15); Θέμα Β, Γ, Δ = 25 each.
A variant with a ορισμός (escalation E3) needs a D1 change first.
"""

from dataclasses import dataclass
from enum import StrEnum

from mt.domain import Theme


class PartStyle(StrEnum):
    SINGLE = "single"  # one item
    TRUE_FALSE_LIST = "true_false_list"  # a lettered list of Σωστό-Λάθος statements


@dataclass(frozen=True)
class Part:
    label: str | None  # "Α1"; None when the theme has a single part
    slot: str  # slot name in the ExamSpec
    points: int
    style: PartStyle = PartStyle.SINGLE


@dataclass(frozen=True)
class ThemeLayout:
    theme: Theme
    heading: str  # Greek letter printed after ΘΕΜΑ
    parts: tuple[Part, ...]


ExamLayout = tuple[ThemeLayout, ...]

TB1_LAYOUT: ExamLayout = (
    ThemeLayout(
        Theme.A,
        "Α",
        (
            Part("Α1", "A-proof", 10),
            Part("Α2", "A-objective", 15, PartStyle.TRUE_FALSE_LIST),
        ),
    ),
    ThemeLayout(Theme.B, "Β", (Part(None, "B", 25),)),
    ThemeLayout(Theme.C, "Γ", (Part(None, "C", 25),)),
    ThemeLayout(Theme.D, "Δ", (Part(None, "D", 25),)),
)

# Labels of a Σωστό-Λάθος list, in Greek order.
LIST_LABELS = ("α", "β", "γ", "δ", "ε", "στ", "ζ", "η", "θ", "ι")
