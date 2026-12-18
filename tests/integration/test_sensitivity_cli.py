"""Subprocess tests for the `photon sensitivity` command."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FIXTURE = PROJECT_ROOT / "examples" / "fixtures" / "indexed_sweep.json"


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "photon", *args],
        cwd=PROJECT_ROOT,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def test_sensitivity_cli_example() -> None:
    result = run_cli(
        "sensitivity",
        str(FIXTURE),
        "--layer-index",
        "0",
        "--offset-nm",
        "-5",
        "0",
        "5",
    )
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    payload = json.loads(result.stdout)
    assert payload["kind"] == "photon.cli_result"
    assert payload["command"] == "sensitivity"
    assert payload["layer_index"] == 0
    assert payload["nominal_thickness_nm"] == 100.0
    assert payload["offset_nm"] == [-5.0, 0.0, 5.0]
    assert payload["nominal_row_count"] == 20
    assert payload["comparison_row_count"] == 60
    assert len(payload["rows"]) == 60
    assert {row["perturbed_thickness_nm"] for row in payload["rows"]} == {
        95.0,
        100.0,
        105.0,
    }
    for row in payload["rows"]:
        assert abs(row["delta_reflectance"] + row["delta_transmittance"]) <= 2e-9
        if row["offset_nm"] == 0.0:
            assert abs(row["delta_reflectance"]) <= 1e-12
            assert abs(row["delta_transmittance"]) <= 1e-12
    assert payload["max_abs_reflectance_change"] >= 0.0
    assert payload["max_abs_reflectance_change_case"]["offset_index"] in (0, 1, 2)


def test_sensitivity_cli_invalid_final_offset_exits_two_with_empty_stdout() -> None:
    result = run_cli(
        "sensitivity",
        str(FIXTURE),
        "--layer-index",
        "0",
        "--offset-nm",
        "5",
        "-200",
    )
    assert result.returncode == 2
    assert result.stdout == ""
    assert "Traceback" not in result.stdout + result.stderr
    error = json.loads(result.stderr)
    assert error["kind"] == "photon.cli_error"
    assert error["command"] == "sensitivity"
    assert error["error_type"] == "OpticalValidationError"


def test_help_lists_sensitivity() -> None:
    result = run_cli("--help")
    assert result.returncode == 0
    assert "sensitivity" in result.stdout
