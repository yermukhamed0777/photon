"""Synthetic angular reflectance and transmittance comparison.

The example compares a bare air/glass interface with one fixed quarter-wave
coating at 550 nm for s and p polarization. Inputs are synthetic illustrative
values. The model is propagating, lossless, nonmagnetic, real-index optics only;
it has no absorption, evanescent-wave, total-internal-reflection, Jones/Mueller,
or device-validation claim.

Run:
    python examples/angular_reflectance.py

The example prints a table and writes no file.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from photon.optics import thinfilm_oblique

N_AIR = 1.0
N_GLASS = 1.5
DESIGN_WAVELENGTH_NM = 550.0
N_FILM = math.sqrt(N_GLASS)
QUARTER_WAVE_THICKNESS_NM = DESIGN_WAVELENGTH_NM / (4.0 * N_FILM)
BARE_BREWSTER_ANGLE_DEG = math.degrees(math.atan(N_GLASS / N_AIR))
ANGLES_DEG = (0.0, 30.0, 45.0, BARE_BREWSTER_ANGLE_DEG, 60.0)
BARE_CASE = "Bare interface"
COATED_CASE = "Quarter-wave coating"
CASES = (
    (BARE_CASE, []),
    (COATED_CASE, [(N_FILM, QUARTER_WAVE_THICKNESS_NM)]),
)


@dataclass(frozen=True)
class AngularRow:
    """One displayed angle, case, and polarization result."""

    angle_deg: float
    incidence: str
    case: str
    polarization: str
    reflectance: float
    transmittance: float


def _incidence_label(angle_deg: float) -> str:
    if angle_deg == 0.0:
        return "normal"
    if abs(angle_deg - BARE_BREWSTER_ANGLE_DEG) < 1e-12:
        return "Brewster"
    return "oblique"


def calculate_rows() -> list[AngularRow]:
    """Return synthetic bare/coated s/p power fractions for all angles."""
    rows: list[AngularRow] = []
    for angle_deg in ANGLES_DEG:
        for case, layers in CASES:
            for polarization in ("s", "p"):
                reflectance, transmittance = thinfilm_oblique(
                    DESIGN_WAVELENGTH_NM,
                    layers,
                    angle_deg=angle_deg,
                    polarization=polarization,
                    n_incident=N_AIR,
                    n_substrate=N_GLASS,
                )
                rows.append(
                    AngularRow(
                        angle_deg=angle_deg,
                        incidence=_incidence_label(angle_deg),
                        case=case,
                        polarization=polarization,
                        reflectance=reflectance,
                        transmittance=transmittance,
                    )
                )
    return rows


def _print_table(rows: list[AngularRow]) -> None:
    print("Synthetic angular reflectance demonstration (lossless, propagating)")
    print(
        f"Air n={N_AIR:g}, glass n={N_GLASS:g}, fixed film n={N_FILM:.6f}, "
        f"thickness={QUARTER_WAVE_THICKNESS_NM:.6f} nm at "
        f"{DESIGN_WAVELENGTH_NM:g} nm"
    )
    print(f"Bare-interface Brewster angle: {BARE_BREWSTER_ANGLE_DEG:.9f} degrees")
    print("Synthetic inputs; not measured data.")
    print()
    print(f"{'Angle (deg)':>11} {'Incidence':<10} {'Case':<22} {'Pol':>3} {'R':>12} {'T':>12}")
    for row in rows:
        print(
            f"{row.angle_deg:>11.2f} {row.incidence:<10} {row.case:<22} "
            f"{row.polarization:>3} {row.reflectance:>12.6g} "
            f"{row.transmittance:>12.6g}"
        )


def _brewster_difference(rows: list[AngularRow]) -> tuple[AngularRow, AngularRow]:
    bare_p = next(
        row
        for row in rows
        if row.case == BARE_CASE and row.polarization == "p" and row.incidence == "Brewster"
    )
    coated_p = next(
        row
        for row in rows
        if row.case == COATED_CASE and row.polarization == "p" and row.incidence == "Brewster"
    )
    return bare_p, coated_p


def main() -> int:
    """Print the synthetic angular comparison; no file is written."""
    rows = calculate_rows()
    _print_table(rows)
    bare_p, coated_p = _brewster_difference(rows)
    print()
    print(
        f"At the bare-interface Brewster angle "
        f"({BARE_BREWSTER_ANGLE_DEG:.9f} degrees), p polarization:"
    )
    print(f"  bare p R = {bare_p.reflectance:.12g}")
    print(f"  coated p R = {coated_p.reflectance:.12g}")
    print(f"  coated - bare p R = {coated_p.reflectance - bare_p.reflectance:.12g}")
    print()
    print(
        "Domain: propagating lossless real-index layers only; no absorption, "
        "evanescent/TIR, Jones/Mueller, or scalar-stack integration."
    )
    print("No file was written.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
