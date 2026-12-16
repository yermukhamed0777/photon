"""Tests for shared validation helpers."""

from __future__ import annotations

from types import MappingProxyType

import pytest

from photon.core.exceptions import OpticalValidationError
from photon.validation.checks import (
    CONSERVATION_TOLERANCE,
    freeze_conditions,
    require_finite,
    require_non_empty_string,
    validate_conservation,
    validate_fraction,
    validate_positive,
    validate_string_sequence,
)


@pytest.mark.parametrize("value", [0.0, 0.25, 1, 1.0])
def test_validate_fraction_accepts_closed_interval(value: float) -> None:
    assert validate_fraction(value, "transmittance") == float(value)


@pytest.mark.parametrize(
    "value",
    [-0.0001, 1.0001, float("nan"), float("inf"), True, "0.5", None],
)
def test_validate_fraction_rejects_invalid_values(value: object) -> None:
    with pytest.raises(OpticalValidationError):
        validate_fraction(value, "transmittance")


@pytest.mark.parametrize("value", [0, -1, float("nan"), "1", False])
def test_validate_positive_rejects_non_positive_or_non_numeric(value: object) -> None:
    with pytest.raises(OpticalValidationError):
        validate_positive(value, "value")


def test_validate_positive_accepts_positive_int() -> None:
    assert validate_positive(7, "value") == 7.0


@pytest.mark.parametrize("value", ["", "   ", None, 3, b"text"])
def test_require_non_empty_string_rejects_invalid(value: object) -> None:
    with pytest.raises(OpticalValidationError):
        require_non_empty_string(value, "name")


def test_require_non_empty_string_preserves_content() -> None:
    assert require_non_empty_string("  kept exactly  ", "name") == "  kept exactly  "


def test_validate_string_sequence_accepts_iterable_and_tuple() -> None:
    values = validate_string_sequence(iter(["one", "two"]), "items")
    assert values == ("one", "two")


@pytest.mark.parametrize("value", ["abc", ["ok", ""], [1], None, 5])
def test_validate_string_sequence_rejects_invalid_inputs(value: object) -> None:
    with pytest.raises(OpticalValidationError):
        validate_string_sequence(value, "items")  # type: ignore[arg-type]


def test_freeze_conditions_returns_read_only_mapping() -> None:
    original = {"temperature": "298 K"}
    frozen = freeze_conditions(original)
    original["temperature"] = "300 K"
    assert frozen["temperature"] == "298 K"
    assert isinstance(frozen, MappingProxyType)
    with pytest.raises(TypeError):
        frozen["temperature"] = "301 K"  # type: ignore[index]


@pytest.mark.parametrize(
    "conditions",
    [{"": "value"}, {"condition": ""}, {"condition": 1}, ["not", "mapping"]],
)
def test_freeze_conditions_rejects_invalid_mappings(conditions: object) -> None:
    with pytest.raises(OpticalValidationError):
        freeze_conditions(conditions, "conditions")  # type: ignore[arg-type]


def test_conservation_accepts_exact_and_within_tolerance() -> None:
    validate_conservation(0.5, 0.3, 0.2)
    validate_conservation(0.5, 0.3, 0.2 - CONSERVATION_TOLERANCE / 2.0)


def test_conservation_rejects_inconsistent_complete_set_without_normalizing() -> None:
    with pytest.raises(OpticalValidationError, match="not normalized"):
        validate_conservation(0.5, 0.3, 0.25)


def test_conservation_accepts_incomplete_set_when_known_sum_is_at_most_one() -> None:
    validate_conservation(0.7, 0.2, None)
    validate_conservation(0.7, None, 0.2)
    validate_conservation(0.7, None, None)


def test_conservation_rejects_incomplete_known_sum_above_one() -> None:
    with pytest.raises(OpticalValidationError, match="missing terms are not inferred"):
        validate_conservation(0.7, 0.4, None)
    with pytest.raises(OpticalValidationError):
        validate_conservation(0.7, None, 0.4)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), "3", True, None])
def test_require_finite_rejects_non_finite_or_wrong_type(value: object) -> None:
    with pytest.raises(OpticalValidationError):
        require_finite(value, "number")
