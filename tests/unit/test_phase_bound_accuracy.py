"""Pin the ADR 0019 boundary-accuracy statement with an exact-phase oracle.

The oracle uses only the standard library: 70-digit Decimal arithmetic, a
100-digit pi literal, and Taylor series after range reduction. It is a test
fixture, not a runtime dependency.
"""

from __future__ import annotations

import math
from decimal import Decimal, localcontext

import pytest

from photon.optics import thinfilm_interference
from photon.optics.thinfilm import MAX_OPTICAL_PHASE_RAD, ROUNDOFF_TOLERANCE

WAVELENGTH_NM = 550.0
_PI = Decimal(
    "3.1415926535897932384626433832795028841971693993751058209749445923078164062862089986280348253421170679"
)
_TWO_PI = 2 * _PI
_EPS = Decimal("1e-65")


def _sin(x: Decimal) -> Decimal:
    x = x % _TWO_PI
    if x > _PI:
        x -= _TWO_PI
    term = x
    total = x
    x2 = x * x
    n = 1
    while True:
        term = -term * x2 / ((2 * n) * (2 * n + 1))
        if abs(term) < _EPS:
            return total
        total += term
        n += 1


def _cos(x: Decimal) -> Decimal:
    x = x % _TWO_PI
    if x > _PI:
        x -= _TWO_PI
    term = Decimal(1)
    total = Decimal(1)
    x2 = x * x
    n = 1
    while True:
        term = -term * x2 / ((2 * n - 1) * (2 * n))
        if abs(term) < _EPS:
            return total
        total += term
        n += 1


def _reflectance_oracle(phase: Decimal, n: float, n0: float, ns: float) -> Decimal:
    """Exact single-layer reflectance for an exact phase in radians."""
    with localcontext() as ctx:
        ctx.prec = 70
        c = _cos(phase)
        s = _sin(phase)
        n_d, n0_d, ns_d = Decimal(n), Decimal(n0), Decimal(ns)
        b = (c, ns_d * s / n_d)
        c_field = (ns_d * c, n_d * s)
        num = (n0_d * b[0] - c_field[0], n0_d * b[1] - c_field[1])
        den = (n0_d * b[0] + c_field[0], n0_d * b[1] + c_field[1])
        denominator = den[0] * den[0] + den[1] * den[1]
        r_re = (num[0] * den[0] + num[1] * den[1]) / denominator
        r_im = (num[1] * den[0] - num[0] * den[1]) / denominator
        return r_re * r_re + r_im * r_im


def _exact_phase(n: float, d: float) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = 70
        return _TWO_PI * Decimal(n) * Decimal(d) / Decimal(WAVELENGTH_NM)


def _binary_phase(n: float, d: float) -> float:
    # Identical operation order to photon.optics.thinfilm.
    return 2.0 * math.pi * n * d / WAVELENGTH_NM


def _thickness_for_phase(phase: Decimal, n: float) -> float:
    with localcontext() as ctx:
        ctx.prec = 70
        return float(phase * Decimal(WAVELENGTH_NM) / (_TWO_PI * Decimal(n)))


def _stored_trig_errors(phase: float) -> tuple[Decimal, Decimal]:
    """Absolute sin/cos errors of libm at an exactly represented float phase."""
    with localcontext() as ctx:
        ctx.prec = 70
        sin_error = abs(Decimal.from_float(math.sin(phase)) - _sin(Decimal.from_float(phase)))
        cos_error = abs(Decimal.from_float(math.cos(phase)) - _cos(Decimal.from_float(phase)))
        return sin_error, cos_error


@pytest.mark.parametrize(
    ("n_film", "n_incident", "n_substrate", "envelope"),
    [
        (1.5, 1.0, 1.0, Decimal("4e-7")),
        (3.5, 1.0, 1.0, Decimal("2e-6")),
    ],
)
@pytest.mark.parametrize("fraction", ("1", "0.99"))
def test_boundary_reflectance_matches_oracle_within_documented_envelope(
    n_film: float,
    n_incident: float,
    n_substrate: float,
    envelope: Decimal,
    fraction: str,
) -> None:
    bound = Decimal(MAX_OPTICAL_PHASE_RAD)
    target = bound * Decimal(fraction)
    # Sample one 2*pi interval strictly inside the accepted domain.
    for index in range(16):
        phase = target - Decimal("1e-3") - _TWO_PI * Decimal(index) / 16
        thickness = _thickness_for_phase(phase, n_film)
        reflectance, transmittance = thinfilm_interference(
            WAVELENGTH_NM,
            [(n_film, thickness)],
            n_incident=n_incident,
            n_substrate=n_substrate,
        )
        phase_star = _exact_phase(n_film, thickness)
        phase_bin = _binary_phase(n_film, thickness)
        assert abs(phase_bin) <= MAX_OPTICAL_PHASE_RAD
        oracle = _reflectance_oracle(phase_star, n_film, n_incident, n_substrate)
        deviation = abs(Decimal.from_float(reflectance) - oracle)
        assert deviation <= envelope, (
            f"n={n_film} fraction={fraction} phase={float(phase_star):.6f}: "
            f"|R - R_oracle|={float(deviation):.3e} exceeds {float(envelope):.3e}"
        )
        sin_error, cos_error = _stored_trig_errors(phase_bin)
        assert sin_error <= Decimal.from_float(math.ulp(math.sin(phase_bin)))
        assert cos_error <= Decimal.from_float(math.ulp(math.cos(phase_bin)))
        assert abs(reflectance + transmittance - 1.0) <= ROUNDOFF_TOLERANCE


def test_lossless_conservation_does_not_detect_phase_formation_error() -> None:
    # Near the bound on a high-contrast stack, the stored phase is ~1.6e-6 rad
    # from the exact phase and reflectance differs from the oracle by ~1.6e-6,
    # while conservation still passes at 1e-9.
    n_film = 3.5
    thickness = 214834800863.1309
    reflectance, transmittance = thinfilm_interference(
        WAVELENGTH_NM,
        [(n_film, thickness)],
        n_incident=1.0,
        n_substrate=1.0,
    )
    oracle = _reflectance_oracle(_exact_phase(n_film, thickness), n_film, 1.0, 1.0)
    assert abs(reflectance + transmittance - 1.0) <= ROUNDOFF_TOLERANCE
    deviation = abs(Decimal.from_float(reflectance) - oracle)
    assert deviation > Decimal("1e-9")
    assert deviation <= Decimal("2e-6")


def test_phase_formation_is_the_dominant_error_at_the_bound() -> None:
    n_film = 3.5
    thickness = 214834800863.1309
    phase_star = _exact_phase(n_film, thickness)
    phase_bin = _binary_phase(n_film, thickness)
    phase_error = abs(Decimal.from_float(phase_bin) - phase_star)
    assert phase_error > Decimal("1e-7")
    # Exact trigonometry at the stored phase reproduces almost all of the
    # oracle deviation; libm itself is accurate to well under one ulp.
    stored_exact = _reflectance_oracle(Decimal.from_float(phase_bin), n_film, 1.0, 1.0)
    phase_formation = abs(stored_exact - _reflectance_oracle(phase_star, n_film, 1.0, 1.0))
    assert phase_formation > Decimal("1e-7")
    sin_error: Decimal
    with localcontext() as ctx:
        ctx.prec = 70
        sin_error = abs(
            Decimal.from_float(math.sin(phase_bin)) - _sin(Decimal.from_float(phase_bin))
        )
    assert sin_error <= Decimal.from_float(math.ulp(math.sin(phase_bin)))
