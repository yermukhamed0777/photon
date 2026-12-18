"""Subprocess tests for the `photon rank-grid` command."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FIXTURE = PROJECT_ROOT / "examples" / "fixtures" / "two_film_grid.json"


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


def test_rank_grid_example_mean_r() -> None:
    result = run_cli(
        "rank-grid",
        str(FIXTURE),
        "--layer-a",
        "0",
        "--offset-a-nm",
        "0",
        "30",
        "60",
        "--layer-b",
        "1",
        "--offset-b-nm",
        "0",
        "30",
        "60",
        "--objective",
        "mean-r",
    )
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    payload = json.loads(result.stdout)
    assert payload["command"] == "rank-grid"
    assert payload["candidate_count"] == 9
    assert payload["objective"] == "mean-r"
    assert payload["selected_ordinal"] == 4
    assert payload["tied_ordinals"] == [4]
    assert payload["selected_thickness_a_nm"] == 100.0
    assert payload["selected_thickness_b_nm"] == 140.0
    assert payload["nominal"]["sample_count"] == 12
    assert all(candidate["sample_count"] == 12 for candidate in payload["candidates"])
    for ordinal, a, b, mean_r, max_r in (
        (0, 70.0, 110.0, 0.029704901477740183, 0.1264845764048949),
        (4, 100.0, 140.0, 0.005916491275181828, 0.022694546811241185),
        (8, 130.0, 170.0, 0.01554382228122316, 0.05591679032183687),
    ):
        candidate = payload["candidates"][ordinal]
        assert candidate["ordinal"] == ordinal
        assert (candidate["thickness_a_nm"], candidate["thickness_b_nm"]) == (a, b)
        assert candidate["mean_reflectance"] == pytest.approx(mean_r, abs=1e-12, rel=0)
        assert candidate["max_reflectance"] == pytest.approx(max_r, abs=1e-12, rel=0)


def test_rank_grid_example_max_r_selects_same_ordinal() -> None:
    result = run_cli(
        "rank-grid",
        str(FIXTURE),
        "--layer-a",
        "0",
        "--offset-a-nm",
        "0",
        "30",
        "60",
        "--layer-b",
        "1",
        "--offset-b-nm",
        "0",
        "30",
        "60",
        "--objective",
        "max-r",
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["objective"] == "max-r"
    assert payload["selected_ordinal"] == 4
    assert payload["tied_ordinals"] == [4]


def test_rank_grid_invalid_data_exits_two_with_empty_stdout() -> None:
    result = run_cli(
        "rank-grid",
        str(FIXTURE),
        "--layer-a",
        "0",
        "--offset-a-nm",
        "0",
        "30",
        "--layer-b",
        "1",
        "--offset-b-nm",
        "0",
        "nan",
        "--objective",
        "mean-r",
    )
    assert result.returncode == 2
    assert result.stdout == ""
    assert "Traceback" not in result.stderr
    error = json.loads(result.stderr)
    assert error["kind"] == "photon.cli_error"
    assert error["command"] == "rank-grid"
    assert error["error_type"] == "OpticalValidationError"


def test_rank_grid_help_lists_both_axes() -> None:
    result = run_cli("rank-grid", "--help")
    assert result.returncode == 0
    assert "--layer-a" in result.stdout
    assert "--offset-a-nm" in result.stdout
    assert "--layer-b" in result.stdout
    assert "--offset-b-nm" in result.stdout
