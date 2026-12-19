"""Tests for screening joint two-film grids against reflectance limits."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

import photon.ranking as ranking_module
from photon import rank_thickness_grid, screen_thickness_grid
from photon.core.exceptions import OpticalValidationError
from photon.io import load_indexed_sweep_file
from photon.ranking import (
    NominalScore,
    ThicknessGridCandidateScore,
    ThicknessGridRanking,
    _WorstCaseSample,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FIXTURE = PROJECT_ROOT / "examples" / "fixtures" / "two_film_grid.json"
OFFSETS = (0.0, 30.0, 60.0)


def fixture_request():
    return load_indexed_sweep_file(FIXTURE)


def screen(mean_limit: object, peak_limit: object, *, objective: str = "mean-r"):
    return screen_thickness_grid(
        fixture_request(),
        layer_a=0,
        layer_b=1,
        offset_a_nm=OFFSETS,
        offset_b_nm=OFFSETS,
        objective=objective,
        mean_r_limit=mean_limit,
        peak_r_limit=peak_limit,
    )


def fake_candidate(ordinal: int, mean: float, maximum: float) -> ThicknessGridCandidateScore:
    return ThicknessGridCandidateScore(
        ordinal=ordinal,
        axis_a_ordinal=ordinal,
        axis_b_ordinal=0,
        offset_a_nm=float(ordinal),
        offset_b_nm=0.0,
        thickness_a_nm=70.0 + ordinal,
        thickness_b_nm=110.0,
        sample_count=12,
        mean_reflectance=mean,
        max_reflectance=maximum,
        delta_mean_reflectance=0.0,
        delta_max_reflectance=0.0,
        worst_case=_WorstCaseSample(
            sample_index=0,
            wavelength_nm=550.0,
            angle_deg=0.0,
            polarization="s",
        ),
    )


@pytest.mark.parametrize("objective", ["mean-r", "max-r"])
@pytest.mark.parametrize(
    ("mean_limit", "peak_limit", "qualifying", "selected"),
    [
        (0.016, 0.04, (4, 5, 7), 4),
        (0.010, 0.03, (4,), 4),
        (0.005, 0.02, (), None),
    ],
)
def test_reference_screening_cases(
    objective: str,
    mean_limit: float,
    peak_limit: float,
    qualifying: tuple[int, ...],
    selected: int | None,
) -> None:
    result = screen(mean_limit, peak_limit, objective=objective)
    assert result.total == 9
    assert result.objective == objective
    assert result.mean_r_limit == mean_limit
    assert result.peak_r_limit == peak_limit
    assert result.qualifying_ordinals == qualifying
    assert result.qualifying_count == len(qualifying)
    assert result.selected_ordinal == selected
    assert result.tied_ordinals == (() if selected is None else (selected,))
    assert (result.selected is None) is (selected is None)
    if selected is None:
        assert result.minimum_qualifying_score is None
        assert result.to_dict()["selected_ordinal"] is None
        assert result.to_dict()["candidates"]
    else:
        assert result.selected is not None
        assert (result.selected.thickness_a_nm, result.selected.thickness_b_nm) == (
            100.0,
            140.0,
        )
        expected_score = (
            result.candidates[4].mean_reflectance
            if objective == "mean-r"
            else result.candidates[4].max_reflectance
        )
        assert result.minimum_qualifying_score == expected_score


def test_all_candidates_and_headroom_are_retained() -> None:
    result = screen(0.016, 0.04)
    ranking = rank_thickness_grid(
        fixture_request(),
        layer_a=0,
        layer_b=1,
        offset_a_nm=OFFSETS,
        offset_b_nm=OFFSETS,
        objective="mean-r",
    )
    assert result.total == ranking.candidate_count
    for screened, candidate in zip(result.candidates, ranking.candidates, strict=True):
        assert screened.candidate == candidate
        assert screened.ordinal == candidate.ordinal
        assert screened.offset_a_nm == candidate.offset_a_nm
        assert screened.offset_b_nm == candidate.offset_b_nm
        assert screened.thickness_a_nm == candidate.thickness_a_nm
        assert screened.thickness_b_nm == candidate.thickness_b_nm
        assert screened.mean_reflectance == candidate.mean_reflectance
        assert screened.max_reflectance == candidate.max_reflectance
        assert screened.worst_case == candidate.worst_case
        assert screened.mean_headroom == 0.016 - candidate.mean_reflectance
        assert screened.peak_headroom == 0.04 - candidate.max_reflectance
    failed = result.candidates[0]
    assert failed.qualifies is False
    assert failed.failed_criteria == ("mean-r", "peak-r")
    assert failed.mean_headroom < 0.0
    assert failed.peak_headroom < 0.0
    chosen = result.candidates[4]
    assert chosen.qualifies is True
    assert chosen.failed_criteria == ()
    assert result.selected is chosen


def test_limits_use_unrounded_exact_boundaries() -> None:
    ranking = rank_thickness_grid(
        fixture_request(),
        layer_a=0,
        layer_b=1,
        offset_a_nm=OFFSETS,
        offset_b_nm=OFFSETS,
        objective="mean-r",
    )
    target = ranking.candidates[4]
    equal = screen(target.mean_reflectance, target.max_reflectance)
    equal_target = equal.candidates[4]
    assert equal_target.qualifies is True
    assert equal_target.failed_criteria == ()
    assert equal_target.mean_headroom == 0.0
    assert equal_target.peak_headroom == 0.0

    below_mean = math.nextafter(target.mean_reflectance, -math.inf)
    mean_failed = screen(below_mean, target.max_reflectance).candidates[4]
    assert mean_failed.qualifies is False
    assert mean_failed.failed_criteria == ("mean-r",)
    assert mean_failed.mean_headroom < 0.0
    assert mean_failed.mean_reflectance > below_mean

    below_peak = math.nextafter(target.max_reflectance, -math.inf)
    peak_failed = screen(target.mean_reflectance, below_peak).candidates[4]
    assert peak_failed.qualifies is False
    assert peak_failed.failed_criteria == ("peak-r",)
    assert peak_failed.peak_headroom < 0.0
    assert peak_failed.max_reflectance > below_peak


def test_controlled_over_limit_winner_cannot_enter_ties(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    candidates = (
        fake_candidate(0, 0.005, 0.05),
        fake_candidate(1, 0.010, 0.03),
        fake_candidate(2, 0.010 + 0.5e-12, 0.03),
        fake_candidate(3, 0.010 + 1.2e-12, 0.03),
        fake_candidate(4, 0.011, 0.03),
    )
    fake_ranking = ThicknessGridRanking(
        layer_a=0,
        layer_b=1,
        nominal_thickness_a_nm=70.0,
        nominal_thickness_b_nm=110.0,
        offset_a_nm=OFFSETS,
        offset_b_nm=OFFSETS,
        objective="mean-r",
        tie_tolerance=1e-12,
        nominal=NominalScore(
            sample_count=12,
            mean_reflectance=0.5,
            max_reflectance=0.6,
            worst_case=_WorstCaseSample(0, 550.0, 0.0, "s"),
        ),
        candidates=candidates,
        minimum_score=0.005,
        tied_ordinals=(0,),
        selected_ordinal=0,
    )
    monkeypatch.setattr(
        ranking_module,
        "rank_thickness_grid",
        lambda *args, **kwargs: fake_ranking,
    )
    result = screen(0.1, 0.04)
    assert result.qualifying_ordinals == (1, 2, 3, 4)
    assert result.tied_ordinals == (1, 2)
    assert result.selected_ordinal == 1
    assert result.selected is result.candidates[1]
    assert result.candidates[0].qualifies is False
    assert result.candidates[0].failed_criteria == ("peak-r",)
    assert result.minimum_qualifying_score == 0.010


def test_single_grid_ranking_call(monkeypatch: pytest.MonkeyPatch) -> None:
    real_grid = ranking_module.rank_thickness_grid
    calls = 0

    def spy(*args: object, **kwargs: object) -> ThicknessGridRanking:
        nonlocal calls
        calls += 1
        return real_grid(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(ranking_module, "rank_thickness_grid", spy)
    result = screen(0.016, 0.04)
    assert calls == 1
    assert result.total == 9


@pytest.mark.parametrize(
    ("mean_limit", "peak_limit"),
    [
        (None, 0.5),
        (0.5, None),
        (True, 0.5),
        (0.5, False),
        (-0.01, 0.5),
        (0.5, 1.01),
        (math.nan, 0.5),
        (0.5, math.inf),
        ("0.5", 0.5),
        (0.5, "0.5"),
    ],
    ids=[
        "missing-mean",
        "missing-peak",
        "bool-mean",
        "bool-peak",
        "below-zero",
        "above-one",
        "nan-mean",
        "inf-peak",
        "string-mean",
        "string-peak",
    ],
)
def test_invalid_limits_are_rejected_before_any_solve(
    monkeypatch: pytest.MonkeyPatch,
    mean_limit: object,
    peak_limit: object,
) -> None:
    calls = 0

    def forbidden(*args: object, **kwargs: object) -> object:
        nonlocal calls
        calls += 1
        raise AssertionError("grid ranking must not run for invalid limits")

    monkeypatch.setattr(ranking_module, "rank_thickness_grid", forbidden)
    with pytest.raises(OpticalValidationError):
        screen(mean_limit, peak_limit)
    assert calls == 0


@pytest.mark.parametrize(
    ("target", "value"),
    [
        ("mean", 10**400),
        ("mean", -(10**400)),
        ("peak", 10**400),
        ("peak", -(10**400)),
        ("mean", 10**5000),
        ("mean", -(10**5000)),
        ("peak", 10**5000),
        ("peak", -(10**5000)),
    ],
    ids=[
        "mean-pos-400",
        "mean-neg-400",
        "peak-pos-400",
        "peak-neg-400",
        "mean-pos-5000",
        "mean-neg-5000",
        "peak-pos-5000",
        "peak-neg-5000",
    ],
)
def test_unrepresentable_integer_limits_are_rejected_before_any_solve(
    monkeypatch: pytest.MonkeyPatch,
    target: str,
    value: int,
) -> None:
    calls = 0

    def forbidden(*args: object, **kwargs: object) -> object:
        nonlocal calls
        calls += 1
        raise AssertionError("grid ranking must not run for invalid limits")

    monkeypatch.setattr(ranking_module, "rank_thickness_grid", forbidden)
    mean_limit = value if target == "mean" else 0.016
    peak_limit = value if target == "peak" else 0.04
    with pytest.raises(OpticalValidationError):
        screen(mean_limit, peak_limit)
    assert calls == 0


@pytest.mark.parametrize(
    ("mean_limit", "peak_limit"),
    [(0, 0), (0, 1), (1, 0), (1, 1), (0.0, 1.0)],
    ids=["zero-zero", "zero-one", "one-zero", "one-one", "float-endpoints"],
)
def test_valid_endpoint_limits_remain_accepted(
    mean_limit: int | float,
    peak_limit: int | float,
) -> None:
    result = screen(mean_limit, peak_limit)
    assert result.mean_r_limit == float(mean_limit)
    assert result.peak_r_limit == float(peak_limit)
    assert result.total == 9
