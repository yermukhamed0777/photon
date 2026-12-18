"""Subprocess tests for the `photon rank-scenarios` command."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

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


def test_rank_scenarios_example() -> None:
    result = run_cli(
        "rank-scenarios",
        str(FIXTURE),
        "--layer-index",
        "0",
        "--candidate-nm",
        "0",
        "5",
        "10",
        "--deviation-nm",
        "0",
        "5",
        "10",
    )
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    payload = json.loads(result.stdout)
    assert payload["command"] == "rank-scenarios"
    assert payload["candidate_count"] == 3
    assert payload["scenario_count"] == 9
    assert payload["baseline"]["sample_count"] == 20
    assert payload["nominal_selected_ordinal"] == 1
    assert payload["nominal_winner"]["selected_thickness_nm"] == 105.0
    assert payload["worst_case_selected_ordinal"] == 0
    assert payload["worst_case_winner"]["selected_thickness_nm"] == 100.0
    assert payload["nominal_tied_ordinals"] == [1]
    assert payload["worst_case_tied_ordinals"] == [0]
    assert all(candidate["scenario_count"] == 3 for candidate in payload["candidates"])
    assert all(
        scenario["sample_count"] == 20
        for candidate in payload["candidates"]
        for scenario in candidate["scenarios"]
    )
    scores = [candidate["worst_mean_reflectance"] for candidate in payload["candidates"]]
    assert scores == pytest.approx(
        [0.0368619408795022, 0.0368813469095581, 0.037054727505380455], abs=1e-12, rel=0
    )
    assert "supplied candidate/deviation scenarios only" in payload["scenario_model"]


def test_rank_scenarios_invalid_last_case_exits_two_with_empty_stdout() -> None:
    result = run_cli(
        "rank-scenarios",
        str(FIXTURE),
        "--layer-index",
        "0",
        "--candidate-nm",
        "0",
        "-10",
        "--deviation-nm",
        "0",
        "-200",
    )
    assert result.returncode == 2
    assert result.stdout == ""
    assert "Traceback" not in result.stdout + result.stderr
    error = json.loads(result.stderr)
    assert error["kind"] == "photon.cli_error"
    assert error["command"] == "rank-scenarios"
    assert error["error_type"] == "OpticalValidationError"


def test_help_lists_rank_scenarios_and_offset_wording() -> None:
    result = run_cli("rank-scenarios", "--help")
    assert result.returncode == 0
    assert "--candidate-nm" in result.stdout
    assert "--deviation-nm" in result.stdout
    assert "offset" in result.stdout
