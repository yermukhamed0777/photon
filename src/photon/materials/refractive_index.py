"""Immutable wavelength-dependent real refractive-index tables."""

from __future__ import annotations

import bisect
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from photon.core.exceptions import OpticalValidationError, SpectralRangeError
from photon.core.provenance import Provenance, ValueBasis
from photon.validation.checks import require_finite, validate_positive

__all__ = ["RefractiveIndexTable", "RefractiveIndexValue"]


def _ordered_values(values: object, name: str) -> tuple[object, ...]:
    if isinstance(values, (str, bytes, Mapping, set, frozenset)) or not isinstance(
        values,
        Iterable,
    ):
        raise OpticalValidationError(
            f"{name} must be an ordered iterable; got {type(values).__name__}."
        )
    return tuple(values)


def _validated_provenance(provenance: object) -> Provenance:
    if not isinstance(provenance, Provenance):
        raise OpticalValidationError("provenance must be a Provenance instance.")
    if provenance.basis is ValueBasis.UNKNOWN:
        raise OpticalValidationError(
            "A numeric refractive-index table requires a basis other than 'unknown'."
        )
    if not provenance.source_ids:
        raise OpticalValidationError(
            "A numeric refractive-index table requires at least one source_id."
        )
    return provenance


class RefractiveIndexValue(float):
    """Read-only float-compatible index value with sample/interpolation status.

    ``uncertainty`` is the absolute uncertainty on the refractive index in the
    same units as the index (dimensionless). It is ``None`` when no uncertainty
    is available for this sample or interpolated estimate; missing uncertainty
    is never fabricated or inferred.
    """

    __slots__ = ("wavelength_nm", "_is_interpolated", "_uncertainty")

    wavelength_nm: float
    _is_interpolated: bool
    _uncertainty: float | None

    def __new__(
        cls,
        value: float,
        *,
        wavelength_nm: float,
        is_interpolated: bool,
        uncertainty: float | None = None,
    ) -> RefractiveIndexValue:
        instance = super().__new__(cls, value)
        object.__setattr__(instance, "wavelength_nm", wavelength_nm)
        object.__setattr__(instance, "_is_interpolated", bool(is_interpolated))
        object.__setattr__(instance, "_uncertainty", uncertainty)
        return instance

    @property
    def value(self) -> float:
        return float(self)

    @property
    def is_interpolated(self) -> bool:
        return self._is_interpolated

    @property
    def is_sample(self) -> bool:
        return not self._is_interpolated

    @property
    def uncertainty(self) -> float | None:
        """Absolute uncertainty on the index, or ``None`` when unavailable."""
        return self._uncertainty

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("RefractiveIndexValue is immutable.")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("RefractiveIndexValue is immutable.")


