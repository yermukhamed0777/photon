"""Lightweight material-property records with explicit provenance."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from photon.core.exceptions import MaterialValidationError
from photon.core.provenance import ValueBasis, coerce_value_basis
from photon.validation.checks import (
    freeze_conditions,
    require_finite,
    require_non_empty_string,
    validate_string_sequence,
)


@dataclass(frozen=True)
class MaterialProperty:
    """One material property value, or an explicitly unknown property.

    Unknown properties have ``value=None``. Every numeric value must carry a
    unit and a non-unknown basis, and measured/published/synthetic/estimated
    values must identify at least one source record. ``uncertainty`` is an
    absolute, non-negative uncertainty in the same unit as ``value``. The
    wavelength range is optional metadata and does not silently restrict use.
    """

    name: str
    value: float | None = None
    unit: str | None = None
    basis: ValueBasis = ValueBasis.UNKNOWN
    source_ids: tuple[str, ...] = ()
    conditions: Mapping[str, str] = field(default_factory=dict)
    wavelength_range_nm: tuple[float, float] | None = None
    uncertainty: float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", require_non_empty_string(self.name, "property.name"))
        object.__setattr__(self, "basis", coerce_value_basis(self.basis))
        source_ids = validate_string_sequence(self.source_ids, "source_ids")
        object.__setattr__(self, "source_ids", source_ids)
        object.__setattr__(self, "conditions", freeze_conditions(self.conditions))

        if self.value is None:
            if self.basis is not ValueBasis.UNKNOWN:
                raise MaterialValidationError(
                    f"A property with basis {self.basis.value!r} requires a numeric value."
                )
            if self.uncertainty is not None:
                raise MaterialValidationError(
                    "An unknown property cannot carry a numeric uncertainty."
                )
        else:
            value = require_finite(self.value, "property.value")
            object.__setattr__(self, "value", value)
            if self.basis is ValueBasis.UNKNOWN:
                raise MaterialValidationError(
                    "A numeric property value must use a basis other than 'unknown'; "
                    "do not assign a numeric value to an unknown property."
                )
            if not source_ids:
                raise MaterialValidationError(
                    "A non-unknown property value requires at least one source_id."
                )
            if not isinstance(self.unit, str) or not self.unit.strip():
                raise MaterialValidationError(
                    "A numeric material property requires a non-empty unit."
                )
            if self.uncertainty is not None:
                uncertainty = require_finite(self.uncertainty, "property.uncertainty")
                if uncertainty < 0.0:
                    raise MaterialValidationError("property.uncertainty must be non-negative.")
                object.__setattr__(self, "uncertainty", uncertainty)

        if self.unit is not None and (not isinstance(self.unit, str) or not self.unit.strip()):
            raise MaterialValidationError("property.unit must be a non-empty string or None.")

        if self.wavelength_range_nm is not None:
            if (
                isinstance(self.wavelength_range_nm, (str, bytes))
                or not isinstance(self.wavelength_range_nm, Sequence)
                or len(self.wavelength_range_nm) != 2
            ):
                raise MaterialValidationError(
                    "wavelength_range_nm must be exactly two numbers, or None."
                )
            lower = require_finite(self.wavelength_range_nm[0], "wavelength_range_nm[0]")
            upper = require_finite(self.wavelength_range_nm[1], "wavelength_range_nm[1]")
            if lower <= 0.0 or upper <= 0.0:
                raise MaterialValidationError("Wavelengths must be positive.")
            if lower > upper:
                raise MaterialValidationError(
                    "wavelength_range_nm must be ordered as (minimum, maximum)."
                )
            object.__setattr__(self, "wavelength_range_nm", (lower, upper))

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "value": self.value,
            "unit": self.unit,
            "basis": self.basis.value,
            "source_ids": list(self.source_ids),
            "conditions": dict(self.conditions),
            "wavelength_range_nm": (
                None if self.wavelength_range_nm is None else list(self.wavelength_range_nm)
            ),
            "uncertainty": self.uncertainty,
        }


@dataclass(frozen=True)
class MaterialRecord:
    """A named collection of material properties."""

    material_id: str
    name: str
    properties: tuple[MaterialProperty, ...] = ()
    description: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "material_id",
            require_non_empty_string(self.material_id, "material_id"),
        )
        object.__setattr__(self, "name", require_non_empty_string(self.name, "name"))
        if self.description is not None:
            object.__setattr__(
                self,
                "description",
                require_non_empty_string(self.description, "description"),
            )
        properties = tuple(self.properties)
        for index, prop in enumerate(properties):
            if not isinstance(prop, MaterialProperty):
                raise MaterialValidationError(
                    f"properties[{index}] must be a MaterialProperty instance."
                )
        object.__setattr__(self, "properties", properties)

    def properties_named(self, name: str) -> tuple[MaterialProperty, ...]:
        """Return all property records with the given name."""
        return tuple(prop for prop in self.properties if prop.name == name)

    def to_dict(self) -> dict[str, object]:
        return {
            "material_id": self.material_id,
            "name": self.name,
            "description": self.description,
            "properties": [prop.to_dict() for prop in self.properties],
        }
