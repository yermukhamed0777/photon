"""Subprocess acceptance tests for the `photon sweep-indexed` command."""

from __future__ import annotations

import importlib.util
import json
import math
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from photon.io import indexed_sweep_to_json, load_indexed_sweep_file
from photon.optics import sweep_thinfilm

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FIXTURE = PROJECT_ROOT / "examples" / "fixtures" / "indexed_sweep.json"
EXAMPLE = PROJECT_ROOT / "examples" / "index_table_sweep.py"


def run_cli(
    *args: str,
    cwd: Path = PROJECT_ROOT,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "photon", *args],
        cwd=cwd,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def load_example() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "index_table_sweep_example_for_cli",
        EXAMPLE,
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def error_payload(result: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    assert result.returncode == 2
    assert result.stdout == ""
    assert "Traceback" not in result.stdout + result.stderr
    payload = json.loads(result.stderr)
    assert payload["kind"] == "photon.cli_error"
    assert payload["command"] == "sweep-indexed"
    return payload


def test_help_lists_sweep_indexed() -> None:
    top = run_cli("--help")
    assert top.returncode == 0
    assert "sweep-indexed" in top.stdout
    command_help = run_cli("sweep-indexed", "--help")
    assert command_help.returncode == 0
    assert "FILE" in command_help.stdout


def test_fixture_matches_example_constants() -> None:
    fixture = load_indexed_sweep_file(FIXTURE)
    example = load_example()
    assert fixture.wavelength_nm == example.SWEEP_WAVELENGTHS_NM
    assert fixture.angle_deg == example.SWEEP_ANGLES_DEG
    assert fixture.polarization == "both"
    assert fixture.n_incident == example.N_INCIDENT
    assert fixture.n_substrate == example.N_SUBSTRATE
    assert len(fixture.layers) == 1
    layer = fixture.layers[0]
    assert layer.thickness_nm == example.FILM_THICKNESS_NM
    assert layer.index_table == example.SYNTHETIC_TABLE
    assert layer.to_dict()["index_table"] == example.SYNTHETIC_TABLE.to_dict()
    assert FIXTURE.read_text(encoding="utf-8") == indexed_sweep_to_json(fixture) + "\n"


def test_cli_acceptance_matches_api_and_scientific_anchors(work_tmp: Path) -> None:
    result = run_cli(
        "sweep-indexed",
        str(FIXTURE),
        cwd=work_tmp,
    )
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    assert list(work_tmp.iterdir()) == []
    payload = json.loads(result.stdout)
    assert set(payload) == {
        "schema_version",
        "kind",
        "command",
        "model",
        "result_basis",
        "units",
        "assumptions",
        "inputs",
        "resolved_indices",
        "row_count",
        "rows",
    }
    assert payload["schema_version"] == "1.0"
    assert payload["kind"] == "photon.cli_result"
    assert payload["command"] == "sweep-indexed"
    assert payload["model"] == "photon.optics.indexed_thinfilm_oblique"
    assert payload["result_basis"] == "simulation"
    assert payload["row_count"] == 20
    assert len(payload["rows"]) == 20
    assert payload["units"]["refractive_index"] == "1"
    assert any("absorption" in assumption.lower() for assumption in payload["assumptions"])

    record = load_indexed_sweep_file(FIXTURE)
    python_result = record.run()
    assert payload["rows"] == [row.to_dict() for row in python_result.rows]
    assert payload["resolved_indices"] == [
        resolved.to_dict() for resolved in python_result.resolved_indices
    ]

    resolved_by_wavelength = {
        resolved["wavelength_nm"]: resolved["layers"][0] for resolved in payload["resolved_indices"]
    }
    assert resolved_by_wavelength[500.0]["refractive_index"] == pytest.approx(
        1.48,
        abs=1e-12,
    )
    assert resolved_by_wavelength[600.0]["refractive_index"] == pytest.approx(
        1.45,
        abs=1e-12,
    )
    assert resolved_by_wavelength[500.0]["is_interpolated"] is True
    assert resolved_by_wavelength[600.0]["is_interpolated"] is True
    assert resolved_by_wavelength[550.0]["is_interpolated"] is False

    constant_550 = sweep_thinfilm(
        (550.0,),
        (0.0, 45.0),
        [(1.46, 100.0)],
        polarization="both",
        n_incident=1.0,
        n_substrate=1.5,
    )
    at_550 = [row for row in payload["rows"] if row["wavelength_nm"] == 550.0]
    assert len(at_550) == 4
    for row, constant_row in zip(at_550, constant_550.rows, strict=True):
        assert (row["angle_deg"], row["polarization"]) == (
            constant_row.angle_deg,
            constant_row.polarization,
        )
        assert row["reflectance"] == pytest.approx(
            constant_row.reflectance,
            abs=1e-12,
        )
        assert math.isfinite(row["reflectance"])
        assert math.isfinite(row["transmittance"])
        assert abs(row["reflectance"] + row["transmittance"] - 1.0) <= 1e-9

    at_45 = {row["polarization"]: row["reflectance"] for row in at_550 if row["angle_deg"] == 45.0}
    assert at_45["s"] == pytest.approx(0.0737852705767554, abs=1e-12)
    assert at_45["p"] == pytest.approx(0.005384410283291253, abs=1e-12)


def test_final_out_of_range_wavelength_produces_no_partial_rows(
    work_tmp: Path,
) -> None:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    payload["wavelength_nm"].append(700.0)
    path = work_tmp / "out-of-range.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    result = run_cli("sweep-indexed", str(path))
    error = error_payload(result)
    assert error["error_type"] == "SpectralRangeError"
    assert "Layer 0" in error["message"]
    assert "700" in error["message"]


def test_missing_or_malformed_file_uses_structured_error(work_tmp: Path) -> None:
    missing = run_cli("sweep-indexed", str(work_tmp / "missing.json"))
    assert error_payload(missing)["error_type"] == "FileNotFoundError"

    malformed = work_tmp / "malformed.json"
    malformed.write_text("{not valid json", encoding="utf-8")
    bad = run_cli("sweep-indexed", str(malformed))
    error = error_payload(bad)
    assert error["error_type"] == "SerializationError"


def test_surrogate_provenance_is_rejected_without_partial_output(
    work_tmp: Path,
) -> None:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    provenance = payload["layers"][0]["index_table"]["provenance"]
    provenance["notes"] = "bad-\ud800"
    path = work_tmp / "surrogate.json"
    path.write_text(json.dumps(payload, ensure_ascii=True), encoding="utf-8")
    result = run_cli("sweep-indexed", str(path))
    assert result.returncode == 2
    assert result.stdout == ""
    assert "Traceback" not in result.stdout + result.stderr
    error = json.loads(result.stderr)
    assert error["kind"] == "photon.cli_error"
    assert error["command"] == "sweep-indexed"
    assert error["error_type"] in {"OpticalValidationError", "SerializationError"}
