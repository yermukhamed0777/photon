"""Anti-reflection demonstration for a narrow thin-film model.

The demo evaluates the same physical quarter-wave film at several wavelengths.
It is a normal-incidence, lossless, real-index teaching example; it is not a
broadband anti-reflection design and not an experimental validation.

Usage:
    python examples/anti_reflection.py
    python examples/anti_reflection.py --output new_results.csv

The default run prints a table and writes no file. ``--output`` explicitly
requests CSV output and refuses to overwrite an existing path.
"""

from __future__ import annotations

import argparse
import csv
import math
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from photon.optics import thinfilm_interference

N_AIR = 1.0
N_GLASS = 1.5
DESIGN_WAVELENGTH_NM = 550.0
N_FILM = math.sqrt(N_GLASS)
QUARTER_WAVE_THICKNESS_NM = DESIGN_WAVELENGTH_NM / (4.0 * N_FILM)
SAMPLE_WAVELENGTHS_NM = (450.0, 500.0, 550.0, 600.0, 650.0)
CSV_HEADER = ("Description", "Wavelength (nm)", "R", "T")


@dataclass(frozen=True)
class DemoRow:
    """One computed row for console and CSV output."""

    description: str
    wavelength_nm: float
    reflectance: float
    transmittance: float


def calculate_rows(
    wavelengths_nm: Sequence[float] = SAMPLE_WAVELENGTHS_NM,
) -> list[DemoRow]:
    """Evaluate bare and fixed-thickness coated cases at each wavelength."""
    rows: list[DemoRow] = []
    for wavelength in wavelengths_nm:
        r_bare, t_bare = thinfilm_interference(
            wavelength,
            [],
            n_incident=N_AIR,
            n_substrate=N_GLASS,
        )
        r_coated, t_coated = thinfilm_interference(
            wavelength,
            [(N_FILM, QUARTER_WAVE_THICKNESS_NM)],
            n_incident=N_AIR,
            n_substrate=N_GLASS,
        )
        rows.append(DemoRow("Bare interface", wavelength, r_bare, t_bare))
        rows.append(
            DemoRow(
                "Quarter-wave AR coating",
                wavelength,
                r_coated,
                t_coated,
            )
        )
    return rows


def write_csv(rows: Sequence[DemoRow], path: Path) -> None:
    """Write rows to a new CSV file and refuse to overwrite an existing path."""
    with path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(CSV_HEADER)
        for row in rows:
            writer.writerow(
                (
                    row.description,
                    row.wavelength_nm,
                    row.reflectance,
                    row.transmittance,
                )
            )


def _print_table(rows: Sequence[DemoRow]) -> None:
    print("Thin-film anti-reflection demonstration (normal incidence, lossless)")
    print(
        f"Air n={N_AIR:g}, glass n={N_GLASS:g}, film n={N_FILM:.6f} at fixed "
        f"thickness {QUARTER_WAVE_THICKNESS_NM:.6f} nm"
    )
    print(
        f"The thickness is a quarter-wave design at "
        f"{DESIGN_WAVELENGTH_NM:g} nm and is not changed between wavelengths."
    )
    print()
    print(f"{'Description':<26} {'Wavelength (nm)':>16} {'R':>12} {'T':>12}")
    for row in rows:
        print(
            f"{row.description:<26} {row.wavelength_nm:>16.1f} "
            f"{row.reflectance:>12.6g} {row.transmittance:>12.6g}"
        )


def main(argv: Sequence[str] | None = None) -> int:
    """Run the demo; optionally write CSV to a new explicit output path."""
    parser = argparse.ArgumentParser(
        description=(
            "Demonstrate bare and quarter-wave-coated transmission at several "
            "wavelengths using one fixed film thickness."
        )
    )
    parser.add_argument(
        "--output",
        type=Path,
        metavar="PATH",
        help=(
            "write CSV to this new path; existing paths are refused. "
            "The default run writes no file."
        ),
    )
    args = parser.parse_args(argv)

    rows = calculate_rows()
    _print_table(rows)
    print()
    print(
        "The quarter-wave coating minimizes reflection near 550 nm for this "
        "ideal stack; reflectance rises away from the design point."
    )
    print(
        "This is not a broadband anti-reflection design, an oblique-incidence "
        "or absorbing model, or experimental validation."
    )

    if args.output is not None:
        try:
            write_csv(rows, args.output)
        except FileExistsError:
            print(
                f"error: refusing to overwrite existing file: {args.output}",
                file=sys.stderr,
            )
            return 1
        except OSError as exc:
            print(
                f"error: could not write CSV to {args.output}: {exc}",
                file=sys.stderr,
            )
            return 1
        print(f"\nCSV written to {args.output}")
    else:
        print("\nNo file was written. Use --output PATH to request CSV output.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
