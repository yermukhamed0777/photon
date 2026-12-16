"""Deterministic 480-case thin-film agreement benchmark.

Run from the ``photon`` repository root with the workspace interpreter:

    python -m benchmarks.benchmark_thinfilm

The independent boundary-condition reference is repository-only. Production
values come from the installed/imported ``photon`` API. The JSON report is
written to stdout; any missing, nonfinite, unresolved, or failing case exits
nonzero. Analytical and zero-degree normal-incidence controls are reported
separately and are not part of the 480 fixed cases.
"""

from __future__ import annotations

import importlib.util
import json
import math
import platform
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from photon import __version__ as PHOTON_VERSION
from photon.io import load_indexed_sweep_file
from photon.optics import thinfilm_interference, thinfilm_oblique
from photon.optics.indexed_sweep import sweep_indexed_thinfilm

try:
    from .thinfilm_reference import ReferenceResult, ReferenceSolveError, solve_reference
except ImportError:  # Direct script execution from the benchmarks directory.
    from thinfilm_reference import ReferenceResult, ReferenceSolveError, solve_reference

ABS_TOLERANCE = 1.0e-9
CONTROL_TOLERANCE = 1.0e-9
EXPECTED_CASE_COUNT = 480
PROJECT_ROOT = Path(__file__).resolve().parents[1]
INDEX_SWEEP_FIXTURE = PROJECT_ROOT / "examples" / "fixtures" / "indexed_sweep.json"

N_INCIDENT = 1.0
N_SUBSTRATE = 1.5
WAVELENGTHS_NM = (450.0, 500.0, 550.0, 600.0, 650.0)
ANGLES_DEG = (0.0, 15.0, 30.0, 45.0, 60.0, 75.0)
POLARIZATIONS = ("s", "p")
LAYER_A = (1.33, 70.0)
LAYER_B = (1.80, 110.0)
N_FILM = math.sqrt(N_SUBSTRATE)
QUARTER_WAVE_THICKNESS_NM = 550.0 / (4.0 * N_FILM)
INDEX_TABLE_WAVELENGTHS_NM = WAVELENGTHS_NM
INDEX_TABLE_INDICES = (1.50, 1.48, 1.46, 1.45, 1.44)
INDEX_TABLE_BY_WAVELENGTH = dict(zip(INDEX_TABLE_WAVELENGTHS_NM, INDEX_TABLE_INDICES, strict=True))
INDEX_LAYER_THICKNESS_NM = 100.0


@dataclass(frozen=True)
class StackDefinition:
    stack_id: str
    layers: tuple[tuple[float, float], ...] | None = None
    index_table: bool = False


STACKS = (
    StackDefinition("bare", ()),
    StackDefinition("single-zero-thickness", ((1.46, 0.0),)),
    StackDefinition("quarter-wave", ((N_FILM, QUARTER_WAVE_THICKNESS_NM),)),
    StackDefinition("A-B", (LAYER_A, LAYER_B)),
    StackDefinition("B-A", (LAYER_B, LAYER_A)),
    StackDefinition("A-A-B", (LAYER_A, LAYER_A, LAYER_B)),
    StackDefinition("ABx4", (LAYER_A, LAYER_B) * 4),
    StackDefinition("index-table-100nm", index_table=True),
)


def _case_id(
    stack_id: str,
    wavelength_nm: float,
    angle_deg: float,
    polarization: str,
) -> str:
    return (
        f"{stack_id}|wavelength_nm={wavelength_nm:g}"
        f"|angle_deg={angle_deg:g}|polarization={polarization}"
    )


def _reference_layers(
    stack: StackDefinition,
    wavelength_nm: float,
) -> tuple[tuple[float, float], ...]:
    if stack.layers is not None:
        return stack.layers
    return ((INDEX_TABLE_BY_WAVELENGTH[wavelength_nm], INDEX_LAYER_THICKNESS_NM),)


def _generate_cases() -> list[dict[str, object]]:
    cases: list[dict[str, object]] = []
    for stack in STACKS:
        for wavelength_nm in WAVELENGTHS_NM:
            for angle_deg in ANGLES_DEG:
                for polarization in POLARIZATIONS:
                    cases.append(
                        {
                            "case_id": _case_id(
                                stack.stack_id,
                                wavelength_nm,
                                angle_deg,
                                polarization,
                            ),
                            "stack_id": stack.stack_id,
                            "wavelength_nm": wavelength_nm,
                            "angle_deg": angle_deg,
                            "polarization": polarization,
                        }
                    )
    return cases


