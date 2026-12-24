"""Optional Photon-versus-``tmm`` numerical cross-check.

These tests skip cleanly when the ``[benchmark]`` extra is not installed.
They compare a fixed lossless real-index matrix; they are not experimental
validation and they do not change production solvers.
"""

from __future__ import annotations

import json

import pytest

from benchmarks import tmm_comparison

tmm = pytest.importorskip("tmm")


def test_fixed_matrix_agrees_with_tmm() -> None:
    report = tmm_comparison.run_comparison()
    assert report["passed"] is True
    assert report["failed"] == 0
    assert report["attempted"] == report["completed"]
    assert report["tolerance_abs"] == 1e-12
    assert "not experimental validation" in report["claim"]
    families = report["case_definitions"]["family_counts"]
    assert families["normal"] >= 1
    assert families["oblique"] >= 1
    assert families["sweep"] == 18
    solvers = {case["solver"] for case in report["case_definitions"]["cases"]}
    assert solvers == {"thinfilm_interference", "thinfilm_oblique"}
    polarizations = {
        case["polarization"]
        for case in report["case_definitions"]["cases"]
        if case["family"] == "oblique"
    }
    assert "s" in polarizations
    assert "p" in polarizations
    stack_ids = [
        case["case_id"]
        for case in report["case_definitions"]["cases"]
        if "quarter-wave-stack" in case["case_id"] or "quarter-wave-coating" in case["case_id"]
    ]
    assert stack_ids
    assert report["maximum_differences"]["reflectance"]["max_abs"] <= 1e-12
    assert report["maximum_differences"]["transmittance"]["max_abs"] <= 1e-12
    assert report["sweep"]["row_count"] == 18
    assert report["sweep"]["failed"] == 0
    assert report["environment"]["tmm_available"] is True
    assert tmm is not None


def test_wrong_tmm_transmittance_fails_even_when_reflectance_matches() -> None:
    def perturbed_tmm(*args: object, **kwargs: object) -> tuple[float, float]:
        reflectance, transmittance = tmm_comparison.tmm_power(*args, **kwargs)  # type: ignore[arg-type]
        return reflectance, transmittance + 1e-6

    report = tmm_comparison.run_comparison(tmm_solver=perturbed_tmm)
    assert report["passed"] is False
    assert report["failed"] == report["attempted"]
    assert report["maximum_differences"]["reflectance"]["max_abs"] <= 1e-12
    assert report["maximum_differences"]["transmittance"]["max_abs"] > 1e-12
    assert any(
        "transmittance difference exceeds tolerance" in entry["reasons"]
        for entry in report["failures"]
    )


def test_comparison_cli_exits_zero_when_the_matrix_passes(
    capsys: pytest.CaptureFixture[str],
) -> None:
    exit_code = tmm_comparison.main()
    captured = capsys.readouterr()
    report = json.loads(captured.out)
    assert exit_code == 0
    assert report["passed"] is True
    assert report.get("skipped") is not True
