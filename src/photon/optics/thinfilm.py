"""Coherent thin-film interference at normal incidence.

This module models a planar stack of lossless, isotropic, nonmagnetic
dielectric films between two semi-infinite media. The wavelength and thicknesses
are in nanometres, and refractive indices are finite, positive real numbers.
The incident-to-substrate order of ``layers`` is part of the contract.
Unordered ``set`` and ``frozenset`` containers are rejected rather than sorted
or reordered; the caller is responsible for supplying a deliberately ordered
iterable, including when duplicate layers are intentional.

The characteristic matrix for layer ``j`` is

    M_j = [[cos(delta_j), i sin(delta_j) / n_j],
           [i n_j sin(delta_j), cos(delta_j)]]

with ``delta_j = 2 pi n_j d_j / wavelength``. The stack matrix is
``M = M_1 M_2 ... M_N`` in incident-to-substrate order. This is the standard
characteristic-matrix boundary convention: tangential electric and magnetic
fields are continuous across each interface, with the two bounding media treated
as semi-infinite.

With substrate index ``n_s``, define ``B = M_00 + n_s M_01`` and
``C = M_10 + n_s M_11``. The amplitude coefficients and power fractions are

    r = (n_0 B - C) / (n_0 B + C)
    t = 2 n_0 / (n_0 B + C)
    R = |r|^2
    T = (n_s / n_0) |t|^2

Both powers are computed from amplitudes; ``T = 1 - R`` is not used to define
the result. An empty stack or a zero-thickness stack reduces to the bare-
interface Fresnel coefficients.

The model does not include absorption, oblique incidence, polarization, or
complex refractive indices, and it is not an experimental calibration model.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence

import numpy as np

from photon.core.exceptions import OpticalValidationError
from photon.validation.checks import require_finite, validate_positive

__all__ = [
    "MAX_OPTICAL_PHASE_RAD",
    "ROUNDOFF_TOLERANCE",
    "thinfilm_interference",
]

#: Absolute tolerance for the lossless conservation check and for accepting
#: tiny binary64 excursions before clipping returned powers to [0, 1].
ROUNDOFF_TOLERANCE = 1.0e-9

#: Largest optical phase, in radians, admitted by the solvers.
#:
#: This is a physical-domain guard, not an accuracy certificate. IEEE 754
#: binary64 spacing at magnitude ``2**33`` rad is ``2**33 / 2**52 = 2**-19`` rad
#: (~1.9e-6 rad); at ``2**53`` rad the spacing is 2 rad and the stored phase
#: carries no fractional turn. ``math.sin``/``math.cos`` evaluate the stored
#: phase accurately (<= 1 ulp here), but forming ``2*pi*n*d/lambda`` in binary64
#: leaves up to ~1e-6 rad of phase rounding near the bound, which moves reflectance
#: by ~1e-7 to 2e-6 for the tested single-layer stacks. The 1e-9 lossless conservation
#: tolerance is algebraic and cannot detect that. The bound is on the phase
#: itself rather than on ``n * d / lambda`` so that it applies unchanged to
#: normal and oblique incidence, where the phase also carries ``cos(theta_j)``.
#: At 550 nm and ``n = 1.5`` it is about ``5.06e11`` nm (506 m of film), far
#: beyond any physical interference stack.
MAX_OPTICAL_PHASE_RAD = float(2**33)


def _require_bounded_phase(phase: float, label: str) -> float:
    """Return ``phase`` if its binary64 representation stays in the documented domain.

    Raises:
        OpticalValidationError: if ``phase`` is non-finite or exceeds
            :data:`MAX_OPTICAL_PHASE_RAD`.

    The lossless ``R + T == 1`` identity is algebraic in the characteristic
    matrix, so it cannot detect phase-formation error. Rejecting the phase here
    is the only way to keep the returned reflectance inside the documented
    physical domain.
    """
    if not math.isfinite(phase):
        raise OpticalValidationError(
            f"{label} produces a non-finite optical phase; the thickness, "
            "refractive-index, and wavelength combination is outside the "
            "supported numerical range."
        )
    if abs(phase) > MAX_OPTICAL_PHASE_RAD:
        raise OpticalValidationError(
            f"{label} optical phase {abs(phase):.6g} rad exceeds the supported "
            f"bound of {MAX_OPTICAL_PHASE_RAD:.6g} rad; at this magnitude the "
            "binary64 spacing of the phase is at least 2**-19 rad and grows "
            "with the exponent, so the stored phase no longer represents the "
            "optical path and the reflectance and transmittance would not be a "
            "physical prediction that the lossless conservation identity can "
            "detect. Reduce the thickness, the index, or the wavelength range "
            "of the stack."
        )
    return phase


def _validated_layers(layers: object) -> tuple[tuple[float, float], ...]:
    """Validate the ordered outer iterable and every optical layer pair."""
    if isinstance(layers, (set, frozenset)):
        raise OpticalValidationError(
            "layers must be an ordered iterable of (n, d) pairs; set and "
            "frozenset containers do not define physical layer order."
        )
    if isinstance(layers, (str, bytes, Mapping)):
        raise OpticalValidationError(
            f"layers must be an iterable of (n, d) pairs, not a {type(layers).__name__}."
        )
    if not isinstance(layers, Iterable):
        raise OpticalValidationError(
            f"layers must be an iterable of (n, d) pairs; got {type(layers).__name__}."
        )

    validated: list[tuple[float, float]] = []
    for index, pair in enumerate(layers):
        if (
            isinstance(pair, (str, bytes, Mapping))
            or not isinstance(pair, Sequence)
            or len(pair) != 2
        ):
            raise OpticalValidationError(f"layers[{index}] must be a two-element (n, d) sequence.")
        n_value = validate_positive(
            pair[0],
            f"layers[{index}][0] (refractive index)",
        )
        d_value = require_finite(pair[1], f"layers[{index}][1] (thickness)")
        if d_value < 0.0:
            raise OpticalValidationError(
                f"layers[{index}][1] (thickness) must be non-negative; got {d_value!r}."
            )
        validated.append((n_value, d_value))
    return tuple(validated)


def _is_finite_complex(value: complex) -> bool:
    """Return whether both parts of a complex value are finite."""
    return math.isfinite(value.real) and math.isfinite(value.imag)


def thinfilm_interference(
    wavelength_nm: float,
    layers: Iterable[tuple[float, float]],
    n_incident: float = 1.0,
    n_substrate: float = 1.0,
) -> tuple[float, float]:
    """Return reflected and transmitted power fractions for a thin-film stack.

    Parameters
    ----------
    wavelength_nm
        Incident wavelength in nanometres. Must be finite and strictly positive.
    layers
        An ordered iterable of ``(n, d)`` pairs from the incident medium to the
        substrate. The caller is responsible for that iteration order; unordered
        ``set`` and ``frozenset`` containers are rejected and are never sorted or
        inferred. Each pair must be a two-element sequence (for example a tuple
        or list). Duplicate layers are retained. ``n`` is a finite, real,
        strictly positive refractive index; ``d`` is a finite, nonnegative
        thickness in nanometres. Generators are consumed once. An empty ordered
        iterable is the bare-interface case.
    n_incident
        Refractive index of the semi-infinite incident medium. Must be finite,
        real, and strictly positive.
    n_substrate
        Refractive index of the semi-infinite substrate. Must be finite, real,
        and strictly positive.

    Returns
    -------
    tuple[float, float]
        ``(R, T)``, the reflected and transmitted power fractions. The values
        are checked for finiteness, bounds, and lossless conservation
        ``R + T = 1`` within an absolute tolerance of
        :data:`ROUNDOFF_TOLERANCE` before any tiny binary64 excursion is clipped
        to the closed interval ``[0, 1]``.

    Raises
    ------
    OpticalValidationError
        If an input is invalid, the layer container or pair shape is malformed,
        or the calculation reaches a nonfinite or unsupported numerical range.
    """
    wavelength = validate_positive(wavelength_nm, "wavelength_nm")
    n0 = validate_positive(n_incident, "n_incident")
    n_s = validate_positive(n_substrate, "n_substrate")
    validated_layers = _validated_layers(layers)

    matrix = np.eye(2, dtype=np.complex128)

    for index, (n_j, d_j) in enumerate(validated_layers):
        phase = 2.0 * math.pi * n_j * d_j / wavelength
        _require_bounded_phase(phase, f"layers[{index}]")
        try:
            cos_phase = math.cos(phase)
            sin_phase = math.sin(phase)
        except (OverflowError, ValueError) as exc:
            raise OpticalValidationError(
                f"layers[{index}] optical phase is outside the supported trigonometric range."
            ) from exc
        if not (math.isfinite(cos_phase) and math.isfinite(sin_phase)):
            raise OpticalValidationError(
                f"layers[{index}] produces non-finite trigonometric terms."
            )

        layer_matrix = np.array(
            [
                [cos_phase, 1j * (sin_phase / n_j)],
                [1j * (n_j * sin_phase), cos_phase],
            ],
            dtype=np.complex128,
        )
        if not bool(np.all(np.isfinite(layer_matrix))):
            raise OpticalValidationError(
                f"layers[{index}] produces non-finite characteristic-matrix "
                "entries; the index or thickness is outside the supported "
                "numerical range."
            )

        try:
            with np.errstate(over="raise", invalid="raise", divide="raise"):
                matrix = matrix @ layer_matrix
        except FloatingPointError as exc:
            raise OpticalValidationError(
                f"layers[{index}] causes matrix arithmetic to overflow; the "
                "layer stack is outside the supported numerical range."
            ) from exc
        if not bool(np.all(np.isfinite(matrix))):
            raise OpticalValidationError(
                f"layers[{index}] produces a non-finite stack matrix; "
                "the layer stack is outside the supported numerical range."
            )

    m00 = complex(matrix[0, 0])
    m01 = complex(matrix[0, 1])
    m10 = complex(matrix[1, 0])
    m11 = complex(matrix[1, 1])

    b_field = m00 + n_s * m01
    c_field = m10 + n_s * m11
    if not (_is_finite_complex(b_field) and _is_finite_complex(c_field)):
        raise OpticalValidationError(
            "Boundary-field evaluation is outside the supported numerical range."
        )

    numerator = n0 * b_field - c_field
    denominator = n0 * b_field + c_field
    if not (_is_finite_complex(numerator) and _is_finite_complex(denominator)):
        raise OpticalValidationError(
            "Reflection and transmission amplitudes are outside the supported numerical range."
        )
    if denominator == 0:
        raise OpticalValidationError(
            "The boundary-field denominator is zero; the transfer-matrix "
            "calculation is singular at this wavelength."
        )

    r_amplitude = numerator / denominator
    t_amplitude = (2.0 * n0) / denominator
    if not (_is_finite_complex(r_amplitude) and _is_finite_complex(t_amplitude)):
        raise OpticalValidationError(
            "Reflection or transmission amplitude is non-finite at this wavelength."
        )

    reflectance = abs(r_amplitude) ** 2
    index_ratio = n_s / n0
    transmittance = index_ratio * (abs(t_amplitude) ** 2)
    if not (
        math.isfinite(index_ratio) and math.isfinite(reflectance) and math.isfinite(transmittance)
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

    # Only now accept tiny binary64 excursions; a substantial error already
    # raised above.
    reflectance = min(max(reflectance, 0.0), 1.0)
    transmittance = min(max(transmittance, 0.0), 1.0)
    return float(reflectance), float(transmittance)
