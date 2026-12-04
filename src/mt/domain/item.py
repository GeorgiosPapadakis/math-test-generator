"""Item schema v1 (architecture section 4.1, frozen interface MT-I1)."""

from enum import StrEnum
from typing import Annotated, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, Strict, StringConstraints, model_validator

from mt.domain.codes import SectionCode, chapter_of

# At least one non-whitespace character (the pattern is a search, not a full match).
NonEmptyStr = Annotated[str, StringConstraints(pattern=r"\S")]
# Strict: a YAML or JSON `true` or `"2"` is rejected, not coerced to an int.
Difficulty = Annotated[int, Strict(), Field(ge=1, le=3)]


class ItemKind(StrEnum):
    PROOF = "proof"
    TRUE_FALSE = "true_false"
    OBJECTIVE = "objective"
    EXERCISE = "exercise"


class ItemCategory(StrEnum):
    THEME_2 = "theme_2"
    THEME_4 = "theme_4"
    OWN = "own"


class ItemStatus(StrEnum):
    DRAFT = "draft"
    VERIFIED = "verified"
    PUBLISHED = "published"
    RETIRED = "retired"


class Item(BaseModel):
    """One exam item. `chapters` is computed from `sections` and never stored."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    external_id: str | None = None
    kind: ItemKind
    category: ItemCategory
    sections: list[SectionCode] = Field(min_length=1)
    difficulty: Difficulty | None = None
    body_latex: NonEmptyStr
    answer_latex: str | None = None
    assets: list[str] = Field(default_factory=list)
    source: NonEmptyStr
    license: NonEmptyStr
    status: ItemStatus

    @property
    def chapters(self) -> frozenset[str]:
        """Chapter codes derived from the section prefixes (MT-D14)."""
        return frozenset(chapter_of(s) for s in self.sections)

    @model_validator(mode="after")
    def _answer_only_for_own(self) -> Self:
        # D11: until TB-8 an answer is stored for own items only.
        if self.answer_latex is not None and self.category is not ItemCategory.OWN:
            raise ValueError("answer_latex is allowed only when category is 'own' (D11)")
        return self
