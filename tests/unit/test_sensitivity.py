"""Tests for deterministic one-film indexed thickness sensitivity."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

import photon.sensitivity as sensitivity_module
from benchmarks.thinfilm_reference import solve_reference
from photon import thickness_sensitivity
from photon.core.exceptions import OpticalValidationError
from photon.io import (
    IndexedSweepInput,
    IndexedSweepLayerInput,
    load_indexed_sweep_file,
)
from photon.optics import thinfilm_oblique
from photon.sensitivity import MAX_SENSITIVITY_OFFSETS

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FIXTURE = PROJECT_ROOT / "examples" / "fixtures" / "indexed_sweep.json"


def fixture_request() -> IndexedSweepInput:
    return load_indexed_sweep_file(FIXTURE)


def single_row_request(
    *,
    thickness_nm: float = 100.0,
    n: float = 1.5,
) -> IndexedSweepInput:
    return IndexedSweepInput(
        (550.0,),
        (0.0,),
        "s",
        1.0,
        1.5,
        (IndexedSweepLayerInput(thickness_nm=thickness_nm, n=n),),
    )


def test_example_offsets_report_order_thicknesses_and_deltas() -> None:
    request = fixture_request()
    original_table = request.layers[0].index_table
    study = thickness_sensitivity(
        request,
        layer_index=0,
        offset_nm=(-5, 0, 5),
    )
    assert request.layers[0].thickness_nm == 100.0
    assert request.layers[0].index_table is original_table
    assert study.layer_index == 0
    assert study.nominal_thickness_nm == 100.0
    assert study.offset_nm == (-5.0, 0.0, 5.0)
    assert study.nominal_row_count == 20
    assert study.comparison_row_count == 60
    assert [row.offset_index for row in study.rows] == [0] * 20 + [1] * 20 + [2] * 20
    assert {row.perturbed_thickness_nm for row in study.rows} == {95.0, 100.0, 105.0}
    for row in study.rows:
        assert row.nominal_thickness_nm == 100.0
        assert abs(row.delta_reflectance + row.delta_transmittance) <= 2e-9
        if row.offset_nm == 0.0:
            assert abs(row.delta_reflectance) <= 1e-12
            assert abs(row.delta_transmittance) <= 1e-12
    expected_max = max(abs(row.delta_reflectance) for row in study.rows)
    expected_case = next(row for row in study.rows if abs(row.delta_reflectance) == expected_max)
    assert study.max_abs_reflectance_change == expected_max
    assert study.max_abs_reflectance_change_case == expected_case


def test_selected_550nm_cases_match_direct_and_reference_calls() -> None:
    request = fixture_request()
    study = thickness_sensitivity(request, layer_index=0, offset_nm=(5.0,))
    case = next(
        row
        for row in study.rows
        if row.wavelength_nm == 550.0 and row.angle_deg == 45.0 and row.polarization == "p"
    )
    direct = thinfilm_oblique(
        550.0,
        ((1.46, 105.0),),
        angle_deg=45.0,
        polarization="p",
        n_incident=1.0,
        n_substrate=1.5,
    )
    reference = solve_reference(
        550.0,
        ((1.46, 105.0),),
        angle_deg=45.0,
        polarization="p",
        n_incident=1.0,
        n_substrate=1.5,
    )
    assert case.perturbed_reflectance == pytest.approx(direct[0], abs=1e-12)
    assert case.perturbed_transmittance == pytest.approx(direct[1], abs=1e-12)
    assert case.perturbed_reflectance == pytest.approx(
        reference.reflectance,
        abs=1e-12,
    )
    assert case.perturbed_transmittance == pytest.approx(
        reference.transmittance,
        abs=1e-12,
    )


def test_two_layer_study_changes_only_the_selected_layer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = IndexedSweepInput(
        (550.0,),
        (0.0,),
        "s",
        1.0,
        1.5,
        (
            IndexedSweepLayerInput(thickness_nm=70.0, n=1.33),
            IndexedSweepLayerInput(thickness_nm=110.0, n=1.80),
        ),
    )
    captured: list[tuple[tuple[float | object, float], ...]] = []
    real_solver = sensitivity_module.sweep_indexed_thinfilm

    def spy(wavelength_nm, angle_deg, layers, **kwargs):
        captured.append(layers)
        return real_solver(wavelength_nm, angle_deg, layers, **kwargs)

    monkeypatch.setattr(sensitivity_module, "sweep_indexed_thinfilm", spy)
    study = thickness_sensitivity(request, layer_index=0, offset_nm=(5.0,))
    assert len(captured) == 2
    nominal_layers = captured[0]
    perturbed_layers = captured[1]
    assert nominal_layers[0] == (1.33, 70.0)
    assert perturbed_layers[0] == (1.33, 75.0)
    assert nominal_layers[1] == perturbed_layers[1] == (1.80, 110.0)
    assert study.rows[0].perturbed_thickness_nm == 75.0


@pytest.mark.parametrize(
    "offset_nm",
    [
        (),
        {5.0, 0.0},
        frozenset({5.0}),
        (True,),
        (math.nan,),
        (math.inf,),
        (5.0, -200.0),
    ],
    ids=[
        "empty",
        "set",
        "frozenset",
        "bool",
        "nan",
        "inf",
        "negative-final",
    ],
)
def test_invalid_offsets_are_rejected_before_any_solve(
    monkeypatch: pytest.MonkeyPatch,
    offset_nm: object,
) -> None:
    called = False

    def forbidden_solver(*args: object, **kwargs: object) -> object:
        nonlocal called
        called = True
        raise AssertionError("solver must not be called for invalid sensitivity input")

    monkeypatch.setattr(sensitivity_module, "sweep_indexed_thinfilm", forbidden_solver)
    with pytest.raises(OpticalValidationError):
        thickness_sensitivity(
            fixture_request(),
            layer_index=0,
            offset_nm=offset_nm,
        )
    assert called is False


@pytest.mark.parametrize("layer_index", [-1, 1, True])
def test_invalid_layer_indices_are_rejected(layer_index: object) -> None:
    with pytest.raises(OpticalValidationError):
        thickness_sensitivity(
            fixture_request(),
            layer_index=layer_index,  # type: ignore[arg-type]
            offset_nm=(0.0,),
        )


def test_nonfinite_perturbed_thickness_is_rejected_before_solve(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = single_row_request(thickness_nm=1e308)
    called = False

    def forbidden_solver(*args: object, **kwargs: object) -> object:
        nonlocal called
        called = True
        raise AssertionError("solver must not be called for nonfinite arithmetic")

    monkeypatch.setattr(sensitivity_module, "sweep_indexed_thinfilm", forbidden_solver)
    with pytest.raises(OpticalValidationError):
        thickness_sensitivity(request, layer_index=0, offset_nm=(1e308,))
    assert called is False


def test_generator_offsets_are_bounded_at_64_plus_lookahead(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    consumed = 0

    def offsets():
        nonlocal consumed
        while True:
            consumed += 1
            yield float(consumed)

    called = False

    def forbidden_solver(*args: object, **kwargs: object) -> object:
        nonlocal called
        called = True
        raise AssertionError("solver must not be called for excessive offsets")

    monkeypatch.setattr(sensitivity_module, "sweep_indexed_thinfilm", forbidden_solver)
    with pytest.raises(OpticalValidationError):
        thickness_sensitivity(
            single_row_request(),
            layer_index=0,
            offset_nm=offsets(),
        )
    assert called is False
    assert consumed == MAX_SENSITIVITY_OFFSETS + 1


def test_64_offsets_and_generator_are_accepted() -> None:
    study = thickness_sensitivity(
        single_row_request(),
        layer_index=0,
        offset_nm=(float(index) for index in range(MAX_SENSITIVITY_OFFSETS)),
    )
    assert study.comparison_row_count == MAX_SENSITIVITY_OFFSETS
    assert study.offset_nm == tuple(float(index) for index in range(64))


def test_row_limit_includes_nominal_sweep_and_rejects_before_solve(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = IndexedSweepInput(
        (450.0, 500.0, 550.0, 600.0),
        tuple(float(index * 10) for index in range(8)),
        "both",
        1.0,
        1.5,
        (IndexedSweepLayerInput(thickness_nm=100.0, n=1.5),),
    )
    assert request.row_count == 64
    called = False

    def forbidden_solver(*args: object, **kwargs: object) -> object:
        nonlocal called
        called = True
        raise AssertionError("solver must not be called for excessive rows")

    monkeypatch.setattr(sensitivity_module, "sweep_indexed_thinfilm", forbidden_solver)
    with pytest.raises(OpticalValidationError, match="rows"):
        thickness_sensitivity(
            request,
            layer_index=0,
            offset_nm=(float(index) for index in range(64)),
        )
    assert called is False


def test_zero_resulting_thickness_is_valid() -> None:
    study = thickness_sensitivity(
        fixture_request(),
        layer_index=0,
        offset_nm=(-100.0,),
    )
    assert all(row.perturbed_thickness_nm == 0.0 for row in study.rows)


def test_repeat_order_and_tie_break_use_first_requested_occurrence() -> None:
    study = thickness_sensitivity(
        fixture_request(),
        layer_index=0,
        offset_nm=(5.0, 0.0, 5.0),
    )
    assert study.offset_nm == (5.0, 0.0, 5.0)
    first_offset_rows = [row for row in study.rows if row.offset_index == 0]
    repeated_rows = [row for row in study.rows if row.offset_index == 2]
    assert len(first_offset_rows) == len(repeated_rows) == 20
    for first, repeated in zip(first_offset_rows, repeated_rows, strict=True):
        assert first.offset_nm == repeated.offset_nm
        assert first.perturbed_thickness_nm == repeated.perturbed_thickness_nm
        assert first.nominal_reflectance == repeated.nominal_reflectance
        assert first.perturbed_reflectance == repeated.perturbed_reflectance
        assert first.delta_reflectance == repeated.delta_reflectance
        assert first.delta_transmittance == repeated.delta_transmittance

    tied = thickness_sensitivity(fixture_request(), layer_index=0, offset_nm=(0.0, 0.0))
    assert tied.max_abs_reflectance_change == 0.0
    assert tied.max_abs_reflectance_change_case == tied.rows[0]
    assert tied.max_abs_reflectance_change_case.offset_index == 0
