"""Synthetic wavelength-dependent index table versus constant-index sweep.

The example compares one 100 nm film between air (n=1.0) and glass (n=1.5)
using a local synthetic piecewise-linear index table and a fixed n=1.46. It is
not measured or published material data. The model is lossless, nonmagnetic,
real-index, propagating s/p thin-film optics with no absorption claim.

Run:
    python examples/index_table_sweep.py

The example prints 20 paired rows and writes no file.
"""

from __future__ import annotations

from dataclasses import dataclass

from photon import Provenance, RefractiveIndexTable, ValueBasis
from photon.optics import sweep_indexed_thinfilm, sweep_thinfilm

SYNTHETIC_TABLE_WAVELENGTHS_NM = (450.0, 550.0, 650.0)
SYNTHETIC_TABLE_INDICES = (1.50, 1.46, 1.44)
SWEEP_WAVELENGTHS_NM = (450.0, 500.0, 550.0, 600.0, 650.0)
SWEEP_ANGLES_DEG = (0.0, 45.0)
N_INCIDENT = 1.0
N_SUBSTRATE = 1.5
FILM_THICKNESS_NM = 100.0
CONSTANT_FILM_INDEX = 1.46
SYNTHETIC_PROVENANCE = Provenance(
    basis=ValueBasis.SYNTHETIC,
    source_ids=("synthetic:index-table-sweep-example",),
    conditions={
        "definition": (
            "locally defined linear index table for this synthetic example; not measured data"
        )
    },
    notes="Synthetic simulation input; not a published material reference.",
)
SYNTHETIC_TABLE = RefractiveIndexTable(
    SYNTHETIC_TABLE_WAVELENGTHS_NM,
    SYNTHETIC_TABLE_INDICES,
    SYNTHETIC_PROVENANCE,
)


@dataclass(frozen=True)
class ComparisonRow:
    """One paired table/constant reflectance comparison."""

    wavelength_nm: float
    angle_deg: float
    polarization: str
    table_reflectance: float
    constant_reflectance: float
    delta_reflectance: float


def calculate_rows() -> list[ComparisonRow]:
    """Return 20 synthetic table-versus-constant reflectance pairs."""
    tabulated = sweep_indexed_thinfilm(
        SWEEP_WAVELENGTHS_NM,
        SWEEP_ANGLES_DEG,
        [(SYNTHETIC_TABLE, FILM_THICKNESS_NM)],
        polarization="both",
        n_incident=N_INCIDENT,
        n_substrate=N_SUBSTRATE,
    )
    constant = sweep_thinfilm(
        SWEEP_WAVELENGTHS_NM,
        SWEEP_ANGLES_DEG,
        [(CONSTANT_FILM_INDEX, FILM_THICKNESS_NM)],
        polarization="both",
        n_incident=N_INCIDENT,
        n_substrate=N_SUBSTRATE,
    )
    rows: list[ComparisonRow] = []
    for table_row, constant_row in zip(tabulated.rows, constant.rows, strict=True):
        if (
            table_row.wavelength_nm,
            table_row.angle_deg,
            table_row.polarization,
        ) != (
            constant_row.wavelength_nm,
            constant_row.angle_deg,
            constant_row.polarization,
        ):
            raise RuntimeError("Table and constant sweep row order diverged.")
        rows.append(
            ComparisonRow(
                wavelength_nm=table_row.wavelength_nm,
                angle_deg=table_row.angle_deg,
                polarization=table_row.polarization,
                table_reflectance=table_row.reflectance,
                constant_reflectance=constant_row.reflectance,
                delta_reflectance=(table_row.reflectance - constant_row.reflectance),
            )
        )
    return rows


def _print_table(rows: list[ComparisonRow]) -> None:
    print("Synthetic index-table sweep (lossless propagating s/p simulation)")
    print("Synthetic inputs; not measured data or a published material reference.")
    print(
        "Table samples: wavelengths "
        f"{list(SYNTHETIC_TABLE_WAVELENGTHS_NM)} nm, "
        f"indices {list(SYNTHETIC_TABLE_INDICES)}"
    )
    print(
        f"One {FILM_THICKNESS_NM:g} nm film; incident n={N_INCIDENT:g}, "
        f"substrate n={N_SUBSTRATE:g}, constant n={CONSTANT_FILM_INDEX:g}"
    )
    print("Synthetic provenance: " + ", ".join(SYNTHETIC_PROVENANCE.source_ids))
    print()
    print(
        f"{'Wavelength (nm)':>15} {'Angle (deg)':>11} {'Pol':>3} "
        f"{'R (table)':>14} {'R (constant)':>14} {'delta R':>14}"
    )
    for row in rows:
        print(
            f"{row.wavelength_nm:>15.1f} {row.angle_deg:>11.1f} "
            f"{row.polarization:>3} {row.table_reflectance:>14.9g} "
            f"{row.constant_reflectance:>14.9g} "
            f"{row.delta_reflectance:>14.9g}"
        )


def main() -> int:
    """Print the synthetic comparison; no file is written."""
    rows = calculate_rows()
    at_550 = [row for row in rows if row.wavelength_nm == 550.0]
    off_center = [row for row in rows if row.wavelength_nm != 550.0]
    max_550 = max(abs(row.delta_reflectance) for row in at_550)
    max_off_center = max(abs(row.delta_reflectance) for row in off_center)
    if len(rows) != 20:
        raise RuntimeError(f"Expected 20 paired rows; got {len(rows)}.")
    if len(at_550) != 4:
        raise RuntimeError(f"Expected four 550 nm rows; got {len(at_550)}.")
    if max_550 > 1e-12:
        raise RuntimeError("550 nm table/constant differences exceed 1e-12.")
    if max_off_center <= 1e-6:
        raise RuntimeError("No off-center difference exceeds 1e-6.")

    _print_table(rows)
    print()
    print(f"Rows: {len(rows)} (four at 550 nm)")
    print(f"550 nm max |delta R| = {max_550:.3g} (limit 1e-12)")
    print(f"Off-center max |delta R| = {max_off_center:.6g} (exceeds 1e-6)")
    print(
        "Domain: lossless, nonmagnetic, real-index, propagating-wave simulation; "
        "real n does not model absorption; no photometric or electrical claim."
    )
    print("No file was written.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
