"""Tests for sampled one-film candidate/deviation scenario ranking."""

from __future__ import annotations

import math
from pathlib import Path
from types import SimpleNamespace

import pytest

import photon.ranking as ranking_module
from photon import rank_scenario_candidates, rank_thickness_candidates
from photon.core.exceptions import OpticalValidationError
from photon.io import (
    IndexedSweepInput,
    IndexedSweepLayerInput,
    load_indexed_sweep_file,
)
from photon.ranking import TIE_ABSOLUTE_TOLERANCE
from photon.sensitivity import thickness_sensitivity

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FIXTURE = PROJECT_ROOT / "examples" / "fixtures" / "indexed_sweep.json"


def fixture_request() -> IndexedSweepInput:
    return load_indexed_sweep_file(FIXTURE)


def single_row_request(*, thickness_nm: float = 100.0) -> IndexedSweepInput:
    return IndexedSweepInput(
        (550.0,),
        (0.0,),
        "s",
        1.0,
        1.5,
        (IndexedSweepLayerInput(thickness_nm=thickness_nm, n=1.5),),
    )


def row_count_64_request() -> IndexedSweepInput:
    return IndexedSweepInput(
        (450.0, 500.0, 550.0, 600.0),
        tuple(float(index * 10) for index in range(8)),
        "both",
        1.0,
        1.5,
        (IndexedSweepLayerInput(thickness_nm=100.0, n=1.5),),
    )


def direct_scenario_means(
    request: IndexedSweepInput,
    *,
    layer_index: int,
    candidates: tuple[float, ...],
    deviations: tuple[float, ...],
) -> dict[tuple[int, int], float]:
    means: dict[tuple[int, int], float] = {}
    for candidate_ordinal, candidate in enumerate(candidates):
        for deviation_ordinal, deviation in enumerate(deviations):
            study = thickness_sensitivity(
                request,
                layer_index=layer_index,
                offset_nm=(candidate + deviation,),
            )
            values = [row.perturbed_reflectance for row in study.rows]
            means[(candidate_ordinal, deviation_ordinal)] = math.fsum(values) / len(values)
    return means


def test_example_scenarios_match_anchors_and_nested_loop() -> None:
    request = fixture_request()
    candidates = (0.0, 5.0, 10.0)
    deviations = (0.0, 5.0, 10.0)
    study = rank_scenario_candidates(
        request,
        layer_index=0,
        candidate_nm=candidates,
        deviation_nm=deviations,
    )
    assert study.candidate_count == 3
    assert study.scenario_count == 9
    assert study.baseline_sample_count == 20
    assert study.baseline_mean_reflectance == pytest.approx(0.0368619408795022, abs=1e-12)
    assert study.nominal_selected_ordinal == 1
    assert study.nominal_winner.thickness_nm == 105.0
    assert study.worst_case_selected_ordinal == 0
    assert study.worst_case_winner.thickness_nm == 100.0
    assert [candidate.worst_mean_reflectance for candidate in study.candidates] == (
        pytest.approx(
            (
                0.0368619408795022,
                0.0368813469095581,
                0.037054727505380455,
            ),
            abs=1e-12,
        )
    )
    assert [candidate.zero_deviation_ordinal for candidate in study.candidates] == [
        0,
        0,
        0,
    ]
    assert [candidate.first_worst_deviation_ordinal for candidate in study.candidates] == [0, 2, 2]
    assert [candidate.first_worst_deviation_nm for candidate in study.candidates] == [
        0.0,
        10.0,
        10.0,
    ]
    assert all(
        len(candidate.scenarios) == 3
        and all(scenario.sample_count == 20 for scenario in candidate.scenarios)
        for candidate in study.candidates
    )
    means = direct_scenario_means(
        request,
        layer_index=0,
        candidates=candidates,
        deviations=deviations,
    )
    for candidate in study.candidates:
        for scenario in candidate.scenarios:
            assert scenario.mean_reflectance == pytest.approx(
                means[(scenario.candidate_ordinal, scenario.deviation_ordinal)],
                abs=1e-12,
            )
    assert study.candidates[0].worst_mean_reflectance < study.baseline_max_reflectance