def _stack_definitions() -> list[dict[str, object]]:
    definitions: list[dict[str, object]] = []
    for stack in STACKS:
        if stack.index_table:
            definitions.append(
                {
                    "stack_id": stack.stack_id,
                    "kind": "synthetic-index-table",
                    "thickness_nm": INDEX_LAYER_THICKNESS_NM,
                    "wavelengths_nm": list(INDEX_TABLE_WAVELENGTHS_NM),
                    "indices": list(INDEX_TABLE_INDICES),
                    "reference_value_rule": "exact knot by benchmark wavelength",
                }
            )
        else:
            definitions.append(
                {
                    "stack_id": stack.stack_id,
                    "kind": "ordered-layers",
                    "layers": [
                        {"n": n, "thickness_nm": thickness} for n, thickness in (stack.layers or ())
                    ],
                }
            )
    return definitions


def _case_summary(case: dict[str, object] | None) -> dict[str, object] | None:
    if case is None:
        return None
    return {
        "case_id": case["case_id"],
        "stack_id": case["stack_id"],
        "wavelength_nm": case["wavelength_nm"],
        "angle_deg": case["angle_deg"],
        "polarization": case["polarization"],
    }


def _production_indexed_results() -> dict[tuple[float, float, str], tuple[float, float]]:
    request = load_indexed_sweep_file(INDEX_SWEEP_FIXTURE)
    if len(request.layers) != 1 or request.layers[0].index_table is None:
        raise RuntimeError("The indexed-sweep fixture must contain one table layer.")
    table = request.layers[0].index_table
    result = sweep_indexed_thinfilm(
        WAVELENGTHS_NM,
        ANGLES_DEG,
        [(table, INDEX_LAYER_THICKNESS_NM)],
        polarization="both",
        n_incident=N_INCIDENT,
        n_substrate=N_SUBSTRATE,
    )
    return {
        (row.wavelength_nm, row.angle_deg, row.polarization): (
            row.reflectance,
            row.transmittance,
        )
        for row in result.rows
    }


def _analytical_controls(
    reference_solver: Callable[..., ReferenceResult],
) -> dict[str, object]:
    controls = (
        {
            "name": "bare-1-to-1.5-normal",
            "wavelength_nm": 550.0,
            "layers": (),
            "angle_deg": 0.0,
            "polarization": "s",
            "n_incident": 1.0,
            "n_substrate": 1.5,
            "expected_reflectance": 0.04,
            "expected_transmittance": 0.96,
        },
        {
            "name": "matched-media-normal",
            "wavelength_nm": 550.0,
            "layers": (),
            "angle_deg": 0.0,
            "polarization": "s",
            "n_incident": 1.5,
            "n_substrate": 1.5,
            "expected_reflectance": 0.0,
            "expected_transmittance": 1.0,
        },
        {
            "name": "zero-thickness-identity",
            "wavelength_nm": 550.0,
            "layers": ((2.0, 0.0),),
            "angle_deg": 0.0,
            "polarization": "s",
            "n_incident": 1.0,
            "n_substrate": 1.5,
            "expected_reflectance": 0.04,
            "expected_transmittance": 0.96,
        },
        {
            "name": "550nm-quarter-wave-cancellation",
            "wavelength_nm": 550.0,
            "layers": ((N_FILM, QUARTER_WAVE_THICKNESS_NM),),
            "angle_deg": 0.0,
            "polarization": "s",
            "n_incident": 1.0,
            "n_substrate": 1.5,
            "expected_reflectance": 0.0,
            "expected_transmittance": 1.0,
        },
        {
            "name": "bare-brewster-p-minimum",
            "wavelength_nm": 550.0,
            "layers": (),
            "angle_deg": math.degrees(math.atan(1.5)),
            "polarization": "p",
            "n_incident": 1.0,
            "n_substrate": 1.5,
            "expected_reflectance": 0.0,
            "expected_transmittance": 1.0,
        },
    )
    results: list[dict[str, object]] = []
    for control in controls:
        entry: dict[str, object] = dict(control)
        entry["passed"] = False
        try:
            result = reference_solver(
                control["wavelength_nm"],
                control["layers"],
                angle_deg=control["angle_deg"],
                polarization=control["polarization"],
                n_incident=control["n_incident"],
                n_substrate=control["n_substrate"],
            )
            entry["reflectance"] = result.reflectance
            entry["transmittance"] = result.transmittance
            entry["passed"] = (
                abs(result.reflectance - control["expected_reflectance"]) <= CONTROL_TOLERANCE
                and abs(result.transmittance - control["expected_transmittance"])
                <= CONTROL_TOLERANCE
                and abs(result.reflectance + result.transmittance - 1.0) <= CONTROL_TOLERANCE
            )
        except Exception as exc:  # Keep a failing control visible in the report.
            entry["error_type"] = type(exc).__name__
            entry["message"] = str(exc)
        results.append(entry)
    failed = sum(1 for entry in results if not entry["passed"])
    return {
        "attempted": len(results),
        "completed": len(results) - failed,
        "failed": failed,
        "controls": results,
    }


