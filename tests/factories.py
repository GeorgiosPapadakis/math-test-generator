"""Item builders shared by the selector tests."""

from typing import Any
from uuid import UUID

from mt.domain import Item


def make_item(n: int, **overrides: Any) -> Item:
    """A valid published `own` proof in section 3.1. `n` sets the id."""
    data: dict[str, Any] = {
        "id": UUID(int=n),
        "kind": "proof",
        "category": "own",
        "sections": ["3.1"],
        "difficulty": None,
        "body_latex": f"[FIXTURE] item {n}",
        "source": "test",
        "license": "own",
        "status": "published",
    }
    data.update(overrides)
    return Item.model_validate(data)


def full_bank(chapter: str = "3", start: int = 1) -> list[Item]:
    """The smallest bank that fills TB1_EXAM once, in one chapter."""
    section = f"{chapter}.1"
    specs: list[dict[str, Any]] = [
        *({"kind": "true_false"} for _ in range(5)),
        {"kind": "proof"},
        {"kind": "exercise", "category": "theme_2"},
        {"kind": "exercise", "category": "theme_4", "difficulty": 1},
        {"kind": "exercise", "category": "theme_4", "difficulty": 2},
    ]
    return [make_item(start + i, sections=[section], **s) for i, s in enumerate(specs)]
