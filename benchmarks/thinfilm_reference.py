"""Benchmark-only boundary-condition reference for propagating thin films.

This module is intentionally outside the shipped ``photon`` package and imports
no production solver code. It solves the tangential field boundary equations
directly with a complex linear system.

Unknowns are the reflected tangential electric amplitude ``r`` in the incident
medium, the transmitted tangential electric amplitude ``t`` in the substrate,
and one forward and one backward traveling tangential electric amplitude per
finite layer: ``2L + 2`` unknowns for ``L`` layers. The incident forward
amplitude is fixed to one and the substrate has no incoming wave.

For layer ``j`` the local coordinate runs from its front interface to its back
interface. With time dependence ``exp(-i*omega*t)``, forward and backward waves
use ``exp(+i*k_z*z)`` and ``exp(-i*k_z*z)`` where
``k_z = 2*pi*n_j*cos(theta_j)/wavelength``.  Tangential electric and magnetic
fields are matched at every interface using the real positive admittance
``Y = n*cos(theta)`` for s polarization and ``Y = n/cos(theta)`` for p
polarization. Power fractions are derived from the solved amplitudes with
``R = |r|^2`` and ``T = (Y_substrate/Y_incident) * |t|^2``; T is never computed
as one minus R and mismatches are never normalized away.
"""

from __future__ import annotations

import cmath
import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

NEAR_CRITICAL_LIMIT = 1.0e-12
MAX_LINEAR_RESIDUAL = 1.0e-12
MAX_CONDITION_NUMBER = 1.0e12


class ReferenceSolveError(RuntimeError):
    """The independent reference could not produce a trusted solution."""

    def __init__(
        self,
        message: str,
        *,
        linear_residual: float | None = None,
        condition_number: float | None = None,
    ) -> None:
        super().__init__(message)
        self.linear_residual = linear_residual
        self.condition_number = condition_number


@dataclass(frozen=True)
class ReferenceResult:
    """Power fractions and linear-system diagnostics for one reference solve."""

    reflectance: float
    transmittance: float
    linear_residual: float
    condition_number: float
    unknown_count: int

    @property
    def conservation_residual(self) -> float:
        return abs(self.reflectance + self.transmittance - 1.0)


