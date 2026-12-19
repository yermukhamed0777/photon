"""Subprocess tests for the `photon compare-sampling` command."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FIXTURE = PROJECT_ROOT / "examples" / "fixtures" / "two_film_grid.json"
REFINED_WAVELENGTHS = ("450", "475", "500", "525", "550", "575", "600", "625", "650")
REFINED_ANGLES = ("0", "15", "30", "45")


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


def comparison_args(
    *,
    objective: str = "mean-r",
    mean_limit: str = "0.016",
    peak_limit: str = "0.04",
    refined_wavelengths: tuple[str, ...] = REFINED_WAVELENGTHS,
    refined_angles: tuple[str, ...] = REFINED_ANGLES,
) -> list[str]:
    return [
        "compare-sampling",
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
        objective,
        "--mean-r-limit",
        mean_limit,
        "--peak-r-limit",
        peak_limit,
        "--refined-wavelength-nm",
        *refined_wavelengths,
        "--refined-angle-deg",
        *refined_angles,
    ]


@pytest.mark.parametrize("objective", ["mean-r", "max-r"])
def test_reference_comparison_cli(objective: str) -> None:
    result = run_cli(*comparison_args(objective=objective))
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    payload = json.loads(result.stdout)
    assert payload["command"] == "compare-sampling"
    assert payload["objective"] == objective
    assert payload["candidate_count"] == 9
    assert payload["original_sample_count"] == 12
    assert payload["refined_sample_count"] == 72
    assert payload["original_qualifying_ordinals"] == [4, 5, 7]
    assert payload["refined_qualifying_ordinals"] == [4, 5]
    assert payload["original_tied_ordinals"] == [4]
    assert payload["refined_tied_ordinals"] == [4]
    assert payload["original_selected_ordinal"] == 4
    assert payload["refined_selected_ordinal"] == 4
    assert payload["newly_qualifying_ordinals"] == []
    assert payload["newly_disqualified_ordinals"] == [7]
    assert payload["original"]["selected_thickness_a_nm"] == 100.0
    assert payload["original"]["selected_thickness_b_nm"] == 140.0
    assert payload["refined"]["selected_thickness_a_nm"] == 100.0
    assert payload["refined"]["selected_thickness_b_nm"] == 140.0
    ordinal_seven = payload["candidates"][7]
    assert ordinal_seven["ordinal"] == 7
    assert ordinal_seven["original_mean_reflectance"] == pytest.approx(
        0.015218544057017287,
        abs=1e-12,
        rel=0,
    )
    assert ordinal_seven["refined_mean_reflectance"] == pytest.approx(
        0.01620062156863942,
        abs=1e-12,
        rel=0,
    )
    assert ordinal_seven["original_max_reflectance"] == pytest.approx(
        0.030658875568697046,
        abs=1e-12,
        rel=0,
    )
    assert ordinal_seven["refined_max_reflectance"] == pytest.approx(
        0.03962302527652769,
        abs=1e-12,
        rel=0,
    )
    assert ordinal_seven["original_failed_criteria"] == []
    assert ordinal_seven["refined_failed_criteria"] == ["mean-r"]
    assert ordinal_seven["original_qualifies"] is True
    assert ordinal_seven["refined_qualifies"] is False
    assert ordinal_seven["delta_mean_reflectance"] > 0.0
    assert ordinal_seven["delta_max_reflectance"] > 0.0


def test_gains_case_cli() -> None:
    result = run_cli(*comparison_args(mean_limit="0.012", peak_limit="0.06"))
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["original_qualifying_ordinals"] == [4, 5]
    assert payload["refined_qualifying_ordinals"] == [3, 4, 5, 8]
    assert payload["newly_qualifying_ordinals"] == [3, 8]
    assert payload["newly_disqualified_ordinals"] == []


def test_no_qualifying_refined_design_exits_one_with_null_winner() -> None:
    result = run_cli(*comparison_args(mean_limit="0.005", peak_limit="0.02"))
    assert result.returncode == 1
    assert result.stderr == ""
    payload = json.loads(result.stdout)
    assert payload["original_qualifying_ordinals"] == []
    assert payload["refined_qualifying_ordinals"] == []
    assert payload["original_selected_ordinal"] is None
    assert payload["refined_selected_ordinal"] is None
    assert payload["original"]["selected_thickness_a_nm"] is None
    assert payload["refined"]["selected_thickness_a_nm"] is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"refined_wavelengths": ("450", "500", "650")},
        {"refined_angles": ("0", "15", "30", "45", "nan")},
        {"refined_angles": ("0", "30", "15", "45")},
    ],
    ids=["missing-original-point", "invalid-last-value", "unordered-refined-axis"],
)
def test_invalid_refined_axes_exit_two_with_empty_stdout(
    overrides: dict[str, tuple[str, ...]],
) -> None:
    result = run_cli(*comparison_args(**overrides))
    assert result.returncode == 2
    assert result.stdout == ""
    assert "Traceback" not in result.stderr
    error = json.loads(result.stderr)
    assert error["kind"] == "photon.cli_error"
    assert error["command"] == "compare-sampling"
    assert error["error_type"] == "OpticalValidationError"


def test_help_lists_refined_axes() -> None:
    result = run_cli("compare-sampling", "--help")
    assert result.returncode == 0
    assert "--refined-wavelength-nm" in result.stdout
    assert "--refined-angle-deg" in result.stdout