def test_zero_only_deviation_matches_rank_thickness_mean_r() -> None:
    request = fixture_request()
    offsets = (-10.0, -5.0, 0.0, 5.0, 10.0)
    scenario = rank_scenario_candidates(
        request,
        layer_index=0,
        candidate_nm=offsets,
        deviation_nm=(0.0,),
    )
    ranking = rank_thickness_candidates(
        request,
        layer_index=0,
        offset_nm=offsets,
        objective="mean-r",
    )
    assert scenario.nominal_tied_ordinals == ranking.tied_ordinals
    assert scenario.nominal_selected_ordinal == ranking.selected_ordinal
    assert scenario.worst_case_tied_ordinals == ranking.tied_ordinals
    assert scenario.worst_case_selected_ordinal == ranking.selected_ordinal
    for candidate, ranking_candidate in zip(
        scenario.candidates,
        ranking.candidates,
        strict=True,
    ):
        assert candidate.zero_deviation_score == ranking_candidate.mean_reflectance
        assert candidate.worst_mean_reflectance == ranking_candidate.mean_reflectance
        assert candidate.thickness_nm == ranking_candidate.thickness_nm
        assert candidate.scenario_count == 1


def test_signed_and_repeated_scenarios_preserve_order_and_ordinals() -> None:
    study = rank_scenario_candidates(
        fixture_request(),
        layer_index=0,
        candidate_nm=(5.0, 0.0, 5.0),
        deviation_nm=(0.0, -5.0, 0.0),
    )
    assert study.candidate_nm == (5.0, 0.0, 5.0)
    assert study.deviation_nm == (0.0, -5.0, 0.0)
    assert [candidate.zero_deviation_ordinal for candidate in study.candidates] == [0, 0, 0]
    first = study.candidates[0]
    repeated = study.candidates[2]
    assert first.ordinal == 0
    assert repeated.ordinal == 2
    assert first.offset_nm == repeated.offset_nm == 5.0
    for left, right in zip(first.scenarios, repeated.scenarios, strict=True):
        assert left.candidate_ordinal == 0
        assert right.candidate_ordinal == 2
        assert left.deviation_ordinal == right.deviation_ordinal
        assert left.mean_reflectance == right.mean_reflectance
        assert left.realized_thickness_nm == right.realized_thickness_nm
    assert study.nominal_tied_ordinals == (0, 2)
    assert study.nominal_selected_ordinal == 0


def test_second_layer_is_held_fixed() -> None:
    request = IndexedSweepInput(
        (550.0,),
        (0.0, 45.0),
        "both",
        1.0,
        1.5,
        (
            IndexedSweepLayerInput(thickness_nm=70.0, n=1.33),
            IndexedSweepLayerInput(thickness_nm=110.0, n=1.80),
        ),
    )
    study = rank_scenario_candidates(
        request,
        layer_index=0,
        candidate_nm=(0.0, 5.0),
        deviation_nm=(0.0, 5.0),
    )
    for candidate in study.candidates:
        for scenario in candidate.scenarios:
            realized_layer = IndexedSweepLayerInput(
                thickness_nm=scenario.realized_thickness_nm,
                n=1.33,
            )
            expected_request = IndexedSweepInput(
                request.wavelength_nm,
                request.angle_deg,
                request.polarization,
                request.n_incident,
                request.n_substrate,
                (realized_layer, request.layers[1]),
            )
            expected = thickness_sensitivity(
                expected_request,
                layer_index=0,
                offset_nm=(0.0,),
            )
            expected_mean = math.fsum(row.perturbed_reflectance for row in expected.rows) / len(
                expected.rows
            )
            assert scenario.mean_reflectance == pytest.approx(expected_mean, abs=1e-12)
    assert request.layers[1].thickness_nm == 110.0