def _positive(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ReferenceSolveError(f"{name} must be a positive real number.")
    number = float(value)
    if not math.isfinite(number) or number <= 0.0:
        raise ReferenceSolveError(f"{name} must be finite and positive.")
    return number


def _nonnegative(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ReferenceSolveError(f"{name} must be a non-negative real number.")
    number = float(value)
    if not math.isfinite(number) or number < 0.0:
        raise ReferenceSolveError(f"{name} must be finite and non-negative.")
    return number


def _propagation_cosine(q: float, n: float, label: str) -> float:
    ratio = q / n
    if ratio >= 1.0:
        raise ReferenceSolveError(f"{label} is not propagating at this angle.")
    c_squared = 1.0 - ratio * ratio
    if c_squared <= NEAR_CRITICAL_LIMIT:
        raise ReferenceSolveError(f"{label} is at or too near critical incidence.")
    cosine = math.sqrt(c_squared)
    if not math.isfinite(cosine) or cosine <= 0.0:
        raise ReferenceSolveError(f"{label} has an invalid propagation cosine.")
    return cosine


def _admittance(n: float, cosine: float, polarization: str) -> float:
    return n * cosine if polarization == "s" else n / cosine


def solve_reference(
    wavelength_nm: float,
    layers: Sequence[tuple[float, float]],
    *,
    angle_deg: float,
    polarization: str,
    n_incident: float = 1.0,
    n_substrate: float = 1.0,
) -> ReferenceResult:
    """Solve the boundary conditions directly with a complex linear system."""
    wavelength = _positive(wavelength_nm, "wavelength_nm")
    n0 = _positive(n_incident, "n_incident")
    n_s = _positive(n_substrate, "n_substrate")
    if not isinstance(angle_deg, (int, float)) or isinstance(angle_deg, bool):
        raise ReferenceSolveError("angle_deg must be a finite real angle.")
    angle = float(angle_deg)
    if not math.isfinite(angle) or angle < 0.0 or angle >= 90.0:
        raise ReferenceSolveError("angle_deg must be in [0, 90).")
    if polarization not in ("s", "p"):
        raise ReferenceSolveError("polarization must be exactly 's' or 'p'.")
    layer_values: list[tuple[float, float]] = []
    for index, pair in enumerate(layers):
        if len(pair) != 2:
            raise ReferenceSolveError(f"layers[{index}] must be (n, thickness_nm).")
        layer_values.append(
            (
                _positive(pair[0], f"layers[{index}][0]"),
                _nonnegative(pair[1], f"layers[{index}][1]"),
            )
        )

    q = n0 * math.sin(math.radians(angle))
    if not math.isfinite(q):
        raise ReferenceSolveError("The tangential wavevector is nonfinite.")
    c0 = _propagation_cosine(q, n0, "incident medium")
    c_s = _propagation_cosine(q, n_s, "substrate medium")
    y0 = _admittance(n0, c0, polarization)
    y_s = _admittance(n_s, c_s, polarization)

    layer_admittances: list[float] = []
    layer_phases: list[float] = []
    for index, (n_j, d_j) in enumerate(layer_values):
        c_j = _propagation_cosine(q, n_j, f"layers[{index}]")
        layer_admittances.append(_admittance(n_j, c_j, polarization))
        phase = 2.0 * math.pi * n_j * d_j * c_j / wavelength
        if not math.isfinite(phase):
            raise ReferenceSolveError(f"layers[{index}] produces a nonfinite phase.")
        layer_phases.append(phase)

    layer_count = len(layer_values)
    unknown_count = 2 * layer_count + 2
    matrix = np.zeros((unknown_count, unknown_count), dtype=np.complex128)
    rhs = np.zeros(unknown_count, dtype=np.complex128)

    if layer_count == 0:
        matrix[0, 0] = 1.0
        matrix[0, 1] = -1.0
        rhs[0] = -1.0
        matrix[1, 0] = -y0
        matrix[1, 1] = -y_s
        rhs[1] = -y0
    else:
        row = 0
        first_forward = 2
        first_backward = 3
        matrix[row, 0] = 1.0
        matrix[row, first_forward] = -1.0
        matrix[row, first_backward] = -1.0
        rhs[row] = -1.0
        row += 1
        matrix[row, 0] = -y0
        matrix[row, first_forward] = -layer_admittances[0]
        matrix[row, first_backward] = layer_admittances[0]
        rhs[row] = -y0
        row += 1

        for layer_index in range(layer_count - 1):
            left_forward = 2 + 2 * layer_index
            left_backward = left_forward + 1
            right_forward = left_forward + 2
            right_backward = left_forward + 3
            left_admittance = layer_admittances[layer_index]
            right_admittance = layer_admittances[layer_index + 1]
            forward_phase = cmath.exp(1j * layer_phases[layer_index])
            backward_phase = cmath.exp(-1j * layer_phases[layer_index])
            matrix[row, left_forward] = forward_phase
            matrix[row, left_backward] = backward_phase
            matrix[row, right_forward] = -1.0
            matrix[row, right_backward] = -1.0
            row += 1
            matrix[row, left_forward] = left_admittance * forward_phase
            matrix[row, left_backward] = -left_admittance * backward_phase
            matrix[row, right_forward] = -right_admittance
            matrix[row, right_backward] = right_admittance
            row += 1

        last_forward = 2 + 2 * (layer_count - 1)
        last_backward = last_forward + 1
        last_admittance = layer_admittances[-1]
        forward_phase = cmath.exp(1j * layer_phases[-1])
        backward_phase = cmath.exp(-1j * layer_phases[-1])
        matrix[row, last_forward] = forward_phase
        matrix[row, last_backward] = backward_phase
        matrix[row, 1] = -1.0
        row += 1
        matrix[row, last_forward] = last_admittance * forward_phase
        matrix[row, last_backward] = -last_admittance * backward_phase
        matrix[row, 1] = -y_s
        row += 1
        if row != unknown_count:
            raise ReferenceSolveError("The boundary system was assembled incorrectly.")

    if not bool(np.all(np.isfinite(matrix))) or not bool(np.all(np.isfinite(rhs))):
        raise ReferenceSolveError("The boundary system contains nonfinite values.")
    condition_number = float(np.linalg.cond(matrix))
    if not math.isfinite(condition_number) or condition_number > MAX_CONDITION_NUMBER:
        raise ReferenceSolveError(
            "The boundary system is ill-conditioned beyond the reference limit.",
            condition_number=condition_number,
        )
    try:
        solution = np.linalg.solve(matrix, rhs)
    except np.linalg.LinAlgError as exc:
        raise ReferenceSolveError(
            "The boundary system is singular or failed to solve.",
            condition_number=condition_number,
        ) from exc
    if not bool(np.all(np.isfinite(solution))):
        raise ReferenceSolveError(
            "The boundary-system solution contains nonfinite values.",
            condition_number=condition_number,
        )
    residual = float(np.max(np.abs(matrix @ solution - rhs)))
    if not math.isfinite(residual) or residual > MAX_LINEAR_RESIDUAL:
        raise ReferenceSolveError(
            "The boundary-system residual exceeds the reference limit.",
            linear_residual=residual,
            condition_number=condition_number,
        )

    reflected = complex(solution[0])
    transmitted = complex(solution[1])
    reflectance = abs(reflected) ** 2
    transmittance = (y_s / y0) * (abs(transmitted) ** 2)
    if not (
        math.isfinite(reflectance)
        and math.isfinite(transmittance)
        and reflectance >= 0.0
        and transmittance >= 0.0
    ):
        raise ReferenceSolveError(
            "The reference power fractions are nonfinite or negative.",
            linear_residual=residual,
            condition_number=condition_number,
        )
    return ReferenceResult(
        reflectance=float(reflectance),
        transmittance=float(transmittance),
        linear_residual=residual,
        condition_number=condition_number,
        unknown_count=unknown_count,
    )
