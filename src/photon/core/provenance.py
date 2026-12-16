"""Provenance labels shared by layers and material properties."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum

from photon.core.exceptions import OpticalValidationError
from photon.validation.checks import (
    freeze_conditions,
    require_non_empty_string,
    validate_string_sequence,
)


class ValueBasis(str, Enum):
    """How a numerical value was obtained.

    The distinction is intentionally coarse but honest. A value with an unknown
    basis must remain visibly unknown rather than being given a fabricated
    numeric value.
    """

    MEASURED = "measured"
    PUBLISHED = "published"
    SYNTHETIC = "synthetic"
    ESTIMATED = "estimated"
    UNKNOWN = "unknown"


def coerce_value_basis(value: object) -> ValueBasis:
    """Return a ValueBasis or raise a clear validation error."""
    if isinstance(value, ValueBasis):
        return value
    try:
        return ValueBasis(value)
    except (TypeError, ValueError) as exc:
        allowed = ", ".join(item.value for item in ValueBasis)
        raise OpticalValidationError(f"basis must be one of {allowed}; got {value!r}.") from exc


@dataclass(frozen=True)
class Provenance:
    """Source metadata for a layer, property, or other reported value."""

    basis: ValueBasis = ValueBasis.UNKNOWN
    source_ids: tuple[str, ...] = ()
    conditions: Mapping[str, str] = field(default_factory=dict)
    notes: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "basis", coerce_value_basis(self.basis))
        object.__setattr__(
            self,
            "source_ids",
            validate_string_sequence(self.source_ids, "source_ids"),
        )
        object.__setattr__(self, "conditions", freeze_conditions(self.conditions))
        if self.notes is not None:
            object.__setattr__(
                self,
                "notes",
                require_non_empty_string(self.notes, "notes"),
            )

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-ready representation."""
        return {
            "basis": self.basis.value,
            "source_ids": list(self.source_ids),
            "conditions": dict(self.conditions),
            "notes": self.notes,
        }
