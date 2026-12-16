"""Integration tests for the fixed 480-case thin-film comparison runner."""

from __future__ import annotations

import json

from benchmarks import benchmark_thinfilm
from benchmarks.thinfilm_reference import ReferenceResult, solve_reference


def test_fixed_benchmark_passes_all_480_cases() -> None:
    report = benchmark_thinfilm.run_benchmark()
    assert report["passed"] is True
    assert report["attempted"] == 480
    assert report["completed"] == 480
    assert report["failed"] == 0
    definitions = report["case_definitions"]
    assert isinstance(definitions, dict)
    cases = definitions["cases"]
    assert len(cases) == 480
    assert len({case["case_id"] for case in cases}) == 480
    assert definitions["n_incident"] == 1.0
    assert definitions["n_substrate"] == 1.5
    assert definitions["wavelengths_nm"] == [450.0, 500.0, 550.0, 600.0, 650.0]
    assert definitions["angles_deg"] == [0.0, 15.0, 30.0, 45.0, 60.0, 75.0]
    assert definitions["polarizations"] == ["s", "p"]
    assert report["maximum_differences"]["reflectance"]["max_abs"] <= 1e-9
    assert report["maximum_differences"]["transmittance"]["max_abs"] <= 1e-9
    assert report["maximum_conservation_residual"]["reference"]["max_abs"] <= 1e-9
    assert report["maximum_conservation_residual"]["production"]["max_abs"] <= 1e-9
    assert report["analytical_controls"]["attempted"] == 5
    assert report["analytical_controls"]["failed"] == 0
    assert report["normal_incidence_controls"]["attempted"] == 40
    assert report["normal_incidence_controls"]["failed"] == 0


def test_wrong_transmittance_with_correct_reflectance_fails(
    capsys,
) -> None:
    def perturbed_reference(*args, **kwargs) -> ReferenceResult:
        result = solve_reference(*args, **kwargs)
        return ReferenceResult(
            reflectance=result.reflectance,
            transmittance=result.transmittance + 1e-6,
            linear_residual=result.linear_residual,
            condition_number=result.condition_number,
            unknown_count=result.unknown_count,
        )

    exit_code = benchmark_thinfilm.main(reference_solver=perturbed_reference)
    captured = capsys.readouterr()
    report = json.loads(captured.out)
    assert exit_code == 1
    assert report["passed"] is False
    assert report["failed"] == 480
    assert report["completed"] == 0
    assert report["maximum_differences"]["reflectance"]["max_abs"] <= 1e-9
    assert report["maximum_differences"]["transmittance"]["max_abs"] > 1e-9
    assert any(
        "transmittance difference exceeds tolerance" in entry["reasons"]
        for entry in report["failures"]
    )
