"""Coherent thin-film interference at normal incidence with complex indices.

This module is a separate absorbing-film model. It does not change
``thinfilm_interference`` or ``thinfilm_oblique``, and it does not read
real-index tables. Callers must supply extinction explicitly as ``n + ik`` or
as an ``(n, k)`` pair.

The complex refractive index uses the convention ``N = n + i k`` with
``n > 0`` and ``k >= 0``. Positive ``k`` is absorption. Gain media
(``k < 0``) are rejected. The incident medium is a finite, positive, real
index: power is normalized in a lossless incident half-space. The substrate
may be real or complex. Finite films may absorb. Wavelengths and thicknesses
are in nanometres.

The characteristic matrix for layer ``j`` is

    M_j = [[cos(delta_j), -i sin(delta_j) / N_j],
           [-i N_j sin(delta_j), cos(delta_j)]]

with ``delta_j = 2 pi N_j d_j / wavelength``. The off-diagonal signs are the
form consistent with ``N = n + i k`` and a decaying wave when ``k > 0``. At
``k = 0`` the reflected and transmitted powers agree with the lossless
normal-incidence solver, whose real-index matrix writes the opposite
imaginary sign.

The stack matrix is ``M = M_1 M_2 ... M_N`` in incident-to-substrate order.
With substrate index ``N_s``,

    B = M_00 + N_s M_01
    C = M_10 + N_s M_11
    r = (n_0 B - C) / (n_0 B + C)
    t = 2 n_0 / (n_0 B + C)
    R = |r|^2
    T = Re(N_s) / n_0 |t|^2

``T`` is the power crossing into the substrate. Absorption inside a
semi-infinite substrate is not reported as film absorptance. Film
absorptance ``A`` is computed from the time-averaged Poynting flux at the
incident face, not as ``1 - R - T``. Conservation ``R + T + A = 1`` is then
an independent check.

The model is normal-incidence, isotropic, and nonmagnetic. It is not an
oblique, evanescent, or experimental-calibration model, and it ships no
published ``n/k`` data.
"""

from __future__ import annotations

import cmath
import math
from collections.abc import Iterable, Mapping, Sequence
from numbers import Complex, Real

import numpy as np

from photon.core.exceptions import OpticalValidationError
from photon.materials.refractive_index import RefractiveIndexTable
from photon.validation.checks import require_finite, validate_positive

__all__ = ["ROUNDOFF_TOLERANCE", "thinfilm_absorbing"]

#: Absolute tolerance for the absorbing conservation check ``R + T + A = 1``
#: and for accepting tiny binary64 excursions before clipping returned powers
#: to ``[0, 1]``. This tolerance applies only to this model.
ROUNDOFF_TOLERANCE = 1.0e-9


def _is_finite_complex(value: complex) -> bool:
    """Return whether both parts of a complex value are finite."""
    return math.isfinite(value.real) and math.isfinite(value.imag)


def _reject_real_index_table(value: object, name: str) -> None:
    """Refuse real-index tables; they are never upgraded to extinction."""
    if isinstance(value, RefractiveIndexTable):
        raise OpticalValidationError(
            f"{name} is a real-index table; this absorbing model does not "
            "read or upgrade real-index tables. Supply explicit n+ik or "
            "(n, k) values."
        )


def _validated_nk(n_value: object, k_value: object, name: str) -> complex:
    """Return ``n + i k`` after validating a passive complex index."""
    n_real = require_finite(n_value, f"{name} (n)")
    k_real = require_finite(k_value, f"{name} (k)")
    if n_real <= 0.0:
        raise OpticalValidationError(f"{name} (n) must be greater than zero; got {n_real!r}.")
    if k_real < 0.0:
        raise OpticalValidationError(
            f"{name} (k) must be nonnegative; got {k_real!r}. Negative k is gain "
            "and is outside this passive absorbing-film domain."
        )
    return complex(n_real, k_real)


