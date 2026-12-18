"""Subprocess tests for the `photon rank-thickness` command."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FIXTURE = PROJECT_ROOT / "examples" / "fixtures" / "indexed_sweep.json"
REFERENCE_MEANS = (
    0.0372748506989135,
    0.0370268941782299,
    0.0368619408795022,
    0.0367826163918785,
    0.0367895423632782,
)
REFERENCE_MAX = 0.0920133630455244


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


def test_rank_thickness_cli_example_mean_r() -> None:
    result = run_cli(
        "rank-thickness",
        str(FIXTURE),
        "--layer-index",
        "0",
        "--offset-nm",
        "-10",
        "-5",
        "0",
        "5",
        "10",
        "--objective",
        "mean-r",
    )
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    payload = json.loads(result.stdout)
    assert payload["kind"] == "photon.cli_result"
    assert payload["command"] == "rank-thickness"
    assert payload["layer_index"] == 0
    assert payload["nominal_thickness_nm"] == 100.0
    assert payload["objective"] == "mean-r"
    assert payload["candidate_count"] == 5
    assert payload["selected_ordinal"] == 3
    assert payload["selected_offset_nm"] == 5.0
    assert payload["selected_thickness_nm"] == 105.0
    assert payload["tied_ordinals"] == [3]
    assert payload["minimum_score"] == payload["candidates"][3]["mean_reflectance"]
    for candidate, expected in zip(payload["candidates"], REFERENCE_MEANS, strict=True):
        assert candidate["sample_count"] == 20
        assert abs(candidate["mean_reflectance"] - expected) <= 1e-12
    nominal = payload["nominal"]
    assert nominal["sample_count"] == 20
    assert nominal["mean_reflectance"] == payload["candidates"][2]["mean_reflectance"]
    assert abs(nominal["max_reflectance"] - REFERENCE_MAX) <= 1e-12


def test_rank_thickness_cli_example_max_r_ties_all_five() -> None:
    result = run_cli(
        "rank-thickness",
        str(FIXTURE),
        "--layer-index",
        "0",
        "--offset-nm",
        "-10",
        "-5",
        "0",
        "5",
        "10",
        "--objective",
        "max-r",
    )
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    payload = json.loads(result.stdout)
    assert payload["tied_ordinals"] == [0, 1, 2, 3, 4]
    assert payload["selected_ordinal"] == 0
    assert payload["selected_offset_nm"] == -10.0
    for candidate in payload["candidates"]:
        assert abs(candidate["max_reflectance"] - REFERENCE_MAX) <= 1e-12
    assert "spectral weighting" in payload["sampling_model"]


def test_rank_thickness_cli_invalid_final_offset_exits_two_with_empty_stdout() -> None:
    result = run_cli(
        "rank-thickness",
        str(FIXTURE),
        "--layer-index",
        "0",
        "--offset-nm",
        "5",
        "-200",
        "--objective",
        "mean-r",
    )
    assert result.returncode == 2
    assert result.stdout == ""
    assert "Traceback" not in result.stdout + result.stderr
    error = json.loads(result.stderr)
    assert error["kind"] == "photon.cli_error"
    assert error["command"] == "rank-thickness"
    assert error["error_type"] == "OpticalValidationError"


def test_rank_thickness_cli_invalid_objective_exits_two_with_empty_stdout() -> None:
    result = run_cli(
        "rank-thickness",
        str(FIXTURE),
        "--layer-index",
        "0",
        "--offset-nm",
        "0",
        "--objective",
        "min-r",
    )
    assert result.returncode == 2
    assert result.stdout == ""
    error = json.loads(result.stderr)
    assert error["kind"] == "photon.cli_error"
    assert error["error_type"] == "OpticalValidationError"


def test_rank_thickness_cli_missing_file_exits_two_with_empty_stdout(
    tmp_path: Path,
) -> None:
    result = run_cli(
        "rank-thickness",
        str(tmp_path / "absent.json"),
        "--layer-index",
        "0",
        "--offset-nm",
        "0",
        "--objective",
        "mean-r",
    )
    assert result.returncode == 2
    assert result.stdout == ""
    error = json.loads(result.stderr)
    assert error["kind"] == "photon.cli_error"
    assert "Traceback" not in result.stderr


def test_rank_thickness_cli_too_many_offsets_exits_two() -> None:
    offsets = [str(index) for index in range(65)]
    result = run_cli(
        "rank-thickness",
        str(FIXTURE),
        "--layer-index",
        "0",
        "--offset-nm",
        *offsets,
        "--objective",
        "mean-r",
    )
    assert result.returncode == 2
    assert result.stdout == ""
    error = json.loads(result.stderr)
    assert error["error_type"] == "OpticalValidationError"


def test_help_lists_rank_thickness() -> None:
    result = run_cli("--help")
    assert result.returncode == 0
    assert "rank-thickness" in result.stdout
