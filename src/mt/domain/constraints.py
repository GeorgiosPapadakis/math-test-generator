"""Constraints schema v1 (architecture section 4.2, frozen interface MT-I2).

The source of truth is `schemas/constraints.v1.schema.json`. This model mirrors it.
One rule is checked here only, because JSON Schema cannot express it:
`difficulty[theme].min <= difficulty[theme].max`.
"""

from enum import StrEnum
from typing import Annotated, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, Strict, model_validator

from mt.domain.codes import ChapterCode, SectionCode
from mt.domain.item import Difficulty

SEED_MAX = 2**63 - 1  # fits a PostgreSQL bigint


class Theme(StrEnum):
    A = "A"
    B = "B"
    C = "C"
    D = "D"


class DifficultyRange(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    min: Difficulty | None = None
    max: Difficulty | None = None

    @model_validator(mode="after")
    def _min_not_above_max(self) -> Self:
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError(f"difficulty min {self.min} is above max {self.max}")
        return self


class Constraints(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    chapters: Annotated[list[ChapterCode], Field(min_length=1)]
    exclude_sections: list[SectionCode] = Field(default_factory=list)
    difficulty: dict[Theme, DifficultyRange] = Field(default_factory=dict)
    pin_items: dict[Theme, list[UUID]] = Field(default_factory=dict)
    seed: Annotated[int, Strict(), Field(ge=0, le=SEED_MAX)] | None = None

    @model_validator(mode="after")
    def _unique_codes(self) -> Self:
        if len(set(self.chapters)) != len(self.chapters):
            raise ValueError("chapters must be unique")
        if len(set(self.exclude_sections)) != len(self.exclude_sections):
            raise ValueError("exclude_sections must be unique")
        return self
