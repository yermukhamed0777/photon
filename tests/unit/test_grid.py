"""Tests for the joint two-film thickness grid ranking."""

from __future__ import annotations

import math
from dataclasses import replace
from pathlib import Path

import pytest

import photon.ranking as ranking_module
from benchmarks.thinfilm_reference import solve_reference
from photon import (
    rank_thickness_candidates,
    rank_thickness_grid,
)
from photon.core.exceptions import OpticalValidationError
from photon.io import (
    IndexedSweepInput,
    IndexedSweepLayerInput,
    load_indexed_sweep_file,
)
from photon.optics.indexed_sweep import sweep_indexed_thinfilm

PROJECT_ROOT = Path(__file__).resolve().parents[2]
GRID_FIXTURE = PROJECT_ROOT / "examples" / "fixtures" / "two_film_grid.json"
INDEXED_FIXTURE = PROJECT_ROOT / "examples" / "fixtures" / "indexed_sweep.json"
OFFSETS = (0.0, 30.0, 60.0)
ANCHORS = {
    0: (
        70.0,
        110.0,
        0.029704901477740183,
        0.1264845764048949,
    ),
    4: (
        100.0,
        140.0,
        0.005916491275181828,
        0.022694546811241185,
    ),
    8: (
        130.0,
        170.0,
        0.01554382228122316,
        0.05591679032183687,
    ),
}


def grid_request() -> IndexedSweepInput:
    return load_indexed_sweep_file(GRID_FIXTURE)


def row_count_64_request() -> IndexedSweepInput:
    return IndexedSweepInput(
        (450.0, 500.0, 550.0, 600.0),
        tuple(float(index * 10) for index in range(8)),
        "both",
        1.0,
        1.5,
        (
            IndexedSweepLayerInput(thickness_nm=70.0, n=1.33),
            IndexedSweepLayerInput(thickness_nm=110.0, n=1.80),
        ),
    )


def direct_scores(
    request: IndexedSweepInput,
    *,
    layer_a: int,
    layer_b: int,
    thickness_a: float,
    thickness_b: float,
) -> tuple[float, float]:
    layers = list(request.layers)
    layers[layer_a] = replace(layers[layer_a], thickness_nm=thickness_a)
    layers[layer_b] = replace(layers[layer_b], thickness_nm=thickness_b)
    modified = replace(request, layers=tuple(layers))
    result = sweep_indexed_thinfilm(
        modified.wavelength_nm,
        modified.angle_deg,
        modified.to_sweep_layers(),
        polarization=modified.polarization,
        n_incident=modified.n_incident,
        n_substrate=modified.n_substrate,
    )
    values = [row.reflectance for row in result.rows]
    return math.fsum(values) / len(values), max(values)


def test_fixture_anchors_and_nominal_separation() -> None:
    request = grid_request()
    study = rank_thickness_grid(
        request,
        layer_a=0,
        layer_b=1,
        offset_a_nm=OFFSETS,
        offset_b_nm=OFFSETS,
        objective="mean-r",
    )
    assert study.candidate_count == 9
    assert study.selected_ordinal == 4
    assert study.tied_ordinals == (4,)
    assert study.minimum_score == pytest.approx(0.005916491275181828, abs=1e-12)
    assert study.nominal.sample_count == 12
    assert study.nominal.mean_reflectance == pytest.approx(
        0.029704901477740183,
        abs=1e-12,
    )
    assert all(candidate.sample_count == 12 for candidate in study.candidates)
    for ordinal, (thickness_a, thickness_b, mean, maximum) in ANCHORS.items():
        candidate = study.candidates[ordinal]
        assert (candidate.thickness_a_nm, candidate.thickness_b_nm) == (
            thickness_a,
            thickness_b,
        )
        assert candidate.mean_reflectance == pytest.approx(mean, abs=1e-12)
        assert candidate.max_reflectance == pytest.approx(maximum, abs=1e-12)
    assert study.candidates[0].delta_mean_reflectance == 0.0
    assert study.candidates[0].delta_max_reflectance == 0.0
    max_study = rank_thickness_grid(
        request,
        layer_a=0,
        layer_b=1,
        offset_a_nm=OFFSETS,
        offset_b_nm=OFFSETS,
        objective="max-r",
    )
    assert max_study.selected_ordinal == 4
    assert max_study.tied_ordinals == (4,)