def test_single_flattened_candidate_major_ranking_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_ranking = ranking_module.rank_thickness_candidates
    calls: list[tuple[object, object, object, object]] = []

    def spy(request: IndexedSweepInput, **kwargs: object) -> object:
        calls.append(
            (
                request,
                kwargs["layer_index"],
                kwargs["offset_nm"],
                kwargs["objective"],
            )
        )
        return real_ranking(request, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(ranking_module, "rank_thickness_candidates", spy)
    study = rank_scenario_candidates(
        fixture_request(),
        layer_index=0,
        candidate_nm=(0.0, 5.0),
        deviation_nm=(0.0, 5.0),
    )
    assert len(calls) == 1
    assert calls[0][2] == (0.0, 5.0, 5.0, 10.0)
    assert calls[0][3] == "mean-r"
    assert study.scenario_count == 4


def test_global_tie_policy_for_nominal_and_worst_case(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base = 0.1
    worst_base = 0.2
    means = (
        base,
        worst_base,
        base + 1.2 * TIE_ABSOLUTE_TOLERANCE,
        worst_base + 0.5 * TIE_ABSOLUTE_TOLERANCE,
        base + 0.5 * TIE_ABSOLUTE_TOLERANCE,
        worst_base + 1.2 * TIE_ABSOLUTE_TOLERANCE,
    )
    candidates = [
        SimpleNamespace(
            thickness_nm=100.0 + index,
            sample_count=1,
            mean_reflectance=mean,
        )
        for index, mean in enumerate(means)
    ]
    fake_ranking = SimpleNamespace(
        layer_index=0,
        nominal=SimpleNamespace(
            sample_count=1,
            mean_reflectance=base,
            max_reflectance=worst_base,
        ),
        candidates=candidates,
    )
    monkeypatch.setattr(
        ranking_module,
        "rank_thickness_candidates",
        lambda *args, **kwargs: fake_ranking,
    )
    study = rank_scenario_candidates(
        fixture_request(),
        layer_index=0,
        candidate_nm=(0.0, 1.0, 2.0),
        deviation_nm=(0.0, 1.0),
    )
    assert study.nominal_tied_ordinals == (0, 2)
    assert study.nominal_selected_ordinal == 0
    assert study.worst_case_tied_ordinals == (0, 1)
    assert study.worst_case_selected_ordinal == 0


@pytest.mark.parametrize(
    ("candidate_nm", "deviation_nm"),
    [
        ((), (0.0,)),
        ((0.0,), ()),
        ({0.0}, (0.0,)),
        ((0.0,), {0.0}),
        ((True,), (0.0,)),
        ((0.0,), (True,)),
        ((math.nan,), (0.0,)),
        ((0.0,), (math.inf,)),
        ((0.0,), (1.0,)),
        ((-200.0,), (0.0,)),
        ((1e308,), (0.0, 1e308)),
        (tuple(range(8)), tuple(range(9))),
    ],
    ids=[
        "empty-candidates",
        "empty-deviations",
        "set-candidates",
        "set-deviations",
        "bool-candidate",
        "bool-deviation",
        "nan-candidate",
        "inf-deviation",
        "missing-zero",
        "negative-realized",
        "overflow",
        "pair-limit",
    ],
)
def test_invalid_scenarios_are_rejected_before_ranking(
    monkeypatch: pytest.MonkeyPatch,
    candidate_nm: object,
    deviation_nm: object,
) -> None:
    called = False

    def forbidden(*args: object, **kwargs: object) -> object:
        nonlocal called
        called = True
        raise AssertionError("ranking must not run for invalid scenario input")

    monkeypatch.setattr(ranking_module, "rank_thickness_candidates", forbidden)
    with pytest.raises(OpticalValidationError):
        rank_scenario_candidates(
            fixture_request(),
            layer_index=0,
            candidate_nm=candidate_nm,
            deviation_nm=deviation_nm,
        )
    assert called is False


@pytest.mark.parametrize("layer_index", [-1, 1, True])
def test_invalid_layer_indices_are_rejected(layer_index: object) -> None:
    with pytest.raises(OpticalValidationError):
        rank_scenario_candidates(
            fixture_request(),
            layer_index=layer_index,  # type: ignore[arg-type]
            candidate_nm=(0.0,),
            deviation_nm=(0.0,),
        )


def test_invalid_last_scenario_uses_zero_ranking_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called = False

    def forbidden(*args: object, **kwargs: object) -> object:
        nonlocal called
        called = True
        raise AssertionError("ranking must not run for an invalid final scenario")

    monkeypatch.setattr(ranking_module, "rank_thickness_candidates", forbidden)
    with pytest.raises(OpticalValidationError):
        rank_scenario_candidates(
            fixture_request(),
            layer_index=0,
            candidate_nm=(0.0, -10.0),
            deviation_nm=(0.0, -200.0),
        )
    assert called is False


def test_exact_pair_and_row_limits_are_accepted() -> None:
    pair_limited = rank_scenario_candidates(
        single_row_request(),
        layer_index=0,
        candidate_nm=(0.0,),
        deviation_nm=tuple(float(index) for index in range(64)),
    )
    assert pair_limited.scenario_count == 64
    assert pair_limited.baseline_sample_count == 1

    row_limited = rank_scenario_candidates(
        row_count_64_request(),
        layer_index=0,
        candidate_nm=tuple(float(index) for index in range(63)),
        deviation_nm=(0.0,),
    )
    assert row_limited.scenario_count == 63
    assert row_limited.baseline_sample_count == 64


def test_excessive_row_limit_is_rejected_before_ranking(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called = False

    def forbidden(*args: object, **kwargs: object) -> object:
        nonlocal called
        called = True
        raise AssertionError("ranking must not run for excessive rows")

    monkeypatch.setattr(ranking_module, "rank_thickness_candidates", forbidden)
    with pytest.raises(OpticalValidationError, match="rows"):
        rank_scenario_candidates(
            row_count_64_request(),
            layer_index=0,
            candidate_nm=tuple(float(index) for index in range(64)),
            deviation_nm=(0.0,),
        )
    assert called is False