@dataclass(frozen=True, init=False)
class RefractiveIndexTable:
    """Ordered real-index samples with linear interpolation and provenance.

    ``uncertainties=None`` means no uncertainty data were supplied. When a
    sequence is supplied, each entry is either ``None`` (missing) or a finite
    non-negative absolute uncertainty. At a sample knot, the returned
    :class:`RefractiveIndexValue` carries that knot's uncertainty. For an
    interpolated estimate, the returned uncertainty is the deterministic linear
    bracket combination ``u_left + (u_right - u_left) * fraction`` when both
    bracketing uncertainties are present, and ``None`` otherwise (missing is
    never fabricated). This per-index uncertainty does not by itself propagate
    through optical models; see ``photon.optics.indexed_sweep`` for the separate,
    explicitly-labeled propagation mode.
    """

    wavelengths_nm: tuple[float, ...]
    indices: tuple[float, ...]
    provenance: Provenance
    uncertainties: tuple[float | None, ...] | None

    def __init__(
        self,
        wavelengths_nm: Iterable[float],
        indices: Iterable[float],
        provenance: Provenance,
        *,
        uncertainties: Iterable[float | None] | None = None,
    ) -> None:
        wavelength_values = _ordered_values(wavelengths_nm, "wavelengths_nm")
        index_values = _ordered_values(indices, "indices")
        if len(wavelength_values) != len(index_values):
            raise OpticalValidationError("wavelengths_nm and indices must have the same length.")
        if len(wavelength_values) < 2:
            raise OpticalValidationError("A refractive-index table requires at least two samples.")

        validated_wavelengths = tuple(
            validate_positive(value, f"wavelengths_nm[{index}]")
            for index, value in enumerate(wavelength_values)
        )
        validated_indices = tuple(
            validate_positive(value, f"indices[{index}]")
            for index, value in enumerate(index_values)
        )
        for index in range(1, len(validated_wavelengths)):
            previous = validated_wavelengths[index - 1]
            current = validated_wavelengths[index]
            if current == previous:
                raise OpticalValidationError(
                    f"wavelengths_nm contains duplicate sample at index {index}."
                )
            if current < previous:
                raise OpticalValidationError("wavelengths_nm must be strictly increasing.")

        validated_uncertainties: tuple[float | None, ...] | None
        if uncertainties is None:
            validated_uncertainties = None
        else:
            raw_uncertainties = _ordered_values(uncertainties, "uncertainties")
            if len(raw_uncertainties) != len(validated_indices):
                raise OpticalValidationError("uncertainties must have the same length as indices.")
            uncertainty_values: list[float | None] = []
            for index, value in enumerate(raw_uncertainties):
                if value is None:
                    uncertainty_values.append(None)
                    continue
                uncertainty = require_finite(value, f"uncertainties[{index}]")
                if uncertainty < 0.0:
                    raise OpticalValidationError(
                        f"uncertainties[{index}] must be non-negative; got {uncertainty!r}."
                    )
                uncertainty_values.append(uncertainty)
            validated_uncertainties = tuple(uncertainty_values)

        object.__setattr__(self, "wavelengths_nm", validated_wavelengths)
        object.__setattr__(self, "indices", validated_indices)
        object.__setattr__(self, "provenance", _validated_provenance(provenance))
        object.__setattr__(self, "uncertainties", validated_uncertainties)

    @property
    def range_nm(self) -> tuple[float, float]:
        """Return the inclusive sample range as (minimum, maximum)."""
        return (self.wavelengths_nm[0], self.wavelengths_nm[-1])

    def value_at(self, wavelength_nm: float) -> RefractiveIndexValue:
        """Return an exact sample or a linear estimate strictly inside the range.

        The returned value carries the sample's uncertainty at a knot, or the
        deterministic linear bracket combination of the two bracketing
        uncertainties for an interpolated estimate. If either bracket
        uncertainty is missing (or ``uncertainties`` is ``None``), the returned
        uncertainty is ``None``.
        """
        query = validate_positive(wavelength_nm, "wavelength_nm")
        lower, upper = self.range_nm
        if query < lower or query > upper:
            raise SpectralRangeError(
                f"Requested wavelength_nm {query:g} is outside the table range "
                f"[{lower:g}, {upper:g}] nm; extrapolation is not performed."
            )

        uncertainties = self.uncertainties
        position = bisect.bisect_left(self.wavelengths_nm, query)
        if position < len(self.wavelengths_nm) and self.wavelengths_nm[position] == query:
            knot_uncertainty = None if uncertainties is None else uncertainties[position]
            return RefractiveIndexValue(
                self.indices[position],
                wavelength_nm=query,
                is_interpolated=False,
                uncertainty=knot_uncertainty,
            )

        left = position - 1
        right = position
        w_left = self.wavelengths_nm[left]
        w_right = self.wavelengths_nm[right]
        fraction = (query - w_left) / (w_right - w_left)
        value = self.indices[left] + (self.indices[right] - self.indices[left]) * fraction
        uncertainty: float | None = None
        if uncertainties is not None:
            u_left = uncertainties[left]
            u_right = uncertainties[right]
            if u_left is not None and u_right is not None:
                uncertainty = u_left + (u_right - u_left) * fraction
        return RefractiveIndexValue(
            value,
            wavelength_nm=query,
            is_interpolated=True,
            uncertainty=uncertainty,
        )

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-ready descriptive representation."""
        return {
            "wavelengths_nm": [float(value) for value in self.wavelengths_nm],
            "indices": [float(value) for value in self.indices],
            "uncertainties": (None if self.uncertainties is None else list(self.uncertainties)),
            "provenance": self.provenance.to_dict(),
        }