def test_full_grid_matches_direct_joint_calls() -> None:
    request = grid_request()
    study = rank_thickness_grid(
        request,
        layer_a=0,
        layer_b=1,
        offset_a_nm=OFFSETS,
        offset_b_nm=OFFSETS,
        objective="mean-r",
    )
    for candidate in study.candidates:
        mean, maximum = direct_scores(
            request,
            layer_a=0,
            layer_b=1,
            thickness_a=candidate.thickness_a_nm,
            thickness_b=candidate.thickness_b_nm,
        )
        assert candidate.mean_reflectance == pytest.approx(mean, abs=1e-15)
        assert candidate.max_reflectance == pytest.approx(maximum, abs=1e-15)
        assert candidate.ordinal == (
            candidate.axis_a_ordinal * len(OFFSETS) + candidate.axis_b_ordinal
        )


def test_representative_samples_match_boundary_reference() -> None:
    request = grid_request()
    study = rank_thickness_grid(
        request,
        layer_a=0,
        layer_b=1,
        offset_a_nm=OFFSETS,
        offset_b_nm=OFFSETS,
        objective="mean-r",
    )
    candidate = study.candidates[4]
    modified_layers = list(request.layers)
    modified_layers[0] = replace(
        modified_layers[0],
        thickness_nm=candidate.thickness_a_nm,
    )
    modified_layers[1] = replace(
        modified_layers[1],
        thickness_nm=candidate.thickness_b_nm,
    )
    modified = replace(request, layers=tuple(modified_layers))
    sweep = sweep_indexed_thinfilm(
        modified.wavelength_nm,
        modified.angle_deg,
        modified.to_sweep_layers(),
        polarization=modified.polarization,
        n_incident=modified.n_incident,
        n_substrate=modified.n_substrate,
    )
    for sample_index in (0, 5, 11):
        row = sweep.rows[sample_index]
        reference = solve_reference(
            row.wavelength_nm,
            ((1.33, candidate.thickness_a_nm), (1.80, candidate.thickness_b_nm)),
            angle_deg=row.angle_deg,
            polarization=row.polarization,
            n_incident=modified.n_incident,
            n_substrate=modified.n_substrate,
        )
        assert row.reflectance == pytest.approx(reference.reflectance, abs=1e-12)


@pytest.mark.parametrize("objective", ["mean-r", "max-r"])
def test_zero_only_second_axis_matches_rank_thickness(objective: str) -> None:
    request = grid_request()
    grid = rank_thickness_grid(
        request,
        layer_a=0,
        layer_b=1,
        offset_a_nm=OFFSETS,
        offset_b_nm=(0.0,),
        objective=objective,
    )
    ranking = rank_thickness_candidates(
        request,
        layer_index=0,
        offset_nm=OFFSETS,
        objective=objective,
    )
    assert grid.candidate_count == ranking.candidate_count
    assert grid.tied_ordinals == ranking.tied_ordinals
    assert grid.selected_ordinal == ranking.selected_ordinal
    for candidate, ranking_candidate in zip(
        grid.candidates,
        ranking.candidates,
        strict=True,
    ):
        assert candidate.mean_reflectance == ranking_candidate.mean_reflectance
        assert candidate.max_reflectance == ranking_candidate.max_reflectance
        assert candidate.thickness_a_nm == ranking_candidate.thickness_nm
        assert candidate.thickness_b_nm == 110.0


def test_swapped_axes_preserve_joint_pairs() -> None:
    request = grid_request()
    forward = rank_thickness_grid(
        request,
        layer_a=0,
        layer_b=1,
        offset_a_nm=OFFSETS,
        offset_b_nm=OFFSETS,
        objective="mean-r",
    )
    swapped = rank_thickness_grid(
        request,
        layer_a=1,
        layer_b=0,
        offset_a_nm=OFFSETS,
        offset_b_nm=OFFSETS,
        objective="mean-r",
    )
    for candidate in forward.candidates:
        counterpart = swapped.candidates[
            candidate.axis_b_ordinal * len(OFFSETS) + candidate.axis_a_ordinal
        ]
        assert counterpart.thickness_a_nm == candidate.thickness_b_nm
        assert counterpart.thickness_b_nm == candidate.thickness_a_nm
        assert counterpart.offset_a_nm == candidate.offset_b_nm
        assert counterpart.offset_b_nm == candidate.offset_a_nm
        assert counterpart.mean_reflectance == candidate.mean_reflectance
        assert counterpart.max_reflectance == candidate.max_reflectance


