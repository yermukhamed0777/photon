"""Explicit unit handling for layer thickness."""

from __future__ import annotations

from dataclasses import dataclass

from photon.core.exceptions import OpticalValidationError
from photon.validation.checks import validate_positive

THICKNESS_UNIT_TO_NM: dict[str, float] = {
    "nm": 1.0,
    "um": 1.0e3,
    "mm": 1.0e6,
    "cm": 1.0e7,
    "m": 1.0e9,
}


@dataclass(frozen=True)
class Thickness:
    """A strictly positive thickness with an explicit supported unit.

    The ``um`` spelling is used for micrometres in data files. Unicode micro
    symbols are deliberately not accepted as aliases, keeping the interchange
    grammar unambiguous.
    """

    value: float
    unit: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "value", validate_positive(self.value, "thickness.value"))
        if not isinstance(self.unit, str) or self.unit not in THICKNESS_UNIT_TO_NM:
            allowed = ", ".join(THICKNESS_UNIT_TO_NM)
            raise OpticalValidationError(
                f"thickness.unit must be one of: {allowed}; got {self.unit!r}."
            )

    def to_nm(self) -> float:
        """Return the thickness in nanometres."""
        return self.value * THICKNESS_UNIT_TO_NM[self.unit]

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-ready representation."""
        return {"value": self.value, "unit": self.unit}
