"""Validated spectral transmittance data and interpolation."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from numbers import Real

import numpy as np
from numpy.typing import NDArray

from photon.core.exceptions import (
    SpectralRangeError,
    SpectralValidationError,
)

FloatArray = NDArray[np.float64]


class OutOfRangeBehavior(str, Enum):
    """Explicit behavior for wavelengths outside a spectral dataset."""

    RAISE = "raise"
    NAN = "nan"


def _numeric_array(
    value: Sequence[float] | FloatArray,
    name: str,
) -> FloatArray:
    if isinstance(value, (str, bytes)):
        raise SpectralValidationError(f"{name} must be a one-dimensional numeric sequence.")
    array_source: object = value
    if isinstance(value, np.ndarray):
        if value.dtype == np.bool_ or not (
            np.issubdtype(value.dtype, np.integer) or np.issubdtype(value.dtype, np.floating)
        ):
            raise SpectralValidationError(
                f"{name} must contain only real numeric values (not booleans, "
                "strings, complex numbers, or objects)."
            )
    else:
        try:
            items = tuple(value)
        except TypeError as exc:
            raise SpectralValidationError(
                f"{name} must be a one-dimensional numeric sequence."
            ) from exc
        if any(isinstance(item, (bool, complex)) or not isinstance(item, Real) for item in items):
            raise SpectralValidationError(
                f"{name} must contain only real numeric values (not booleans, "
                "strings, or complex numbers)."
            )
        array_source = items
    try:
        array = np.array(array_source, dtype=np.float64, copy=True)
    except (TypeError, ValueError) as exc:
        raise SpectralValidationError(f"{name} must contain numeric values.") from exc
    if array.ndim != 1:
        raise SpectralValidationError(
            f"{name} must be one-dimensional; got {array.ndim} dimensions."
        )
    if not bool(np.all(np.isfinite(array))):
        raise SpectralValidationError(f"{name} must contain only finite values.")
    return array


def _behavior(value: OutOfRangeBehavior | str) -> OutOfRangeBehavior:
    try:
        return OutOfRangeBehavior(value)
    except ValueError as exc:
        raise SpectralValidationError("out_of_range must be 'raise' or 'nan'.") from exc


@dataclass(frozen=True, init=False, eq=False)
class SpectralTransmission:
    """A validated transmittance spectrum on a strictly increasing wavelength grid.

    Wavelengths are in nanometres, transmittance is dimensionless in [0, 1].
    Interpolation is piecewise linear over the original samples. Out-of-range
    requests raise by default and are never extrapolated.
    """

    wavelengths_nm: FloatArray
    transmittance: FloatArray

    def __init__(
        self,
        wavelengths_nm: Sequence[float] | FloatArray,
        transmittance: Sequence[float] | FloatArray,
    ) -> None:
        wavelengths = _numeric_array(wavelengths_nm, "wavelengths_nm")
        values = _numeric_array(transmittance, "transmittance")
        if wavelengths.size != values.size:
            raise SpectralValidationError(
                "wavelengths_nm and transmittance must have the same length."
            )
        if wavelengths.size < 2:
            raise SpectralValidationError("A spectral dataset requires at least two samples.")
        if bool(np.any(wavelengths <= 0.0)):
            raise SpectralValidationError("Wavelengths must be greater than zero nanometres.")
        differences = np.diff(wavelengths)
        if bool(np.any(differences == 0.0)):
            raise SpectralValidationError("Duplicate wavelengths are not allowed.")
        if bool(np.any(differences < 0.0)):
            raise SpectralValidationError("Wavelengths must be strictly increasing.")
        if bool(np.any(values < 0.0)) or bool(np.any(values > 1.0)):
            raise SpectralValidationError(
                "Transmittance values must be within the closed interval [0, 1]."
            )
        # Normalize negative zero so value equality and the byte-based hash agree.
        values[values == 0.0] = 0.0
        wavelengths.setflags(write=False)
        values.setflags(write=False)
        object.__setattr__(self, "wavelengths_nm", wavelengths)
        object.__setattr__(self, "transmittance", values)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, SpectralTransmission):
            return False
        return bool(
            np.array_equal(self.wavelengths_nm, other.wavelengths_nm)
            and np.array_equal(self.transmittance, other.transmittance)
        )

    def __hash__(self) -> int:
        # The arrays are read-only float64 buffers after validation, so the bytes
        # are a stable basis for a hash consistent with value equality.
        return hash((self.wavelengths_nm.tobytes(), self.transmittance.tobytes()))

    @property
    def range_nm(self) -> tuple[float, float]:
        """Return the inclusive wavelength range as (minimum, maximum)."""
        return (float(self.wavelengths_nm[0]), float(self.wavelengths_nm[-1]))

    def interpolate(
        self,
        wavelengths_nm: Sequence[float] | FloatArray,
        *,
        out_of_range: OutOfRangeBehavior | str = OutOfRangeBehavior.RAISE,
    ) -> FloatArray:
        """Interpolate at the requested wavelengths.

        In-range queries use linear interpolation. Out-of-range queries raise
        :class:`SpectralRangeError` by default; with ``out_of_range="nan"`` they
        receive ``nan`` and no extrapolation is attempted.
        """
        behavior = _behavior(out_of_range)
        queries = _numeric_array(wavelengths_nm, "query wavelengths_nm")
        result = np.empty(queries.shape, dtype=np.float64)
        minimum, maximum = self.range_nm
        in_range = (queries >= minimum) & (queries <= maximum)
        outside = ~in_range
        if bool(np.any(outside)) and behavior is OutOfRangeBehavior.RAISE:
            invalid = queries[outside]
            raise SpectralRangeError(
                f"Requested wavelength(s) {invalid.tolist()} are outside the dataset "
                f"range [{minimum:g}, {maximum:g}] nm. Extrapolation is not performed."
            )
        result[outside] = np.nan
        if bool(np.any(in_range)):
            result[in_range] = np.interp(
                queries[in_range],
                self.wavelengths_nm,
                self.transmittance,
            )
        return result

    def value_at(
        self,
        wavelength_nm: float,
        *,
        out_of_range: OutOfRangeBehavior | str = OutOfRangeBehavior.RAISE,
    ) -> float:
        """Interpolate at one wavelength."""
        return float(self.interpolate([wavelength_nm], out_of_range=out_of_range)[0])

    def multiply(self, other: SpectralTransmission) -> SpectralTransmission:
        """Multiply two spectra over their overlapping wavelength range.

        The output is sampled at the union of both grids' breakpoints within the
        overlap. Between those points the product of two piecewise-linear
        functions is represented by linear interpolation, which is a documented
        discretization rather than an exact symbolic product.
        """
        if not isinstance(other, SpectralTransmission):
            raise SpectralValidationError("other must be a SpectralTransmission.")
        lower = max(self.range_nm[0], other.range_nm[0])
        upper = min(self.range_nm[1], other.range_nm[1])
        if lower > upper:
            raise SpectralRangeError(
                "Spectral datasets do not overlap; no common wavelength range exists."
            )
        own = self.wavelengths_nm[(self.wavelengths_nm >= lower) & (self.wavelengths_nm <= upper)]
        foreign = other.wavelengths_nm[
            (other.wavelengths_nm >= lower) & (other.wavelengths_nm <= upper)
        ]
        grid = np.unique(np.concatenate((own, foreign)))
        if grid.size < 2:
            raise SpectralRangeError(
                "The overlapping wavelength range contains fewer than two distinct sample points."
            )
        products = self.interpolate(grid) * other.interpolate(grid)
        return SpectralTransmission(grid, products)

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-ready representation."""
        return {
            "wavelengths_nm": [float(value) for value in self.wavelengths_nm],
            "transmittance": [float(value) for value in self.transmittance],
        }