def test_third_fixed_tabulated_film_is_preserved() -> None:
    tabulated_layer = load_indexed_sweep_file(INDEXED_FIXTURE).layers[0]
    request = IndexedSweepInput(
        (450.0, 550.0, 650.0),
        (0.0, 45.0),
        "both",
        1.0,
        1.5,
        (
            IndexedSweepLayerInput(thickness_nm=70.0, n=1.33),
            IndexedSweepLayerInput(thickness_nm=110.0, n=1.80),
            tabulated_layer,
        ),
    )
    study = rank_thickness_grid(
        request,
        layer_a=0,
        layer_b=1,
        offset_a_nm=(0.0, 30.0),
        offset_b_nm=(0.0, 30.0),
        objective="mean-r",
    )
    for candidate in study.candidates:
        mean, maximum = direct_scores(
            request,
            layer_a=0,
            layer_b=1,
            thickness_a=candidate.thickness_a_nm,
            thickness_b=candidate.thickness_b_nm,
        )
        assert candidate.mean_reflectance == pytest.approx(mean, abs=1e-15)
        assert candidate.max_reflectance == pytest.approx(maximum, abs=1e-15)
    assert request.layers[2] == tabulated_layer


def test_repeated_generators_ties_and_axis_ordinals() -> None:
    request = grid_request()
    study = rank_thickness_grid(
        request,
        layer_a=0,
        layer_b=1,
        offset_a_nm=(value for value in (0.0, 30.0, 0.0, 30.0)),
        offset_b_nm=(value for value in (30.0, 0.0)),
        objective="mean-r",
    )
    assert study.offset_a_nm == (0.0, 30.0, 0.0, 30.0)
    assert study.offset_b_nm == (30.0, 0.0)
    assert study.candidate_count == 8
    assert study.tied_ordinals == (2, 6)
    assert study.selected_ordinal == 2
    for ordinal, axis_a_ordinal in ((2, 1), (6, 3)):
        candidate = study.candidates[ordinal]
        assert (candidate.axis_a_ordinal, candidate.axis_b_ordinal) == (
            axis_a_ordinal,
            0,
        )
        assert (candidate.thickness_a_nm, candidate.thickness_b_nm) == (100.0, 140.0)
    assert study.candidates[0].ordinal == 0
    assert study.candidates[0].axis_b_ordinal == 0
    assert study.candidates[1].axis_b_ordinal == 1


