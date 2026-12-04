"""Constraints v1: the JSON Schema file and the Pydantic model agree."""

import json
from importlib.resources import files
from typing import Any

import pytest
from jsonschema import Draft202012Validator
from pydantic import ValidationError

from mt.domain import Constraints, Theme

SCHEMA = json.loads(
    files("mt.domain").joinpath("schemas/constraints.v1.schema.json").read_text(encoding="utf-8")
)
UUID_1 = "00000000-0000-4000-8000-000000000001"

VALID: list[dict[str, Any]] = [
    {"chapters": ["3"]},
    {"chapters": ["E", "2", "3", "12"]},
    {"chapters": ["2"], "exclude_sections": ["2.4", "E.1"]},
    {"chapters": ["3"], "difficulty": {"C": {"min": 1, "max": 1}, "D": {"min": 2}}},
    {"chapters": ["3"], "difficulty": {"A": {}}},
    {"chapters": ["3"], "pin_items": {"B": [UUID_1]}},
    {"chapters": ["3"], "seed": 0},
    {"chapters": ["3"], "seed": 2**63 - 1},
]

INVALID: list[dict[str, Any]] = [
    {},
    {"chapters": []},
    {"chapters": ["0"]},
    {"chapters": ["03"]},
    {"chapters": ["Ε"]},  # Greek capital Epsilon
    {"chapters": ["e"]},
    {"chapters": [3]},
    {"chapters": ["3", "3"]},
    {"chapters": ["3"], "exclude_sections": ["3"]},
    {"chapters": ["3"], "exclude_sections": ["3.1", "3.1"]},
    {"chapters": ["3"], "difficulty": {"E": {"min": 1}}},
    {"chapters": ["3"], "difficulty": {"A": {"min": 0}}},
    {"chapters": ["3"], "difficulty": {"A": {"max": 4}}},
    {"chapters": ["3"], "difficulty": {"A": {"min": "1"}}},
    {"chapters": ["3"], "difficulty": {"A": {"mid": 2}}},
    {"chapters": ["3"], "pin_items": {"B": ["not-a-uuid"]}},
    {"chapters": ["3"], "pin_items": {"Z": [UUID_1]}},
    {"chapters": ["3"], "seed": -1},
    {"chapters": ["3"], "seed": 2**63},
    {"chapters": ["3"], "seed": "7"},
    {"chapters": ["3"], "seed": True},
    {"chapters": ["3"], "seed": 1.5},
    {"chapters": ["3"], "extra": 1},
]


def schema_valid(instance: dict[str, Any]) -> bool:
    validator = Draft202012Validator(SCHEMA, format_checker=Draft202012Validator.FORMAT_CHECKER)
    return bool(validator.is_valid(instance))


def model_valid(instance: dict[str, Any]) -> bool:
    try:
        Constraints.model_validate_json(json.dumps(instance))
    except ValidationError:
        return False
    return True


def test_schema_file_is_valid_draft_2020_12() -> None:
    Draft202012Validator.check_schema(SCHEMA)


@pytest.mark.parametrize("instance", VALID)
def test_valid_examples_pass_schema_and_model(instance: dict[str, Any]) -> None:
    assert schema_valid(instance)
    assert model_valid(instance)


@pytest.mark.parametrize("instance", INVALID)
def test_invalid_examples_fail_schema_and_model(instance: dict[str, Any]) -> None:
    assert not schema_valid(instance)
    assert not model_valid(instance)


def test_min_above_max_fails_model_only() -> None:
    # JSON Schema cannot compare two properties; the model enforces it.
    instance = {"chapters": ["3"], "difficulty": {"C": {"min": 3, "max": 1}}}
    assert schema_valid(instance)
    assert not model_valid(instance)


def test_model_parses_typed_values() -> None:
    c = Constraints.model_validate_json(
        json.dumps({"chapters": ["3"], "pin_items": {"B": [UUID_1]}, "seed": 42})
    )
    assert list(c.pin_items) == [Theme.B]
    assert str(c.pin_items[Theme.B][0]) == UUID_1
    assert c.seed == 42
    assert c.exclude_sections == []