def _validated_complex_index(value: object, name: str) -> complex:
    """Accept a real lossless index or an explicit complex ``n + ik``."""
    _reject_real_index_table(value, name)
    if isinstance(value, bool):
        raise OpticalValidationError(f"{name} must be a refractive index; got {value!r}.")
    if isinstance(value, Real):
        return _validated_nk(value, 0.0, name)
    if isinstance(value, Complex):
        return _validated_nk(value.real, value.imag, name)
    raise OpticalValidationError(
        f"{name} must be a real index or a complex n+ik value; got {value!r}."
    )


def _validated_layers(layers: object) -> tuple[tuple[complex, float], ...]:
    """Validate the ordered outer iterable and every absorbing layer."""
    _reject_real_index_table(layers, "layers")
    if isinstance(layers, (set, frozenset)):
        raise OpticalValidationError(
            "layers must be an ordered iterable of (n, k, d) or (n+ik, d) "
            "entries; set and frozenset containers do not define physical "
            "layer order."
        )
    if isinstance(layers, (str, bytes, Mapping)):
        raise OpticalValidationError(
            f"layers must be an iterable of absorbing layer entries, not a {type(layers).__name__}."
        )
    if not isinstance(layers, Iterable):
        raise OpticalValidationError(
            f"layers must be an iterable of absorbing layer entries; got {type(layers).__name__}."
        )

    validated: list[tuple[complex, float]] = []
    for index, entry in enumerate(layers):
        _reject_real_index_table(entry, f"layers[{index}]")
        if isinstance(entry, (str, bytes, Mapping)) or not isinstance(entry, Sequence):
            raise OpticalValidationError(
                f"layers[{index}] must be an (n, k, d) or (n+ik, d) sequence."
            )
        if len(entry) == 3:
            n_index = _validated_nk(
                entry[0],
                entry[1],
                f"layers[{index}]",
            )
            thickness_value = entry[2]
        elif len(entry) == 2:
            raw_index = entry[0]
            if isinstance(raw_index, Real):
                raise OpticalValidationError(
                    f"layers[{index}] real (n, d) pairs are the lossless "
                    "contract; this absorbing model requires (n, k, d) or "
                    "complex (n+ik, d)."
                )
            n_index = _validated_complex_index(raw_index, f"layers[{index}][0]")
            thickness_value = entry[1]
        else:
            raise OpticalValidationError(
                f"layers[{index}] must be an (n, k, d) triple or a complex (n+ik, d) pair."
            )
        thickness = require_finite(thickness_value, f"layers[{index}] thickness")
        if thickness < 0.0:
            raise OpticalValidationError(
                f"layers[{index}] thickness must be nonnegative; got {thickness!r}."
            )
        validated.append((n_index, thickness))
    return tuple(validated)


def _clip_unit_interval(value: float) -> float:
    """Clip a power already accepted within the roundoff tolerance."""
    return min(max(value, 0.0), 1.0)