def _normal_incidence_controls(
    reference_solver: Callable[..., ReferenceResult],
) -> dict[str, object]:
    cases: list[dict[str, object]] = []
    max_reference_difference = 0.0
    max_oblique_difference = 0.0
    for stack in STACKS:
        for wavelength_nm in WAVELENGTHS_NM:
            layers = _reference_layers(stack, wavelength_nm)
            entry: dict[str, object] = {
                "stack_id": stack.stack_id,
                "wavelength_nm": wavelength_nm,
                "passed": False,
            }
            try:
                reference = reference_solver(
                    wavelength_nm,
                    layers,
                    angle_deg=0.0,
                    polarization="s",
                    n_incident=N_INCIDENT,
                    n_substrate=N_SUBSTRATE,
                )
                normal = thinfilm_interference(
                    wavelength_nm,
                    layers,
                    n_incident=N_INCIDENT,
                    n_substrate=N_SUBSTRATE,
                )
                oblique_s = thinfilm_oblique(
                    wavelength_nm,
                    layers,
                    angle_deg=0.0,
                    polarization="s",
                    n_incident=N_INCIDENT,
                    n_substrate=N_SUBSTRATE,
                )
                oblique_p = thinfilm_oblique(
                    wavelength_nm,
                    layers,
                    angle_deg=0.0,
                    polarization="p",
                    n_incident=N_INCIDENT,
                    n_substrate=N_SUBSTRATE,
                )
                reference_values = (reference.reflectance, reference.transmittance)
                normal_values = (normal[0], normal[1])
                reference_difference = max(
                    abs(normal_values[0] - reference_values[0]),
                    abs(normal_values[1] - reference_values[1]),
                )
                oblique_difference = max(
                    abs(oblique_s[0] - reference_values[0]),
                    abs(oblique_s[1] - reference_values[1]),
                    abs(oblique_p[0] - reference_values[0]),
                    abs(oblique_p[1] - reference_values[1]),
                )
                max_reference_difference = max(
                    max_reference_difference,
                    reference_difference,
                )
                max_oblique_difference = max(
                    max_oblique_difference,
                    oblique_difference,
                )
                entry.update(
                    {
                        "reference_reflectance": reference_values[0],
                        "reference_transmittance": reference_values[1],
                        "normal_reflectance": normal_values[0],
                        "normal_transmittance": normal_values[1],
                        "oblique_s_reflectance": oblique_s[0],
                        "oblique_s_transmittance": oblique_s[1],
                        "oblique_p_reflectance": oblique_p[0],
                        "oblique_p_transmittance": oblique_p[1],
                        "normal_vs_reference_max_abs": reference_difference,
                        "oblique_vs_reference_max_abs": oblique_difference,
                        "passed": reference_difference <= CONTROL_TOLERANCE
                        and oblique_difference <= CONTROL_TOLERANCE,
                    }
                )
            except Exception as exc:  # Keep a failing control visible in the report.
                entry["error_type"] = type(exc).__name__
                entry["message"] = str(exc)
            cases.append(entry)
    failed = sum(1 for entry in cases if not entry["passed"])
    return {
        "attempted": len(cases),
        "completed": len(cases) - failed,
        "failed": failed,
        "max_abs_difference_vs_reference": max_reference_difference,
        "max_abs_difference_vs_oblique": max_oblique_difference,
        "cases": cases,
    }


