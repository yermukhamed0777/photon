"""Regression tests for PHO-020 deterministic index-uncertainty propagation."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

from photon import (
    IndexedThinFilmUncertaintyResult,
    RobustThicknessGridScreening,
    robust_screen_thickness_grid,
    screen_thickness_grid,
    sweep_indexed_thinfilm_uncertainty,
)
from photon.core.exceptions import OpticalValidationError, SpectralRangeError
from photon.core.provenance import Provenance, ValueBasis
from photon.io import load_indexed_sweep_file
from photon.io.indexed_sweep import IndexedSweepInput, IndexedSweepLayerInput
from photon.materials.refractive_index import RefractiveIndexTable
from photon.optics.indexed_sweep import (
    MAX_UNCERTAINTY_CASES,
    UNCERTAINTY_ASSUMPTIONS,
    UNCERTAINTY_PROPAGATION_METHOD,
    sweep_indexed_thinfilm,
)
from photon.ranking import MAX_ROBUST_UNCERTAINTY_CASES

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FIXTURE = PROJECT_ROOT / "examples" / "fixtures" / "two_film_grid.json"
OFFSETS = (0.0, 30.0, 60.0)


def _provenance() -> Provenance:
    return Provenance(basis=ValueBasis.SYNTHETIC, source_ids=["synthetic-uncertainty-fixture"])


def _table(uncertainties: tuple[float | None, ...] | None) -> RefractiveIndexTable:
    return RefractiveIndexTable(
        (400.0, 550.0, 700.0),
        (1.50, 1.46, 1.45),
        _provenance(),
        uncertainties=uncertainties,
    )


def test_value_at_exposes_knot_and_interpolated_uncertainty() -> None:
    table = _table((0.002, 0.004, 0.002))
    knot = table.value_at(550.0)
    assert knot.is_sample
    assert float(knot) == 1.46
    assert knot.uncertainty == pytest.approx(0.004)

    interpolated = table.value_at(475.0)
    assert interpolated.is_interpolated
    assert float(interpolated) == pytest.approx(1.48)
    assert interpolated.uncertainty == pytest.approx(0.003)

    higher = table.value_at(625.0)
    assert higher.uncertainty == pytest.approx(0.003)


def test_value_at_missing_uncertainty_is_never_fabricated() -> None:
    assert _table(None).value_at(550.0).uncertainty is None
    assert _table(None).value_at(475.0).uncertainty is None
    partial = _table((0.002, None, 0.002))
    assert partial.value_at(550.0).uncertainty is None
    assert partial.value_at(475.0).uncertainty is None
    assert partial.value_at(400.0).uncertainty == pytest.approx(0.002)


def test_refractive_index_value_uncertainty_is_immutable() -> None:
    value = _table((0.002, 0.004, 0.002)).value_at(550.0)
    with pytest.raises(AttributeError):
        value.uncertainty = 0.1  # type: ignore[misc]


def test_uncertainty_sweep_preserves_nominal_results() -> None:
    table = _table((0.002, 0.004, 0.002))
    common = {
        "wavelength_nm": (450.0, 550.0, 650.0),
        "angle_deg": (0.0, 45.0),
        "layers": ((table, 100.0),),
        "polarization": "both",
        "n_incident": 1.0,
        "n_substrate": 1.5,
    }
    nominal = sweep_indexed_thinfilm(**common)
    result = sweep_indexed_thinfilm_uncertainty(**common)
    assert isinstance(result, IndexedThinFilmUncertaintyResult)
    assert result.row_count == nominal.row_count == 12
    for left, right in zip(nominal.rows, result.rows, strict=True):
        assert left.wavelength_nm == right.wavelength_nm
        assert left.angle_deg == right.angle_deg
        assert left.polarization == right.polarization
        assert left.reflectance == right.reflectance
        assert left.transmittance == right.transmittance
        assert right.reflectance_delta > 0.0
        assert right.transmittance_delta > 0.0
        # Lossless conservation: power redistribution gives equal magnitude bounds.
        assert right.reflectance_delta == pytest.approx(right.transmittance_delta, abs=1e-12)
        assert 0.0 <= right.reflectance_lower <= right.reflectance <= right.reflectance_upper <= 1.0
        assert (
            0.0
            <= right.transmittance_lower
            <= right.transmittance
            <= right.transmittance_upper
            <= 1.0
        )


def test_uncertainty_sweep_zero_when_no_uncertainty() -> None:
    table = _table(None)
    result = sweep_indexed_thinfilm_uncertainty(
        (450.0, 550.0),
        (0.0, 30.0),
        ((table, 100.0),),
        polarization="both",
        n_incident=1.0,
        n_substrate=1.5,
    )
    assert result.perturbation_case_count == 0
    assert all(
        row.reflectance_delta == 0.0 and row.transmittance_delta == 0.0 for row in result.rows
    )


def test_uncertainty_sweep_result_is_explicitly_labeled() -> None:
    result = sweep_indexed_thinfilm_uncertainty(
        (550.0,),
        (0.0,),
        ((_table((0.002, 0.004, 0.002)), 100.0),),
        polarization="s",
        n_incident=1.0,
        n_substrate=1.5,
    )
    payload = result.to_dict()
    assert payload["propagation_method"] == UNCERTAINTY_PROPAGATION_METHOD
    assert payload["assumptions"] == list(UNCERTAINTY_ASSUMPTIONS)
    assert payload["perturbation_case_count"] == 2
    assert payload["resolved_indices"][0]["layers"][0]["uncertainty"] == pytest.approx(0.004)
    lower, upper = payload["rows"][0]["reflectance_interval"]
    assert 0.0 <= lower <= upper <= 1.0


def test_uncertainty_sweep_rejects_nonpositive_lower_index() -> None:
    table = _table((0.002, 2.0, 0.002))
    with pytest.raises(OpticalValidationError, match="n - u <= 0"):
        sweep_indexed_thinfilm_uncertainty(
            (550.0,),
            (0.0,),
            ((table, 100.0),),
            polarization="s",
            n_incident=1.0,
            n_substrate=1.5,
        )


def test_uncertainty_sweep_rejects_out_of_range_table() -> None:
    table = _table((0.002, 0.004, 0.002))
    with pytest.raises(SpectralRangeError):
        sweep_indexed_thinfilm_uncertainty(
            (800.0,),
            (0.0,),
            ((table, 100.0),),
            polarization="s",
            n_incident=1.0,
            n_substrate=1.5,
        )


def test_uncertainty_sweep_preflights_work_cap() -> None:
    wavelengths = tuple(400.0 + index for index in range(MAX_UNCERTAINTY_CASES // 2 + 1))
    table = RefractiveIndexTable(
        wavelengths,
        tuple(1.46 for _ in wavelengths),
        _provenance(),
        uncertainties=tuple(0.001 for _ in wavelengths),
    )
    with pytest.raises(OpticalValidationError, match="solves; the limit"):
        sweep_indexed_thinfilm_uncertainty(
            wavelengths,
            (0.0,),
            ((table, 100.0),),
            polarization="s",
            n_incident=1.0,
            n_substrate=1.5,
        )


def _uncertain_fixture(index_uncertainty: float) -> IndexedSweepInput:
    request = load_indexed_sweep_file(FIXTURE)
    provenance = _provenance()
    layers = tuple(
        IndexedSweepLayerInput(
            thickness_nm=layer.thickness_nm,
            index_table=RefractiveIndexTable(
                request.wavelength_nm,
                tuple(layer.n for _ in request.wavelength_nm),
                provenance,
                uncertainties=tuple(index_uncertainty for _ in request.wavelength_nm),
            ),
        )
        for layer in request.layers
    )
    return IndexedSweepInput(
        wavelength_nm=request.wavelength_nm,
        angle_deg=request.angle_deg,
        polarization=request.polarization,
        n_incident=request.n_incident,
        n_substrate=request.n_substrate,
        layers=layers,
    )


def test_robust_screen_equals_nominal_when_no_uncertainty() -> None:
    request = load_indexed_sweep_file(FIXTURE)
    common = {
        "layer_a": 0,
        "layer_b": 1,
        "offset_a_nm": OFFSETS,
        "offset_b_nm": OFFSETS,
        "objective": "mean-r",
        "mean_r_limit": 0.016,
        "peak_r_limit": 0.04,
    }
    nominal = screen_thickness_grid(request, **common)
    robust = robust_screen_thickness_grid(request, **common)
    assert isinstance(robust, RobustThicknessGridScreening)
    assert robust.qualifying_ordinals == nominal.qualifying_ordinals == (4, 5, 7)
    assert robust.selected_ordinal == nominal.selected_ordinal == 4
    assert robust.perturbation_case_count == 0
    for left, right in zip(nominal.candidates, robust.candidates, strict=True):
        assert left.qualifies == right.qualifies
        assert right.mean_upper_reflectance == pytest.approx(left.mean_reflectance)
        assert right.peak_upper_reflectance == pytest.approx(left.max_reflectance)
        assert right.mean_reflectance == pytest.approx(left.mean_reflectance)


def test_robust_screen_disqualifies_marginal_design_under_uncertainty() -> None:
    request = load_indexed_sweep_file(FIXTURE)
    common = {
        "layer_a": 0,
        "layer_b": 1,
        "offset_a_nm": OFFSETS,
        "offset_b_nm": OFFSETS,
        "objective": "mean-r",
        "mean_r_limit": 0.016,
        "peak_r_limit": 0.04,
    }
    nominal = screen_thickness_grid(request, **common)
    robust = robust_screen_thickness_grid(_uncertain_fixture(0.01), **common)
    assert nominal.qualifying_ordinals == (4, 5, 7)
    assert robust.qualifying_ordinals == (4, 5)
    assert robust.selected_ordinal == 4
    ordinal_7 = robust.candidates[7]
    assert not ordinal_7.qualifies
    assert "mean-r" in ordinal_7.failed_criteria
    assert ordinal_7.mean_upper_reflectance > 0.016
    assert ordinal_7.mean_headroom < 0.0
    assert ordinal_7.worst_upper_case.sample_index >= 0
    assert robust.perturbation_case_count > 0
    assert robust.to_dict()["propagation_method"] == UNCERTAINTY_PROPAGATION_METHOD


def test_robust_screen_enforces_exact_upper_boundary() -> None:
    request = _uncertain_fixture(0.01)
    common = {
        "layer_a": 0,
        "layer_b": 1,
        "offset_a_nm": OFFSETS,
        "offset_b_nm": OFFSETS,
        "objective": "mean-r",
    }
    baseline = robust_screen_thickness_grid(
        request,
        **common,
        mean_r_limit=0.016626,
        peak_r_limit=0.04,
    )
    upper_mean = baseline.candidates[7].mean_upper_reflectance
    assert math.isfinite(upper_mean)
    at_limit = robust_screen_thickness_grid(
        request,
        **common,
        mean_r_limit=upper_mean,
        peak_r_limit=0.04,
    )
    assert at_limit.candidates[7].qualifies
    assert at_limit.candidates[7].mean_headroom == pytest.approx(0.0, abs=1e-15)
    below_limit = robust_screen_thickness_grid(
        request,
        **common,
        mean_r_limit=math.nextafter(upper_mean, 0.0),
        peak_r_limit=0.04,
    )
    assert not below_limit.candidates[7].qualifies


def test_robust_screen_supports_peak_objective_and_invalid_limits() -> None:
    request = _uncertain_fixture(0.005)
    common = {
        "layer_a": 0,
        "layer_b": 1,
        "offset_a_nm": OFFSETS,
        "offset_b_nm": OFFSETS,
        "objective": "max-r",
        "mean_r_limit": 0.05,
        "peak_r_limit": 0.04,
    }
    result = robust_screen_thickness_grid(request, **common)
    assert result.objective == "max-r"
    assert result.selected_ordinal is not None
    with pytest.raises(OpticalValidationError):
        robust_screen_thickness_grid(request, **{**common, "mean_r_limit": -0.1})
    with pytest.raises(OpticalValidationError):
        robust_screen_thickness_grid(request, **{**common, "peak_r_limit": float("nan")})


def test_robust_screen_preflights_work_cap() -> None:
    wavelengths = tuple(400.0 + 10.0 * index for index in range(12))
    table = RefractiveIndexTable(
        wavelengths,
        tuple(1.46 for _ in wavelengths),
        _provenance(),
        uncertainties=tuple(0.01 for _ in wavelengths),
    )
    layers = tuple(IndexedSweepLayerInput(thickness_nm=100.0, index_table=table) for _ in range(3))
    request = IndexedSweepInput(
        wavelength_nm=wavelengths,
        angle_deg=(0.0, 30.0),
        polarization="both",
        n_incident=1.0,
        n_substrate=1.5,
        layers=layers,
    )
    offsets = tuple(10.0 * index for index in range(8))
    with pytest.raises(OpticalValidationError, match="solves; the limit"):
        robust_screen_thickness_grid(
            request,
            layer_a=0,
            layer_b=1,
            offset_a_nm=offsets,
            offset_b_nm=offsets,
            objective="mean-r",
            mean_r_limit=0.5,
            peak_r_limit=0.5,
        )
    assert MAX_ROBUST_UNCERTAINTY_CASES > MAX_UNCERTAINTY_CASES


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "photon", *args],
        cwd=PROJECT_ROOT,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_robust_screen_grid_cli(tmp_path: Path) -> None:
    help_result = _run_cli("--help")
    assert help_result.returncode == 0
    assert "robust-screen-grid" in help_result.stdout

    # Uncertain material fixture: ordinal 7 is disqualified under uncertainty.
    uncertain_path = tmp_path / "uncertain_grid.json"
    uncertain_path.write_text(
        json.dumps(_uncertain_fixture(0.01).to_dict()),
        encoding="utf-8",
    )
    common = (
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
        "--mean-r-limit",
        "0.016",
        "--peak-r-limit",
        "0.04",
    )
    result = _run_cli("robust-screen-grid", str(uncertain_path), *common)
    assert result.returncode == 0
    assert result.stderr == ""
    payload = json.loads(result.stdout)
    assert payload["command"] == "robust-screen-grid"
    assert payload["qualifying_ordinals"] == [4, 5]
    assert payload["selected_ordinal"] == 4
    assert payload["propagation_method"] == UNCERTAINTY_PROPAGATION_METHOD

    strict = _run_cli(
        "robust-screen-grid",
        str(uncertain_path),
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
        "--mean-r-limit",
        "0.001",
        "--peak-r-limit",
        "0.04",
    )
    assert strict.returncode == 1
    assert json.loads(strict.stdout)["qualifying_ordinals"] == []

    invalid = _run_cli("robust-screen-grid", str(tmp_path / "missing.json"), *common)
    assert invalid.returncode == 2
    assert invalid.stdout == ""
    assert json.loads(invalid.stderr)["kind"] == "photon.cli_error"
