"""Propagating oblique-incidence thin-film optics for s and p polarization.

The layer stack is lossless, nonmagnetic, and real-index. The incident angle
is measured from the surface normal. This module models propagating waves only:
absorption, evanescent waves, and total internal reflection are rejected.
"""

from __future__ import annotations

import math
from collections.abc import Iterable

import numpy as np

from photon.core.exceptions import OpticalValidationError
from photon.optics.thinfilm import (
    ROUNDOFF_TOLERANCE,
    _is_finite_complex,
    _validated_layers,
)
from photon.validation.checks import require_finite, validate_positive

__all__ = ["NEAR_CRITICAL_TOLERANCE", "thinfilm_oblique"]

#: Conservative c_j^2 guard below which a wave is treated as critical or
#: nonpropagating instead of being evaluated with a near-zero cosine.
NEAR_CRITICAL_TOLERANCE = 1.0e-12


def _propagation_cosine(q: float, n: float, label: str) -> float:
    ratio = q / n
    if ratio >= 1.0:
        raise OpticalValidationError(
            f"{label} is at or beyond critical incidence and is not propagating "
            "at this angle; the tangential wavevector reaches or exceeds the "
            "medium's optical momentum."
        )
    c_squared = 1.0 - ratio * ratio
    if c_squared <= NEAR_CRITICAL_TOLERANCE:
        raise OpticalValidationError(
            f"{label} is at or too near critical incidence for the supported "
            f"numerical range (cosine squared <= {NEAR_CRITICAL_TOLERANCE:g})."
        )
    c_j = math.sqrt(c_squared)
    if not math.isfinite(c_j) or c_j <= 0.0:
        raise OpticalValidationError(f"{label} has a nonfinite or nonpositive propagation cosine.")
    return c_j


def _admittance(n: float, c_j: float, polarization: str, label: str) -> float:
    y_j = n * c_j if polarization == "s" else n / c_j
    if not math.isfinite(y_j) or y_j <= 0.0:
        raise OpticalValidationError(
            f"{label} produces a nonfinite or nonpositive optical admittance."
        )
    return y_j