def run_benchmark(
    *,
    reference_solver: Callable[..., ReferenceResult] | None = None,
) -> dict[str, object]:
    """Run the fixed benchmark and return the deterministic report."""
    solver = reference_solver or solve_reference
    cases = _generate_cases()
    case_ids = {str(case["case_id"]) for case in cases}
    generation_errors: list[dict[str, object]] = []
    if len(cases) != EXPECTED_CASE_COUNT:
        generation_errors.append(
            {
                "reason": "wrong case count",
                "expected": EXPECTED_CASE_COUNT,
                "actual": len(cases),
            }
        )
    if len(case_ids) != len(cases):
        generation_errors.append(
            {
                "reason": "duplicate case IDs",
                "case_count": len(cases),
                "unique_case_count": len(case_ids),
            }
        )

    indexed_error: Exception | None = None
    indexed_results: dict[tuple[float, float, str], tuple[float, float]] = {}
    try:
        indexed_results = _production_indexed_results()
    except Exception as exc:
        indexed_error = exc

    failures: list[dict[str, object]] = []
    max_reflectance_difference = 0.0
    max_reflectance_case: dict[str, object] | None = None
    max_transmittance_difference = 0.0
    max_transmittance_case: dict[str, object] | None = None
    max_reference_conservation = 0.0
    max_reference_conservation_case: dict[str, object] | None = None
    max_production_conservation = 0.0
    max_production_conservation_case: dict[str, object] | None = None
    max_reference_residual = 0.0
    max_reference_residual_case: dict[str, object] | None = None
    max_reference_condition = 0.0
    max_reference_condition_case: dict[str, object] | None = None
    completed = 0

    for case in cases:
        stack_id = str(case["stack_id"])
        wavelength_nm = float(case["wavelength_nm"])
        angle_deg = float(case["angle_deg"])
        polarization = str(case["polarization"])
        stack = next(item for item in STACKS if item.stack_id == stack_id)
        layers = _reference_layers(stack, wavelength_nm)
        reasons: list[str] = []
        entry: dict[str, object] = _case_summary(case) or {}

        reference: ReferenceResult | None = None
        production: tuple[float, float] | None = None
        try:
            reference = solver(
                wavelength_nm,
                layers,
                angle_deg=angle_deg,
                polarization=polarization,
                n_incident=N_INCIDENT,
                n_substrate=N_SUBSTRATE,
            )
            entry["reference_reflectance"] = reference.reflectance
            entry["reference_transmittance"] = reference.transmittance
            if not (
                math.isfinite(reference.reflectance) and math.isfinite(reference.transmittance)
            ):
                reasons.append("reference power fractions are nonfinite")
            max_reference_residual = max(max_reference_residual, reference.linear_residual)
            if reference.linear_residual >= max_reference_residual:
                max_reference_residual_case = _case_summary(case)
            max_reference_condition = max(max_reference_condition, reference.condition_number)
            if reference.condition_number >= max_reference_condition:
                max_reference_condition_case = _case_summary(case)
        except ReferenceSolveError as exc:
            entry["reference_error"] = {
                "type": type(exc).__name__,
                "message": str(exc),
                "linear_residual": exc.linear_residual,
                "condition_number": exc.condition_number,
            }
            reasons.append("reference solve failed")
        except Exception as exc:
            entry["reference_error"] = {
                "type": type(exc).__name__,
                "message": str(exc),
            }
            reasons.append("reference solve failed")

        try:
            if stack.index_table:
                if indexed_error is not None:
                    raise indexed_error
                production = indexed_results[(wavelength_nm, angle_deg, polarization)]
            else:
                production = thinfilm_oblique(
                    wavelength_nm,
                    layers,
                    angle_deg=angle_deg,
                    polarization=polarization,
                    n_incident=N_INCIDENT,
                    n_substrate=N_SUBSTRATE,
                )
            entry["production_reflectance"] = production[0]
            entry["production_transmittance"] = production[1]
            if not (math.isfinite(production[0]) and math.isfinite(production[1])):
                reasons.append("production power fractions are nonfinite")
        except Exception as exc:
            entry["production_error"] = {
                "type": type(exc).__name__,
                "message": str(exc),
            }
            reasons.append("production solve failed")

        if reference is not None and production is not None:
            reference_r = reference.reflectance
            reference_t = reference.transmittance
            production_r = production[0]
            production_t = production[1]
            reflectance_difference = abs(reference_r - production_r)
            transmittance_difference = abs(reference_t - production_t)
            reference_conservation = abs(reference_r + reference_t - 1.0)
            production_conservation = abs(production_r + production_t - 1.0)
            entry["reflectance_difference"] = reflectance_difference
            entry["transmittance_difference"] = transmittance_difference
            entry["reference_conservation_residual"] = reference_conservation
            entry["production_conservation_residual"] = production_conservation
            if reflectance_difference > max_reflectance_difference:
                max_reflectance_difference = reflectance_difference
                max_reflectance_case = _case_summary(case)
            if transmittance_difference > max_transmittance_difference:
                max_transmittance_difference = transmittance_difference
                max_transmittance_case = _case_summary(case)
            if reference_conservation > max_reference_conservation:
                max_reference_conservation = reference_conservation
                max_reference_conservation_case = _case_summary(case)
            if production_conservation > max_production_conservation:
                max_production_conservation = production_conservation
                max_production_conservation_case = _case_summary(case)
            if reflectance_difference > ABS_TOLERANCE:
                reasons.append("reflectance difference exceeds tolerance")
            if transmittance_difference > ABS_TOLERANCE:
                reasons.append("transmittance difference exceeds tolerance")
            if reference_conservation > ABS_TOLERANCE:
                reasons.append("reference conservation residual exceeds tolerance")
            if production_conservation > ABS_TOLERANCE:
                reasons.append("production conservation residual exceeds tolerance")

        if reasons:
            entry["reasons"] = reasons
            failures.append(entry)
        else:
            completed += 1

    analytical_controls = _analytical_controls(solver)
    normal_controls = _normal_incidence_controls(solver)
    passed = (
        not generation_errors
        and not failures
        and completed == len(cases)
        and len(cases) == EXPECTED_CASE_COUNT
        and analytical_controls["failed"] == 0
        and normal_controls["failed"] == 0
    )
    environment = {
        "python_version": platform.python_version(),
        "numpy_version": np.__version__,
        "photon_version": PHOTON_VERSION,
        "platform": sys.platform,
        "tmm_available": importlib.util.find_spec("tmm") is not None,
        "reference_implementation": "benchmarks/thinfilm_reference.py (repository-only)",
        "production_implementation": "imported/installed photon API",
    }
    case_definitions = {
        "n_incident": N_INCIDENT,
        "n_substrate": N_SUBSTRATE,
        "wavelengths_nm": list(WAVELENGTHS_NM),
        "angles_deg": list(ANGLES_DEG),
        "polarizations": list(POLARIZATIONS),
        "stacks": _stack_definitions(),
        "cases": cases,
    }
    return {
        "benchmark": "photon.thinfilm.agreement",
        "schema_version": "1.0",
        "passed": passed,
        "environment": environment,
        "case_definitions": case_definitions,
        "expected_case_count": EXPECTED_CASE_COUNT,
        "attempted": len(cases),
        "completed": completed,
        "failed": len(failures),
        "tolerance": ABS_TOLERANCE,
        "generation_errors": generation_errors,
        "failures": failures,
        "maximum_differences": {
            "reflectance": {
                "max_abs": max_reflectance_difference,
                "worst_case": max_reflectance_case,
            },
            "transmittance": {
                "max_abs": max_transmittance_difference,
                "worst_case": max_transmittance_case,
            },
        },
        "maximum_conservation_residual": {
            "reference": {
                "max_abs": max_reference_conservation,
                "worst_case": max_reference_conservation_case,
            },
            "production": {
                "max_abs": max_production_conservation,
                "worst_case": max_production_conservation_case,
            },
        },
        "reference_diagnostics": {
            "max_linear_residual": max_reference_residual,
            "max_linear_residual_case": max_reference_residual_case,
            "max_condition_number": max_reference_condition,
            "max_condition_number_case": max_reference_condition_case,
        },
        "analytical_controls": analytical_controls,
        "normal_incidence_controls": normal_controls,
    }


def main(
    *,
    reference_solver: Callable[..., ReferenceResult] | None = None,
) -> int:
    report = run_benchmark(reference_solver=reference_solver)
    print(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