def thinfilm_absorbing(
    wavelength_nm: float,
    layers: Iterable[tuple[float, float, float] | tuple[complex, float]],
    n_incident: float = 1.0,
    n_substrate: float | complex = 1.0,
) -> tuple[float, float, float]:
    """Return reflected, transmitted, and absorbed power fractions.

    Parameters
    ----------
    wavelength_nm
        Incident wavelength in nanometres. Must be finite and strictly positive.
    layers
        An ordered iterable of absorbing films from the incident medium to the
        substrate. Each entry is either an ``(n, k, d)`` triple of real numbers
        or a complex ``(n+ik, d)`` pair. Real ``(n, d)`` pairs are rejected.
        ``n`` must be finite and strictly positive; ``k`` must be finite and
        nonnegative; ``d`` is a finite nonnegative thickness in nanometres.
        Unordered ``set`` and ``frozenset`` containers are rejected. Duplicate
        layers are retained. Generators are consumed once. An empty ordered
        iterable is the bare-interface case. Real-index tables are rejected.
    n_incident
        Refractive index of the semi-infinite incident medium. Must be finite,
        real, and strictly positive. A complex incident index is rejected.
    n_substrate
        Index of the semi-infinite substrate. A real value is lossless. A
        complex value is ``n + ik`` with ``n > 0`` and ``k >= 0``. Real-index
        tables are rejected.

    Returns
    -------
    tuple[float, float, float]
        ``(R, T, A)``. ``R`` and ``T`` are computed from amplitudes. ``T`` is
        the power crossing into the substrate. ``A`` is film absorptance from
        the Poynting flux at the incident face. The three powers are checked
        for finiteness, bounds, and conservation ``R + T + A = 1`` within an
        absolute tolerance of :data:`ROUNDOFF_TOLERANCE` before tiny binary64
        excursions are clipped to ``[0, 1]``.

    Raises
    ------
    OpticalValidationError
        If an input is invalid, a real-index table is supplied, the layer
        container or entry shape is malformed, or the calculation reaches a
        nonfinite or unsupported numerical range.
    """
    wavelength = validate_positive(wavelength_nm, "wavelength_nm")
    n0 = validate_positive(n_incident, "n_incident")
    n_s = _validated_complex_index(n_substrate, "n_substrate")
    validated_layers = _validated_layers(layers)

    matrix = np.eye(2, dtype=np.complex128)

    for index, (n_j, d_j) in enumerate(validated_layers):
        phase = 2.0 * math.pi * n_j * d_j / wavelength
        if not _is_finite_complex(phase):
            raise OpticalValidationError(
                f"layers[{index}] produces a non-finite optical phase; "
                "the thickness and refractive-index combination is outside the "
                "supported numerical range."
            )
        try:
            cos_phase = cmath.cos(phase)
            sin_phase = cmath.sin(phase)
        except (OverflowError, ValueError) as exc:
            raise OpticalValidationError(
                f"layers[{index}] optical phase is outside the supported trigonometric range."
            ) from exc
        if not (_is_finite_complex(cos_phase) and _is_finite_complex(sin_phase)):
            raise OpticalValidationError(
                f"layers[{index}] produces non-finite trigonometric terms."
            )

        layer_matrix = np.array(
            [
                [cos_phase, -1j * (sin_phase / n_j)],
                [-1j * (n_j * sin_phase), cos_phase],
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
    substrate_real = n_s.real
    index_ratio = substrate_real / n0
    transmittance = index_ratio * (abs(t_amplitude) ** 2)
    incident_amplitude = denominator / (2.0 * n0)
    incident_power = n0 * (abs(incident_amplitude) ** 2)
    power_into_stack = (b_field * c_field.conjugate()).real
    if incident_power == 0.0 or not math.isfinite(incident_power):
        raise OpticalValidationError("Incident power is outside the supported numerical range.")
    absorptance = power_into_stack / incident_power - transmittance
    if not (
        math.isfinite(index_ratio)
        and math.isfinite(reflectance)
        and math.isfinite(transmittance)
        and math.isfinite(absorptance)
        and math.isfinite(power_into_stack)
    ):
        raise OpticalValidationError(
            "Reflected, transmitted, or absorbed power is outside the supported numerical range."
        )

    if (
        reflectance < -ROUNDOFF_TOLERANCE
        or reflectance > 1.0 + ROUNDOFF_TOLERANCE
        or transmittance < -ROUNDOFF_TOLERANCE
        or transmittance > 1.0 + ROUNDOFF_TOLERANCE
        or absorptance < -ROUNDOFF_TOLERANCE
        or absorptance > 1.0 + ROUNDOFF_TOLERANCE
    ):
        raise OpticalValidationError(
            "Reflected, transmitted, or absorbed power is outside the physical "
            f"[0, 1] bounds beyond the {ROUNDOFF_TOLERANCE:g} roundoff tolerance."
        )
    conservation_error = abs(reflectance + transmittance + absorptance - 1.0)
    if conservation_error > ROUNDOFF_TOLERANCE:
        raise OpticalValidationError(
            "The absorbing conservation check failed: R + T + A differs from 1 by "
            f"{conservation_error:.3g}, beyond the {ROUNDOFF_TOLERANCE:g} "
            "roundoff tolerance."
        )

    return (
        float(_clip_unit_interval(reflectance)),
        float(_clip_unit_interval(transmittance)),
        float(_clip_unit_interval(absorptance)),
    )
