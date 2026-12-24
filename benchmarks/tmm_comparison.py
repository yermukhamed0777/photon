"""Repository-only numerical comparison of Photon against the ``tmm`` package.

This module is outside the shipped ``photon`` package. It is used by the
optional ``[benchmark]`` extra and by tests that skip when ``tmm`` is absent.
It does not change production solvers, add a CLI command, or claim experimental
validation.

Run from the repository root after installing the extra:

    python -m benchmarks.tmm_comparison

``tmm`` angles are radians. Photon angles are degrees from the surface normal.
Both libraries use the same length unit for wavelength and thickness here
(nanometres). Power fractions ``R`` and ``T`` are compared independently with
an absolute tolerance; ``T`` is never reconstructed as ``1 - R``.
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import math
import platform
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from photon import __version__ as PHOTON_VERSION
from photon.optics import sweep_thinfilm, thinfilm_interference, thinfilm_oblique

ABS_TOLERANCE = 1.0e-12
N_INCIDENT = 1.0
N_SUBSTRATE = 1.5
DESIGN_WAVELENGTH_NM = 550.0
N_QUARTER_WAVE = math.sqrt(N_SUBSTRATE)
QUARTER_WAVE_THICKNESS_NM = DESIGN_WAVELENGTH_NM / (4.0 * N_QUARTER_WAVE)
LAYER_A = (1.33, 70.0)
LAYER_B = (1.80, 110.0)
AB_LAYERS = (LAYER_A, LAYER_B)
QUARTER_WAVE_COATING = ((N_QUARTER_WAVE, QUARTER_WAVE_THICKNESS_NM),)
QUARTER_WAVE_STACK_THICKNESS_B_NM = DESIGN_WAVELENGTH_NM / (4.0 * LAYER_B[0])
QUARTER_WAVE_STACK_THICKNESS_A_NM = DESIGN_WAVELENGTH_NM / (4.0 * LAYER_A[0])
QUARTER_WAVE_STACK = (
    (LAYER_B[0], QUARTER_WAVE_STACK_THICKNESS_B_NM),
    (LAYER_A[0], QUARTER_WAVE_STACK_THICKNESS_A_NM),
    (LAYER_B[0], QUARTER_WAVE_STACK_THICKNESS_B_NM),
    (LAYER_A[0], QUARTER_WAVE_STACK_THICKNESS_A_NM),
)
NORMAL_WAVELENGTHS_NM = (450.0, 500.0, 550.0, 600.0, 650.0)
OBLIQUE_ANGLES_DEG = (0.0, 30.0, 45.0, 60.0)
POLARIZATIONS = ("s", "p")
BREWSTER_ANGLE_DEG = math.degrees(math.atan(N_SUBSTRATE / N_INCIDENT))
SWEEP_WAVELENGTHS_NM = (450.0, 550.0, 650.0)
SWEEP_ANGLES_DEG = (0.0, 45.0, 60.0)
ZERO_THICKNESS_LAYERS = ((1.46, 0.0),)

TmmSolver = Callable[
    [str, float, float, Sequence[tuple[float, float]], float, float],
    tuple[float, float],
]


class TmmUnavailableError(RuntimeError):
    """Raised when the optional ``tmm`` extra is not installed."""


@dataclass(frozen=True)
class ComparisonCase:
    """One fixed Photon-versus-``tmm`` power comparison."""

    case_id: str
    family: str
    solver: str
    wavelength_nm: float
    layers: tuple[tuple[float, float], ...]
    angle_deg: float
    polarization: str
    n_incident: float = N_INCIDENT
    n_substrate: float = N_SUBSTRATE


def tmm_available() -> bool:
    """Return whether the optional ``tmm`` package can be imported."""
    return importlib.util.find_spec("tmm") is not None


def _case_id(
    family: str,
    solver: str,
    stack_name: str,
    wavelength_nm: float,
    angle_deg: float,
    polarization: str,
) -> str:
    return f"{family}:{solver}:{stack_name}:{wavelength_nm:g}:{angle_deg:g}:{polarization}"


def comparison_cases() -> tuple[ComparisonCase, ...]:
    """Return the fixed lossless real-index case matrix."""
    cases: list[ComparisonCase] = []

    normal_stacks: tuple[tuple[str, tuple[tuple[float, float], ...]], ...] = (
        ("bare", ()),
        ("zero-thickness", ZERO_THICKNESS_LAYERS),
        ("quarter-wave-coating", QUARTER_WAVE_COATING),
        ("ab-two-layer", AB_LAYERS),
        ("quarter-wave-stack", QUARTER_WAVE_STACK),
    )
    for stack_name, layers in normal_stacks:
        if stack_name == "quarter-wave-coating":
            wavelengths = NORMAL_WAVELENGTHS_NM
        else:
            wavelengths = (DESIGN_WAVELENGTH_NM,)
        for wavelength in wavelengths:
            cases.append(
                ComparisonCase(
                    case_id=_case_id(
                        "normal",
                        "thinfilm_interference",
                        stack_name,
                        wavelength,
                        0.0,
                        "unpolarized-normal",
                    ),
                    family="normal",
                    solver="thinfilm_interference",
                    wavelength_nm=wavelength,
                    layers=layers,
                    angle_deg=0.0,
                    polarization="unpolarized-normal",
                )
            )

    oblique_stacks: tuple[tuple[str, tuple[tuple[float, float], ...]], ...] = (
        ("bare", ()),
        ("quarter-wave-coating", QUARTER_WAVE_COATING),
        ("ab-two-layer", AB_LAYERS),
        ("quarter-wave-stack", QUARTER_WAVE_STACK),
    )
    for stack_name, layers in oblique_stacks:
        for angle in OBLIQUE_ANGLES_DEG:
            for polarization in POLARIZATIONS:
                cases.append(
                    ComparisonCase(
                        case_id=_case_id(
                            "oblique",
                            "thinfilm_oblique",
                            stack_name,
                            DESIGN_WAVELENGTH_NM,
                            angle,
                            polarization,
                        ),
                        family="oblique",
                        solver="thinfilm_oblique",
                        wavelength_nm=DESIGN_WAVELENGTH_NM,
                        layers=layers,
                        angle_deg=angle,
                        polarization=polarization,
                    )
                )

    cases.append(
        ComparisonCase(
            case_id=_case_id(
                "oblique",
                "thinfilm_oblique",
                "bare-brewster",
                DESIGN_WAVELENGTH_NM,
                BREWSTER_ANGLE_DEG,
                "p",
            ),
            family="oblique",
            solver="thinfilm_oblique",
            wavelength_nm=DESIGN_WAVELENGTH_NM,
            layers=(),
            angle_deg=BREWSTER_ANGLE_DEG,
            polarization="p",
        )
    )
    return tuple(cases)


def photon_power(case: ComparisonCase) -> tuple[float, float]:
    """Evaluate one case with the matching Photon production solver."""
    if case.solver == "thinfilm_interference":
        return thinfilm_interference(
            case.wavelength_nm,
            case.layers,
            n_incident=case.n_incident,
            n_substrate=case.n_substrate,
        )
    if case.solver == "thinfilm_oblique":
        return thinfilm_oblique(
            case.wavelength_nm,
            case.layers,
            angle_deg=case.angle_deg,
            polarization=case.polarization,
            n_incident=case.n_incident,
            n_substrate=case.n_substrate,
        )
    raise ValueError(f"Unsupported Photon solver {case.solver!r}.")


def tmm_power(
    polarization: str,
    n_incident: float,
    n_substrate: float,
    layers: Sequence[tuple[float, float]],
    angle_deg: float,
    wavelength_nm: float,
) -> tuple[float, float]:
    """Return ``tmm.coh_tmm`` power fractions for one real-index case."""
    try:
        from tmm import coh_tmm
    except ImportError as exc:
        raise TmmUnavailableError(
            "The optional tmm extra is not installed. Install with photon[benchmark]."
        ) from exc

    n_list = [n_incident, *[index for index, _thickness in layers], n_substrate]
    d_list = [math.inf, *[thickness for _index, thickness in layers], math.inf]
    data = coh_tmm(polarization, n_list, d_list, math.radians(angle_deg), wavelength_nm)
    return float(data["R"]), float(data["T"])


def _tmm_polarization(case: ComparisonCase) -> str:
    # tmm requires 's' or 'p'. At normal incidence the lossless real-index
    # powers are independent of that choice; 's' is the conventional pick.
    if case.polarization == "unpolarized-normal":
        return "s"
    return case.polarization


def _finite_power(value: float, label: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{label} is nonfinite.")
    return number


def _compare_powers(
    photon_r: float,
    photon_t: float,
    tmm_r: float,
    tmm_t: float,
) -> tuple[float, float, list[str]]:
    reflectance_difference = abs(photon_r - tmm_r)
    transmittance_difference = abs(photon_t - tmm_t)
    reasons: list[str] = []
    if reflectance_difference > ABS_TOLERANCE:
        reasons.append("reflectance difference exceeds tolerance")
    if transmittance_difference > ABS_TOLERANCE:
        reasons.append("transmittance difference exceeds tolerance")
    return reflectance_difference, transmittance_difference, reasons


def _update_maximum(
    current: dict[str, Any],
    difference: float,
    case_id: str,
) -> None:
    if difference >= float(current["max_abs"]):
        current["max_abs"] = difference
        current["case_id"] = case_id


def run_sweep_comparison(
    tmm_solver: TmmSolver | None = None,
) -> dict[str, Any]:
    """Compare the existing 18-row ``sweep_thinfilm`` acceptance case."""
    solver = tmm_power if tmm_solver is None else tmm_solver
    result = sweep_thinfilm(
        SWEEP_WAVELENGTHS_NM,
        SWEEP_ANGLES_DEG,
        AB_LAYERS,
        polarization="both",
        n_incident=N_INCIDENT,
        n_substrate=N_SUBSTRATE,
    )
    rows: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    max_r = {"max_abs": 0.0, "case_id": None}
    max_t = {"max_abs": 0.0, "case_id": None}

    for index, row in enumerate(result.rows, start=1):
        case_id = (
            f"sweep:sweep_thinfilm:ab-two-layer:{row.wavelength_nm:g}:"
            f"{row.angle_deg:g}:{row.polarization}"
        )
        photon_r = _finite_power(row.reflectance, f"{case_id} Photon R")
        photon_t = _finite_power(row.transmittance, f"{case_id} Photon T")
        tmm_r, tmm_t = solver(
            row.polarization,
            N_INCIDENT,
            N_SUBSTRATE,
            AB_LAYERS,
            row.angle_deg,
            row.wavelength_nm,
        )
        tmm_r = _finite_power(tmm_r, f"{case_id} tmm R")
        tmm_t = _finite_power(tmm_t, f"{case_id} tmm T")
        d_r, d_t, reasons = _compare_powers(photon_r, photon_t, tmm_r, tmm_t)
        _update_maximum(max_r, d_r, case_id)
        _update_maximum(max_t, d_t, case_id)
        entry = {
            "case_id": case_id,
            "row": index,
            "wavelength_nm": row.wavelength_nm,
            "angle_deg": row.angle_deg,
            "polarization": row.polarization,
            "photon_reflectance": photon_r,
            "photon_transmittance": photon_t,
            "tmm_reflectance": tmm_r,
            "tmm_transmittance": tmm_t,
            "reflectance_abs_difference": d_r,
            "transmittance_abs_difference": d_t,
        }
        if reasons:
            entry["reasons"] = reasons
            failures.append(entry)
        rows.append(entry)

    return {
        "family": "sweep",
        "solver": "sweep_thinfilm",
        "wavelength_nm": list(SWEEP_WAVELENGTHS_NM),
        "angle_deg": list(SWEEP_ANGLES_DEG),
        "polarization": "both",
        "layers": [{"n": n, "thickness_nm": d} for n, d in AB_LAYERS],
        "n_incident": N_INCIDENT,
        "n_substrate": N_SUBSTRATE,
        "row_count": result.row_count,
        "attempted": len(rows),
        "failed": len(failures),
        "completed": len(rows) - len(failures),
        "failures": failures,
        "maximum_differences": {"reflectance": max_r, "transmittance": max_t},
        "rows": rows,
    }


def run_comparison(tmm_solver: TmmSolver | None = None) -> dict[str, Any]:
    """Run the fixed Photon-versus-``tmm`` numerical cross-check."""
    if tmm_solver is None and not tmm_available():
        raise TmmUnavailableError(
            "The optional tmm extra is not installed. Install with photon[benchmark]."
        )
    solver = tmm_power if tmm_solver is None else tmm_solver
    cases = comparison_cases()
    records: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    max_r = {"max_abs": 0.0, "case_id": None}
    max_t = {"max_abs": 0.0, "case_id": None}
    families = {"normal": 0, "oblique": 0}

    for case in cases:
        families[case.family] = families.get(case.family, 0) + 1
        photon_r, photon_t = photon_power(case)
        photon_r = _finite_power(photon_r, f"{case.case_id} Photon R")
        photon_t = _finite_power(photon_t, f"{case.case_id} Photon T")
        tmm_r, tmm_t = solver(
            _tmm_polarization(case),
            case.n_incident,
            case.n_substrate,
            case.layers,
            case.angle_deg,
            case.wavelength_nm,
        )
        tmm_r = _finite_power(tmm_r, f"{case.case_id} tmm R")
        tmm_t = _finite_power(tmm_t, f"{case.case_id} tmm T")
        d_r, d_t, reasons = _compare_powers(photon_r, photon_t, tmm_r, tmm_t)
        _update_maximum(max_r, d_r, case.case_id)
        _update_maximum(max_t, d_t, case.case_id)
        entry = {
            "case_id": case.case_id,
            "family": case.family,
            "solver": case.solver,
            "wavelength_nm": case.wavelength_nm,
            "layers": [{"n": n, "thickness_nm": d} for n, d in case.layers],
            "angle_deg": case.angle_deg,
            "polarization": case.polarization,
            "photon_reflectance": photon_r,
            "photon_transmittance": photon_t,
            "tmm_reflectance": tmm_r,
            "tmm_transmittance": tmm_t,
            "reflectance_abs_difference": d_r,
            "transmittance_abs_difference": d_t,
        }
        if reasons:
            entry["reasons"] = reasons
            failures.append(entry)
        records.append(entry)

    sweep = run_sweep_comparison(solver)
    for key in ("reflectance", "transmittance"):
        sweep_max = sweep["maximum_differences"][key]
        target = max_r if key == "reflectance" else max_t
        if float(sweep_max["max_abs"]) >= float(target["max_abs"]):
            target["max_abs"] = sweep_max["max_abs"]
            target["case_id"] = sweep_max["case_id"]
    failures.extend(sweep["failures"])

    attempted = len(records) + int(sweep["attempted"])
    failed = len(failures)
    completed = attempted - failed
    tmm_version = None
    if tmm_available():
        try:
            tmm_version = importlib.metadata.version("tmm")
        except importlib.metadata.PackageNotFoundError:
            tmm_version = "unknown"

    passed = failed == 0 and attempted == completed and sweep["row_count"] == 18
    return {
        "passed": passed,
        "claim": "numerical cross-check against tmm; not experimental validation",
        "tolerance_abs": ABS_TOLERANCE,
        "attempted": attempted,
        "completed": completed,
        "failed": failed,
        "case_definitions": {
            "n_incident": N_INCIDENT,
            "n_substrate": N_SUBSTRATE,
            "normal_wavelengths_nm": list(NORMAL_WAVELENGTHS_NM),
            "oblique_angles_deg": list(OBLIQUE_ANGLES_DEG),
            "polarizations": list(POLARIZATIONS),
            "brewster_angle_deg": BREWSTER_ANGLE_DEG,
            "quarter_wave_coating": [{"n": n, "thickness_nm": d} for n, d in QUARTER_WAVE_COATING],
            "quarter_wave_stack": [{"n": n, "thickness_nm": d} for n, d in QUARTER_WAVE_STACK],
            "ab_layers": [{"n": n, "thickness_nm": d} for n, d in AB_LAYERS],
            "family_counts": {**families, "sweep": int(sweep["attempted"])},
            "cases": [
                {
                    "case_id": case.case_id,
                    "family": case.family,
                    "solver": case.solver,
                    "wavelength_nm": case.wavelength_nm,
                    "layers": [{"n": n, "thickness_nm": d} for n, d in case.layers],
                    "angle_deg": case.angle_deg,
                    "polarization": case.polarization,
                }
                for case in cases
            ],
        },
        "maximum_differences": {"reflectance": max_r, "transmittance": max_t},
        "failures": failures,
        "records": records,
        "sweep": {key: value for key, value in sweep.items() if key != "rows"},
        "environment": {
            "python_version": platform.python_version(),
            "photon_version": PHOTON_VERSION,
            "platform": sys.platform,
            "tmm_available": tmm_available(),
            "tmm_version": tmm_version,
            "reference_implementation": "tmm.coh_tmm (optional extra)",
            "production_implementation": "imported/installed photon API",
        },
    }


def main() -> int:
    """Print a JSON report. Missing ``tmm`` exits 0 with a skipped status."""
    if not tmm_available():
        skipped = {
            "passed": False,
            "skipped": True,
            "reason": "optional extra photon[benchmark] (tmm) is not installed",
            "claim": "numerical cross-check against tmm; not experimental validation",
        }
        json.dump(skipped, sys.stdout, indent=2)
        sys.stdout.write("\n")
        return 0
    report = run_comparison()
    json.dump(report, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