def test_zero_pair_reuses_nominal_solver_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_sweep = ranking_module.sweep_indexed_thinfilm
    calls = 0

    def spy(*args: object, **kwargs: object) -> object:
        nonlocal calls
        calls += 1
        return real_sweep(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(ranking_module, "sweep_indexed_thinfilm", spy)
    study = rank_thickness_grid(
        grid_request(),
        layer_a=0,
        layer_b=1,
        offset_a_nm=(0.0, 30.0),
        offset_b_nm=(0.0, 30.0),
        objective="mean-r",
    )
    assert calls == 4
    assert study.candidates[0].delta_mean_reflectance == 0.0
    assert study.candidates[0].delta_max_reflectance == 0.0


def test_invalid_last_element_makes_zero_solver_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0

    def forbidden(*args: object, **kwargs: object) -> object:
        nonlocal calls
        calls += 1
        raise AssertionError("solver must not run for invalid grid input")

    monkeypatch.setattr(ranking_module, "sweep_indexed_thinfilm", forbidden)
    with pytest.raises(OpticalValidationError):
        rank_thickness_grid(
            grid_request(),
            layer_a=0,
            layer_b=1,
            offset_a_nm=(0.0, 30.0),
            offset_b_nm=(0.0, 30.0, math.nan),
            objective="mean-r",
        )
    assert calls == 0


@pytest.mark.parametrize(
    "kwargs",
    [
        {"offset_a_nm": (), "offset_b_nm": (0.0,)},
        {"offset_a_nm": (0.0,), "offset_b_nm": ()},
        {"offset_a_nm": {0.0}, "offset_b_nm": (0.0,)},
        {"offset_a_nm": (True,), "offset_b_nm": (0.0,)},
        {"offset_a_nm": (0.0,), "offset_b_nm": (True,)},
        {"offset_a_nm": (math.nan,), "offset_b_nm": (0.0,)},
        {"offset_a_nm": (0.0,), "offset_b_nm": (math.inf,)},
        {"offset_a_nm": (-71.0,), "offset_b_nm": (0.0,)},
        {"offset_a_nm": (0.0,), "offset_b_nm": (-111.0,)},
        {"layer_a": 0, "layer_b": 0},
        {"layer_a": -1, "layer_b": 1},
        {"layer_a": True, "layer_b": 1},
        {"objective": "median-r"},
        {
            "offset_a_nm": tuple(range(8)),
            "offset_b_nm": tuple(range(9)),
        },
    ],
    ids=[
        "empty-a",
        "empty-b",
        "unordered-a",
        "bool-a",
        "bool-b",
        "nan-a",
        "inf-b",
        "negative-a",
        "negative-b",
        "same-layer",
        "negative-layer",
        "bool-layer",
        "invalid-objective",
        "over-pair-limit",
    ],
)
def test_invalid_grid_inputs_make_zero_solver_calls(
    monkeypatch: pytest.MonkeyPatch,
    kwargs: dict[str, object],
) -> None:
    calls = 0

    def forbidden(*args: object, **kwargs: object) -> object:
        nonlocal calls
        calls += 1
        raise AssertionError("solver must not run for invalid grid input")

    monkeypatch.setattr(ranking_module, "sweep_indexed_thinfilm", forbidden)
    parameters = {
        "layer_a": 0,
        "layer_b": 1,
        "offset_a_nm": (0.0,),
        "offset_b_nm": (0.0,),
        "objective": "mean-r",
    }
    parameters.update(kwargs)
    with pytest.raises(OpticalValidationError):
        rank_thickness_grid(grid_request(), **parameters)  # type: ignore[arg-type]
    assert calls == 0


def test_overflow_realized_thickness_makes_zero_solver_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0

    def forbidden(*args: object, **kwargs: object) -> object:
        nonlocal calls
        calls += 1
        raise AssertionError("solver must not run for overflow")

    monkeypatch.setattr(ranking_module, "sweep_indexed_thinfilm", forbidden)
    request = IndexedSweepInput(
        (550.0,),
        (0.0,),
        "s",
        1.0,
        1.5,
        (
            IndexedSweepLayerInput(thickness_nm=1e308, n=1.5),
            IndexedSweepLayerInput(thickness_nm=70.0, n=1.8),
        ),
    )
    with pytest.raises(OpticalValidationError, match="nonfinite"):
        rank_thickness_grid(
            request,
            layer_a=0,
            layer_b=1,
            offset_a_nm=(1e308,),
            offset_b_nm=(0.0,),
            objective="mean-r",
        )
    assert calls == 0


def test_exact_pair_limit_is_accepted() -> None:
    study = rank_thickness_grid(
        grid_request(),
        layer_a=0,
        layer_b=1,
        offset_a_nm=tuple(float(index) for index in range(64)),
        offset_b_nm=(0.0,),
        objective="mean-r",
    )
    assert study.candidate_count == 64
    assert study.selected_ordinal in range(64)


def test_exact_row_budget_is_accepted() -> None:
    study = rank_thickness_grid(
        row_count_64_request(),
        layer_a=0,
        layer_b=1,
        offset_a_nm=tuple(float(index) for index in range(63)),
        offset_b_nm=(0.0,),
        objective="mean-r",
    )
    assert study.candidate_count == 63
    assert study.nominal.sample_count == 64


def test_excessive_row_budget_makes_zero_solver_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0

    def forbidden(*args: object, **kwargs: object) -> object:
        nonlocal calls
        calls += 1
        raise AssertionError("solver must not run for excessive rows")

    monkeypatch.setattr(ranking_module, "sweep_indexed_thinfilm", forbidden)
    with pytest.raises(OpticalValidationError, match="rows"):
        rank_thickness_grid(
            row_count_64_request(),
            layer_a=0,
            layer_b=1,
            offset_a_nm=tuple(float(index) for index in range(64)),
            offset_b_nm=(0.0,),
            objective="mean-r",
        )
    assert calls == 0