def thinfilm_oblique(
    wavelength_nm: float,
    layers: Iterable[tuple[float, float]],
    *,
    angle_deg: float,
    polarization: str,
    n_incident: float = 1.0,
    n_substrate: float = 1.0,
) -> tuple[float, float]:
    """Return propagating s- or p-polarized power fractions at oblique incidence.

    Parameters
    ----------
    wavelength_nm
        Incident wavelength in nanometres. Must be finite and strictly positive.
    layers
        An ordered iterable of ``(n, d)`` pairs from the incident medium to the
        substrate. The caller is responsible for iteration order and intentional
        duplicates. Ordered lists, tuples, and one-shot iterables are accepted;
        unordered ``set``/``frozenset`` containers are rejected. ``n`` must be a
        finite positive real refractive index and ``d`` a finite nonnegative
        thickness in nanometres. Zero-thickness layers are identity after input
        validation.
    angle_deg
        Finite incidence angle in degrees from the surface normal, with
        ``0 <= angle_deg < 90``.
    polarization
        Exactly ``"s"`` or ``"p"``. The channels are independent scalar
        calculations.
    n_incident, n_substrate
        Finite positive real indices of the semi-infinite bounding media.

    Returns
    -------
    tuple[float, float]
        ``(R, T)`` power fractions, with transmitted power computed from the
        tangential-field amplitude and the exit-to-entry admittance ratio. Bounds
        and lossless conservation are checked to an absolute tolerance of
        :data:`photon.optics.thinfilm.ROUNDOFF_TOLERANCE` before tiny roundoff
        excursions are clipped.

    Raises
    ------
    OpticalValidationError
        For invalid inputs, unordered layers, critical or nonpropagating cases,
        near-critical numerical cases, or nonfinite/unsupported arithmetic.
    """
    wavelength = validate_positive(wavelength_nm, "wavelength_nm")
    n0 = validate_positive(n_incident, "n_incident")
    n_s = validate_positive(n_substrate, "n_substrate")
    validated_layers = _validated_layers(layers)

    angle = require_finite(angle_deg, "angle_deg")
    if angle < 0.0 or angle >= 90.0:
        raise OpticalValidationError("angle_deg must be in [0, 90).")
    if not isinstance(polarization, str) or polarization not in ("s", "p"):
        raise OpticalValidationError("polarization must be exactly 's' or 'p'.")

    q = n0 * math.sin(math.radians(angle))
    if not math.isfinite(q):
        raise OpticalValidationError(
            "The tangential wavevector is outside the supported numerical range."
        )

    c0 = _propagation_cosine(q, n0, "incident medium")
    c_s = _propagation_cosine(q, n_s, "substrate medium")
    y0 = _admittance(n0, c0, polarization, "incident medium")
    y_sub = _admittance(n_s, c_s, polarization, "substrate medium")

    matrix = np.eye(2, dtype=np.complex128)

    for index, (n_j, d_j) in enumerate(validated_layers):
        if d_j == 0.0:
            continue

        label = f"layers[{index}]"
        c_j = _propagation_cosine(q, n_j, label)
        y_j = _admittance(n_j, c_j, polarization, label)
        phase = 2.0 * math.pi * n_j * d_j * c_j / wavelength
        if not math.isfinite(phase):
            raise OpticalValidationError(
                f"{label} produces a non-finite optical phase; the thickness, "
                "index, and propagation angle are outside the supported "
                "numerical range."
            )
        try:
            cos_phase = math.cos(phase)
            sin_phase = math.sin(phase)
        except (OverflowError, ValueError) as exc:
            raise OpticalValidationError(
                f"{label} optical phase is outside the supported trigonometric range."
            ) from exc
        if not (math.isfinite(cos_phase) and math.isfinite(sin_phase)):
            raise OpticalValidationError(f"{label} produces non-finite trigonometric terms.")

        layer_matrix = np.array(
            [
                [cos_phase, 1j * (sin_phase / y_j)],
                [1j * (y_j * sin_phase), cos_phase],
            ],
            dtype=np.complex128,
        )
        if not bool(np.all(np.isfinite(layer_matrix))):
            raise OpticalValidationError(
                f"{label} produces non-finite characteristic-matrix entries; "
                "the admittance or phase is outside the supported numerical range."
            )

        try:
            with np.errstate(over="raise", invalid="raise", divide="raise"):
                matrix = matrix @ layer_matrix
        except FloatingPointError as exc:
            raise OpticalValidationError(
                f"{label} causes matrix arithmetic to overflow; the layer stack "
                "is outside the supported numerical range."
            ) from exc
        if not bool(np.all(np.isfinite(matrix))):
            raise OpticalValidationError(
                f"{label} produces a non-finite stack matrix; the layer stack "
                "is outside the supported numerical range."
            )

    m00 = complex(matrix[0, 0])
    m01 = complex(matrix[0, 1])
    m10 = complex(matrix[1, 0])
    m11 = complex(matrix[1, 1])

    b_field = m00 + y_sub * m01
    c_field = m10 + y_sub * m11
    if not (_is_finite_complex(b_field) and _is_finite_complex(c_field)):
        raise OpticalValidationError(
            "Boundary-field evaluation is outside the supported numerical range."
        )

    numerator = y0 * b_field - c_field
    denominator = y0 * b_field + c_field
    if not (_is_finite_complex(numerator) and _is_finite_complex(denominator)):
        raise OpticalValidationError(
            "Reflection and transmission amplitudes are outside the supported numerical range."
        )
    if denominator == 0:
        raise OpticalValidationError(
            "The boundary-field denominator is zero; the transfer-matrix "
            "calculation is singular at this wavelength and angle."
        )

    r_amplitude = numerator / denominator
    t_amplitude = (2.0 * y0) / denominator
    if not (_is_finite_complex(r_amplitude) and _is_finite_complex(t_amplitude)):
        raise OpticalValidationError(
            "Reflection or transmission amplitude is non-finite at this wavelength and angle."
        )

    admittance_ratio = y_sub / y0
    if not math.isfinite(admittance_ratio):
        raise OpticalValidationError(
            "The exit-to-entry admittance ratio is outside the supported numerical range."
        )
    reflectance = abs(r_amplitude) ** 2
    transmittance = admittance_ratio * (abs(t_amplitude) ** 2)
    if not (
        math.isfinite(reflectance)
        and math.isfinite(transmittance)
        and math.isfinite(admittance_ratio)
    ):
        raise OpticalValidationError(
            "Reflected or transmitted power is outside the supported numerical range."
        )

    if (
        reflectance < -ROUNDOFF_TOLERANCE
        or reflectance > 1.0 + ROUNDOFF_TOLERANCE
        or transmittance < -ROUNDOFF_TOLERANCE
        or transmittance > 1.0 + ROUNDOFF_TOLERANCE
    ):
        raise OpticalValidationError(
            "Reflected or transmitted power is outside the physical [0, 1] "
            f"bounds beyond the {ROUNDOFF_TOLERANCE:g} roundoff tolerance."
        )
    if abs(reflectance + transmittance - 1.0) > ROUNDOFF_TOLERANCE:
        raise OpticalValidationError(
            "The lossless conservation check failed: R + T differs from 1 by "
            f"{abs(reflectance + transmittance - 1.0):.3g}, beyond the "
            f"{ROUNDOFF_TOLERANCE:g} roundoff tolerance."
        )

    reflectance = min(max(reflectance, 0.0), 1.0)
    transmittance = min(max(transmittance, 0.0), 1.0)
    return float(reflectance), float(transmittance)
