"""Subprocess tests for the `photon screen-grid` command."""

from __future__ import annotations

import json
import math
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


def screen_args(
    *,
    objective: str = "mean-r",
    mean_limit: str = "0.016",
    peak_limit: str = "0.04",
) -> list[str]:
    return [
        "screen-grid",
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
    ]


def test_reference_limit_cases() -> None:
    cases = [
        ("0.016", "0.04", [4, 5, 7], 4),
        ("0.010", "0.03", [4], 4),
    ]
    for mean_limit, peak_limit, qualifying, selected in cases:
        result = run_cli(*screen_args(mean_limit=mean_limit, peak_limit=peak_limit))
        assert result.returncode == 0, result.stderr
        assert result.stderr == ""
        payload = json.loads(result.stdout)
        assert payload["command"] == "screen-grid"
        assert payload["total"] == 9
        assert payload["qualifying_count"] == len(qualifying)
        assert payload["qualifying_ordinals"] == qualifying
        assert payload["selected_ordinal"] == selected
        assert payload["tied_ordinals"] == [selected]
        assert payload["selected_thickness_a_nm"] == 100.0
        assert payload["selected_thickness_b_nm"] == 140.0
        assert payload["mean_r_limit"] == float(mean_limit)
        assert payload["peak_r_limit"] == float(peak_limit)
        assert payload["minimum_qualifying_score"] == pytest.approx(
            0.005916491275181828,
            abs=1e-12,
            rel=0,
        )
        selected_payload = payload["candidates"][4]
        assert selected_payload["mean_reflectance"] == pytest.approx(
            0.005916491275181828,
            abs=1e-12,
            rel=0,
        )
        assert selected_payload["max_reflectance"] == pytest.approx(
            0.022694546811241185,
            abs=1e-12,
            rel=0,
        )
        assert selected_payload["qualifies"] is True
        assert selected_payload["failed_criteria"] == []
        assert selected_payload["mean_headroom"] >= 0.0
        assert selected_payload["peak_headroom"] >= 0.0
        assert payload["candidates"][0]["qualifies"] is False
        assert payload["candidates"][0]["failed_criteria"] == ["mean-r", "peak-r"]


def test_no_qualifying_design_exits_one_with_null_selection() -> None:
    result = run_cli(*screen_args(mean_limit="0.005", peak_limit="0.02"))
    assert result.returncode == 1
    assert result.stderr == ""
    payload = json.loads(result.stdout)
    assert payload["total"] == 9
    assert payload["qualifying_ordinals"] == []
    assert payload["qualifying_count"] == 0
    assert payload["tied_ordinals"] == []
    assert payload["selected_ordinal"] is None
    assert payload["minimum_qualifying_score"] is None
    assert payload["selected_thickness_a_nm"] is None
    assert payload["selected_thickness_b_nm"] is None
    assert all(candidate["qualifies"] is False for candidate in payload["candidates"])


def test_max_objective_and_exact_boundary_qualify() -> None:
    permissive = run_cli(*screen_args(objective="max-r", mean_limit="1", peak_limit="1"))
    assert permissive.returncode == 0, permissive.stderr
    permissive_payload = json.loads(permissive.stdout)
    assert permissive_payload["selected_ordinal"] == 4
    selected = permissive_payload["candidates"][4]
    mean_value = selected["mean_reflectance"]
    peak_value = selected["max_reflectance"]

    bound = run_cli(
        *screen_args(
            objective="max-r",
            mean_limit=repr(mean_value),
            peak_limit=repr(peak_value),
        )
    )
    assert bound.returncode == 0, bound.stderr
    bound_payload = json.loads(bound.stdout)
    assert bound_payload["objective"] == "max-r"
    assert bound_payload["qualifying_ordinals"] == [4]
    assert bound_payload["selected_ordinal"] == 4
    assert bound_payload["candidates"][4]["qualifies"] is True
    assert bound_payload["candidates"][4]["failed_criteria"] == []
    assert bound_payload["candidates"][4]["mean_headroom"] == 0.0
    assert bound_payload["candidates"][4]["peak_headroom"] == 0.0

    lower_mean = run_cli(
        *screen_args(
            objective="max-r",
            mean_limit=repr(math.nextafter(mean_value, -math.inf)),
            peak_limit=repr(peak_value),
        )
    )
    assert lower_mean.returncode == 1, lower_mean.stderr
    lower_mean_payload = json.loads(lower_mean.stdout)
    assert lower_mean_payload["candidates"][4]["qualifies"] is False
    assert lower_mean_payload["candidates"][4]["failed_criteria"] == ["mean-r"]
    assert lower_mean_payload["candidates"][4]["mean_headroom"] < 0.0

    lower_peak = run_cli(
        *screen_args(
            objective="max-r",
            mean_limit=repr(mean_value),
            peak_limit=repr(math.nextafter(peak_value, -math.inf)),
        )
    )
    assert lower_peak.returncode == 1, lower_peak.stderr
    lower_peak_payload = json.loads(lower_peak.stdout)
    assert lower_peak_payload["candidates"][4]["qualifies"] is False
    assert lower_peak_payload["candidates"][4]["failed_criteria"] == ["peak-r"]
    assert lower_peak_payload["candidates"][4]["peak_headroom"] < 0.0


def test_invalid_limit_exits_two_with_empty_stdout() -> None:
    result = run_cli(*screen_args(mean_limit="-0.01"))
    assert result.returncode == 2
    assert result.stdout == ""
    assert "Traceback" not in result.stderr
    error = json.loads(result.stderr)
    assert error["kind"] == "photon.cli_error"
    assert error["command"] == "screen-grid"
    assert error["error_type"] == "OpticalValidationError"


def test_missing_required_limit_exits_two_with_empty_stdout() -> None:
    args = screen_args()
    result = run_cli(*args[:-2])
    assert result.returncode == 2
    assert result.stdout == ""


def test_help_lists_limit_options() -> None:
    result = run_cli("screen-grid", "--help")
    assert result.returncode == 0
    assert "--mean-r-limit" in result.stdout
    assert "--peak-r-limit" in result.stdout
