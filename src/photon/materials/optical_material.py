"""Immutable, provenance-bound optical-material records.

A record contains a real refractive-index table (linear, deterministic
interpolation, no extrapolation) plus explicit identity, wavelength units,
measurement conditions, source metadata and uncertainty metadata. Values are
never invented: a numeric table requires a non-unknown basis and at least one
source identifier. Absorption and complex indices are out of scope.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Set
from dataclasses import dataclass
from decimal import Decimal

from photon.core.exceptions import (
    MaterialValidationError,
    OpticalValidationError,
    SpectralRangeError,
)
from photon.core.provenance import Provenance, ValueBasis
from photon.materials.refractive_index import RefractiveIndexTable, RefractiveIndexValue
from photon.validation.checks import (
    freeze_conditions,
    require_non_empty_string,
    validate_positive,
)

__all__ = ["OpticalMaterial", "WAVELENGTH_UNITS", "wavelength_to_nm"]

WAVELENGTH_UNITS = ("nm", "um")
_UNIT_TO_NM: dict[str, float] = {"nm": 1.0, "um": 1000.0}
_CLASSIFICATIONS = (ValueBasis.MEASURED, ValueBasis.PUBLISHED, ValueBasis.SYNTHETIC)


def _validate_unit(unit: object, name: str = "wavelength_unit") -> str:
    if not isinstance(unit, str) or unit not in WAVELENGTH_UNITS:
        allowed = ", ".join(WAVELENGTH_UNITS)
        raise MaterialValidationError(f"{name} must be one of {allowed}; got {unit!r}.")
    return unit


def wavelength_to_nm(value: float, unit: str) -> float:
    """Convert an explicit wavelength unit to canonical nanometres."""
    canonical_unit = _validate_unit(unit, "unit")
    validated = validate_positive(value, "wavelength")
    if canonical_unit == "nm":
        return validated
    return float(Decimal(str(validated)) * Decimal(1000))


def wavelength_from_nm(value_nm: float, unit: str) -> float:
    """Convert canonical nanometres to the requested explicit unit."""
    canonical_unit = _validate_unit(unit, "unit")
    if canonical_unit == "nm":
        return value_nm
    return float(Decimal(str(value_nm)) / Decimal(1000))


def _classification(value: object) -> ValueBasis:
    if isinstance(value, ValueBasis):
        basis = value
    else:
        try:
            basis = ValueBasis(value)
        except (TypeError, ValueError) as exc:
            allowed = ", ".join(item.value for item in _CLASSIFICATIONS)
            raise MaterialValidationError(
                f"classification must be one of {allowed}; got {value!r}."
            ) from exc
    if basis not in _CLASSIFICATIONS:
        allowed = ", ".join(item.value for item in _CLASSIFICATIONS)
        raise MaterialValidationError(
            f"classification must be one of {allowed}; got {basis.value!r}."
        )
    return basis


def _require_string(value: object, name: str) -> str:
    try:
        return require_non_empty_string(value, name)
    except OpticalValidationError as exc:
        raise MaterialValidationError(str(exc)) from exc


def _optional_source(value: object, name: str, prefix: str) -> str | None:
    if value is None:
        return None
    text = _require_string(value, name)
    if not text.startswith(prefix):
        raise MaterialValidationError(f"{name} must start with {prefix!r}; got {text!r}.")
    return text


@dataclass(frozen=True, init=False)
class OpticalMaterial:
    """An immutable optical-material record with an explicit real-index table."""

    material_id: str
    version_id: str
    display_name: str | None
    wavelength_unit: str
    classification: ValueBasis
    source_ids: tuple[str, ...]
    source_url: str | None
    doi: str | None
    temperature_k: float | None
    conditions: Mapping[str, str]
    uncertainty_metadata: Mapping[str, str]
    provenance_notes: str | None
    table: RefractiveIndexTable

    def __init__(
        self,
        material_id: object,
        version_id: object,
        wavelengths: Iterable[float],
        indices: Iterable[float],
        *,
        classification: object,
        source_ids: Iterable[str],
        wavelength_unit: object = "nm",
        table_uncertainties: Iterable[float | None] | None = None,
        source_url: object = None,
        doi: object = None,
        temperature_k: object = None,
        conditions: Mapping[str, str] | None = None,
        uncertainty_metadata: Mapping[str, str] | None = None,
        provenance_notes: object = None,
        display_name: object = None,
    ) -> None:
        unit = _validate_unit(wavelength_unit)
        basis = _classification(classification)
        material = _require_string(material_id, "material_id")
        version = _require_string(version_id, "version_id")
        if isinstance(source_ids, (str, bytes)):
            raise MaterialValidationError("source_ids must be a sequence of strings.")
        sources = tuple(_require_string(item, "source_ids[]") for item in source_ids)
        if not sources:
            raise MaterialValidationError("source_ids must contain at least one source identifier.")
        temperature: float | None
        try:
            if temperature_k is None:
                temperature = None
            else:
                temperature = validate_positive(temperature_k, "temperature_k")
            frozen_conditions = freeze_conditions(conditions or {}, "conditions")
            frozen_uncertainty = freeze_conditions(
                uncertainty_metadata or {}, "uncertainty_metadata"
            )
        except OpticalValidationError as exc:
            raise MaterialValidationError(str(exc)) from exc
        notes = None
        if provenance_notes is not None:
            notes = _require_string(provenance_notes, "provenance_notes")
        name = None
        if display_name is not None:
            name = _require_string(display_name, "display_name")
        provenance = Provenance(
            basis=basis,
            source_ids=sources,
            conditions=frozen_conditions,
            notes=notes,
        )
        # The table stores canonical nanometres; explicit unit conversion happens
        # once here and is repeated on import by the JSON contract.
        if isinstance(wavelengths, (str, bytes, bytearray, Mapping, Set)):
            raise MaterialValidationError("wavelengths must be an ordered sequence of numbers.")
        try:
            canonical_wavelengths = tuple(wavelength_to_nm(value, unit) for value in wavelengths)
            table = RefractiveIndexTable(
                canonical_wavelengths,
                indices,
                provenance,
                uncertainties=table_uncertainties,
            )
        except OpticalValidationError as exc:
            raise MaterialValidationError(str(exc)) from exc
        object.__setattr__(self, "material_id", material)
        object.__setattr__(self, "version_id", version)
        object.__setattr__(self, "display_name", name)
        object.__setattr__(self, "wavelength_unit", unit)
        object.__setattr__(self, "classification", basis)
        object.__setattr__(self, "source_ids", sources)
        object.__setattr__(
            self,
            "source_url",
            _optional_source(source_url, "source_url", "https://"),
        )
        object.__setattr__(self, "doi", _optional_source(doi, "doi", "10."))
        object.__setattr__(self, "temperature_k", temperature)
        object.__setattr__(self, "conditions", frozen_conditions)
        object.__setattr__(self, "uncertainty_metadata", frozen_uncertainty)
        object.__setattr__(self, "provenance_notes", notes)
        object.__setattr__(self, "table", table)

    @property
    def valid_range_nm(self) -> tuple[float, float]:
        """Inclusive valid wavelength range in canonical nanometres."""
        return self.table.range_nm

    @property
    def valid_range(self) -> tuple[float, float]:
        """Inclusive valid wavelength range in the record's declared unit."""
        lower, upper = self.valid_range_nm
        return (
            wavelength_from_nm(lower, self.wavelength_unit),
            wavelength_from_nm(upper, self.wavelength_unit),
        )

    def index_at(self, wavelength: float, *, unit: str | None = None) -> RefractiveIndexValue:
        """Return an exact sample or deterministic linear interpolation.

        ``unit`` defaults to the record's declared unit. Requests outside the
        inclusive valid range raise ``SpectralRangeError``; extrapolation is
        never performed. The returned value's ``wavelength_nm`` is canonical.
        """
        selected = self.wavelength_unit if unit is None else _validate_unit(unit, "unit")
        query_nm = wavelength_to_nm(wavelength, selected)
        return self.table.value_at(query_nm)

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-ready representation in the declared wavelength unit."""
        factor = _UNIT_TO_NM[self.wavelength_unit]
        return {
            "material_id": self.material_id,
            "version_id": self.version_id,
            "display_name": self.display_name,
            "wavelength_unit": self.wavelength_unit,
            "classification": self.classification.value,
            "wavelengths": [value / factor for value in self.table.wavelengths_nm],
            "indices": [float(value) for value in self.table.indices],
            "uncertainties": (
                None if self.table.uncertainties is None else list(self.table.uncertainties)
            ),
            "source_ids": list(self.source_ids),
            "source_url": self.source_url,
            "doi": self.doi,
            "temperature_k": self.temperature_k,
            "conditions": dict(self.conditions),
            "uncertainty_metadata": dict(self.uncertainty_metadata),
            "provenance_notes": self.provenance_notes,
        }

    def __repr__(self) -> str:
        return (
            f"OpticalMaterial(material_id={self.material_id!r}, version_id={self.version_id!r}, "
            f"classification={self.classification.value!r}, samples={len(self.table.indices)})"
        )


# Kept for type-checkers that need the exception in this module's namespace.
__all__ += ["SpectralRangeError"]
