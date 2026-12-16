"""Shared validation helpers.

These helpers raise rather than repair. In particular, an inconsistent set of
optical fractions is never silently normalized.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from numbers import Real
from types import MappingProxyType

from photon.core.exceptions import OpticalValidationError

CONSERVATION_TOLERANCE = 1.0e-9


def require_finite(value: object, name: str) -> float:
    """Return a finite real number as a float, rejecting booleans and strings."""
    if isinstance(value, bool) or not isinstance(value, Real):
        raise OpticalValidationError(f"{name} must be a finite real number; got {value!r}.")
    number = float(value)
    if not math.isfinite(number):
        raise OpticalValidationError(f"{name} must be finite; got {value!r}.")
    return number


def validate_fraction(value: object, name: str) -> float:
    """Validate a dimensionless optical fraction in the closed interval [0, 1]."""
    number = require_finite(value, name)
    if not 0.0 <= number <= 1.0:
        raise OpticalValidationError(f"{name} must be between 0 and 1 inclusive; got {number!r}.")
    return number


def validate_positive(value: object, name: str) -> float:
    """Return a finite, strictly positive float."""
    number = require_finite(value, name)
    if number <= 0.0:
        raise OpticalValidationError(f"{name} must be greater than zero; got {number!r}.")
    return number


def require_non_empty_string(value: object, name: str) -> str:
    """Return a non-empty string without stripping or rewriting its contents."""
    if not isinstance(value, str) or not value.strip():
        raise OpticalValidationError(f"{name} must be a non-empty string; got {value!r}.")
    return value


def validate_string_sequence(values: Iterable[str], name: str) -> tuple[str, ...]:
    """Return a tuple of non-empty strings."""
    if isinstance(values, (str, bytes)):
        raise OpticalValidationError(f"{name} must be a sequence of strings, not one string.")
    try:
        items = tuple(values)
    except TypeError as exc:
        raise OpticalValidationError(f"{name} must be an iterable of strings.") from exc
    for index, item in enumerate(items):
        require_non_empty_string(item, f"{name}[{index}]")
    return items


def freeze_conditions(
    conditions: Mapping[str, str],
    name: str = "conditions",
) -> Mapping[str, str]:
    """Validate a string mapping and return a read-only copy."""
    if not isinstance(conditions, Mapping):
        raise OpticalValidationError(f"{name} must be a mapping of string keys to strings.")
    copied: dict[str, str] = {}
    for key, value in conditions.items():
        require_non_empty_string(key, f"{name} key")
        require_non_empty_string(value, f"{name}[{key!r}]")
        copied[key] = value
    return MappingProxyType(copied)


def validate_conservation(
    transmittance: float,
    reflectance: float | None,
    absorptance: float | None,
    *,
    tolerance: float = CONSERVATION_TOLERANCE,
) -> None:
    """Check the passive-layer conservation rule without inventing missing terms.

    If all three coefficients are supplied, they must sum to one within
    ``tolerance``. If only some are supplied, the known terms cannot already
    exceed one because the omitted terms are non-negative optical fractions.
    """
    if reflectance is not None and absorptance is not None:
        total = transmittance + reflectance + absorptance
        if abs(total - 1.0) > tolerance:
            raise OpticalValidationError(
                "For a passive, non-emitting layer, transmittance + reflectance + "
                f"absorptance must equal 1 within {tolerance:g}; got {total:.15g}. "
                "Values were not normalized."
            )
        return

    known_total = transmittance
    if reflectance is not None:
        known_total += reflectance
    if absorptance is not None:
        known_total += absorptance
    if known_total > 1.0 + tolerance:
        raise OpticalValidationError(
            "The supplied optical fractions already sum to "
            f"{known_total:.15g}, which exceeds 1. Omitted fractions cannot be "
            "negative, and missing terms are not inferred."
        )
