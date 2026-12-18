"""Tests for deterministic ranking of explicit one-film thickness offsets."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

import photon.ranking as ranking_module
import photon.sensitivity as sensitivity_module
from photon import rank_thickness_candidates, thickness_sensitivity
from photon.core.exceptions import OpticalValidationError
from photon.io import IndexedSweepInput, IndexedSweepLayerInput, load_indexed_sweep_file
from photon.ranking import TIE_ABSOLUTE_TOLERANCE
from photon.sensitivity import MAX_SENSITIVITY_OFFSETS, SensitivityRow, SensitivityStudy

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FIXTURE = PROJECT_ROOT / "examples" / "fixtures" / "indexed_sweep.json"
EXAMPLE_OFFSETS = (-10.0, -5.0, 0.0, 5.0, 10.0)
EXAMPLE_MEANS = (
    0.0372748506989135,
    0.0370268941782299,
    0.0368619408795022,
    0.0367826163918785,
    0.0367895423632782,
)
EXAMPLE_MAX = 0.0920133630455244


def fixture_request() -> IndexedSweepInput:
    return load_indexed_sweep_file(FIXTURE)


def single_row_request(
    *,
    thickness_nm: float = 100.0,
    n: float = 1.46,
    wavelength_nm: float = 550.0,
) -> IndexedSweepInput:
    return IndexedSweepInput(
        (wavelength_nm,),
        (0.0,),
        "s",
        1.0,
        1.5,
        (IndexedSweepLayerInput(thickness_nm=thickness_nm, n=n),),
    )


def band_request() -> IndexedSweepInput:
    return IndexedSweepInput(
        (520.0, 560.0, 600.0),
        (0.0, 45.0),
        "s",
        1.0,
        1.5,
        (IndexedSweepLayerInput(thickness_nm=100.0, n=1.46),),
    )


def row(
    *,
    offset_index: int,
    offset_nm: float,
    thickness_nm: float,
    nominal_reflectance: float,
    perturbed_reflectance: float,
    wavelength_nm: float = 550.0,
) -> SensitivityRow:
    return SensitivityRow(
        offset_index=offset_index,
        offset_nm=offset_nm,
        nominal_thickness_nm=100.0,
        perturbed_thickness_nm=thickness_nm,
        wavelength_nm=wavelength_nm,
        angle_deg=0.0,
        polarization="s",
        nominal_reflectance=nominal_reflectance,
        nominal_transmittance=1.0 - nominal_reflectance,
        perturbed_reflectance=perturbed_reflectance,
        perturbed_transmittance=1.0 - perturbed_reflectance,
        delta_reflectance=perturbed_reflectance - nominal_reflectance,
        delta_transmittance=nominal_reflectance - perturbed_reflectance,
    )


def fake_study(rows: list[SensitivityRow], offsets: tuple[float, ...]) -> SensitivityStudy:
    first = rows[0]
    return SensitivityStudy(
        layer_index=0,
        nominal_thickness_nm=first.nominal_thickness_nm,
        offset_nm=offsets,
        nominal_row_count=1,
        rows=tuple(rows),
        max_abs_reflectance_change=0.0,
        max_abs_reflectance_change_case=first,
    )


def test_example_mean_objective_selects_ordinal_three() -> None:
    ranking = rank_thickness_candidates(
        fixture_request(),
        layer_index=0,
        offset_nm=EXAMPLE_OFFSETS,
        objective="mean-r",
    )
    assert ranking.layer_index == 0
    assert ranking.nominal_thickness_nm == 100.0
    assert ranking.candidate_count == 5
    assert [candidate.ordinal for candidate in ranking.candidates] == [0, 1, 2, 3, 4]
    assert [candidate.offset_nm for candidate in ranking.candidates] == list(EXAMPLE_OFFSETS)
    assert [candidate.thickness_nm for candidate in ranking.candidates] == [
        90.0,
        95.0,
        100.0,
        105.0,
        110.0,
    ]
    assert {candidate.sample_count for candidate in ranking.candidates} == {20}
    for candidate, expected in zip(ranking.candidates, EXAMPLE_MEANS, strict=True):
        assert abs(candidate.mean_reflectance - expected) <= 1e-12
    assert ranking.objective == "mean-r"
    assert ranking.tied_ordinals == (3,)
    assert ranking.selected_ordinal == 3
    assert ranking.selected.thickness_nm == 105.0
    assert ranking.minimum_score == ranking.candidates[3].mean_reflectance


def test_example_max_objective_reports_all_five_as_tied() -> None:
    ranking = rank_thickness_candidates(
        fixture_request(),
        layer_index=0,
        offset_nm=EXAMPLE_OFFSETS,
        objective="max-r",
    )
    assert ranking.tied_ordinals == (0, 1, 2, 3, 4)
    assert ranking.selected_ordinal == 0
    assert ranking.selected.thickness_nm == 90.0
    for candidate in ranking.candidates:
        assert abs(candidate.max_reflectance - EXAMPLE_MAX) <= 1e-12
    assert ranking.minimum_score == min(
        candidate.max_reflectance for candidate in ranking.candidates
    )


def test_nominal_scores_are_separate_and_match_direct_sensitivity_rows() -> None:
    request = fixture_request()
    study = thickness_sensitivity(request, layer_index=0, offset_nm=EXAMPLE_OFFSETS)
    nominal = [item.nominal_reflectance for item in study.rows if item.offset_index == 0]
    ranking = rank_thickness_candidates(
        request,
        layer_index=0,
        offset_nm=EXAMPLE_OFFSETS,
        objective="mean-r",
    )
    assert ranking.nominal.sample_count == 20
    assert ranking.nominal.mean_reflectance == math.fsum(nominal) / len(nominal)
    assert ranking.nominal.max_reflectance == max(nominal)
    expected_index = nominal.index(max(nominal))
    assert ranking.nominal.worst_case.sample_index == expected_index
    assert ranking.nominal.worst_case.wavelength_nm == study.rows[expected_index].wavelength_nm
    assert ranking.nominal.worst_case.angle_deg == study.rows[expected_index].angle_deg
    assert ranking.nominal.worst_case.polarization == study.rows[expected_index].polarization
    for candidate in ranking.candidates:
        values = [
            item.perturbed_reflectance
            for item in study.rows
            if item.offset_index == candidate.ordinal
        ]
        assert candidate.mean_reflectance == math.fsum(values) / len(values)
        assert candidate.max_reflectance == max(values)
        assert candidate.delta_mean_reflectance == (
            candidate.mean_reflectance - ranking.nominal.mean_reflectance
        )
        assert candidate.delta_max_reflectance == (
            candidate.max_reflectance - ranking.nominal.max_reflectance
        )


def test_max_objective_can_have_a_unique_winner_where_mean_differs() -> None:
    request = band_request()
    offsets = (-20.0, -15.0, -10.0, -5.0, 0.0, 5.0, 10.0, 15.0, 20.0)
    mean_ranking = rank_thickness_candidates(
        request,
        layer_index=0,
        offset_nm=offsets,
        objective="mean-r",
    )
    max_ranking = rank_thickness_candidates(
        request,
        layer_index=0,
        offset_nm=offsets,
        objective="max-r",
    )
    assert mean_ranking.tied_ordinals == (5,)
    assert mean_ranking.selected.thickness_nm == 105.0
    assert max_ranking.tied_ordinals == (6,)
    assert max_ranking.selected.thickness_nm == 110.0
    assert mean_ranking.selected_ordinal != max_ranking.selected_ordinal


def test_repeated_offsets_keep_their_input_ordinals_and_tie() -> None:
    ranking = rank_thickness_candidates(
        fixture_request(),
        layer_index=0,
        offset_nm=(5.0, -5.0, 5.0),
        objective="mean-r",
    )
    assert [candidate.offset_nm for candidate in ranking.candidates] == [5.0, -5.0, 5.0]
    assert [candidate.thickness_nm for candidate in ranking.candidates] == [105.0, 95.0, 105.0]
    assert ranking.tied_ordinals == (0, 2)
    assert ranking.selected_ordinal == 0
    first, repeated = ranking.candidates[0], ranking.candidates[2]
    assert first.mean_reflectance == repeated.mean_reflectance
    assert first.max_reflectance == repeated.max_reflectance
    assert first.worst_case == repeated.worst_case


def test_reordered_ties_select_the_earliest_supplied_ordinal() -> None:
    first = rank_thickness_candidates(
        fixture_request(),
        layer_index=0,
        offset_nm=(5.0, 5.0, -5.0),
        objective="mean-r",
    )
    second = rank_thickness_candidates(
        fixture_request(),
        layer_index=0,
        offset_nm=(-5.0, 5.0, 5.0),
        objective="mean-r",
    )
    assert first.tied_ordinals == (0, 1)
    assert first.selected_ordinal == 0
    assert second.tied_ordinals == (1, 2)
    assert second.selected_ordinal == 1
    assert first.selected.thickness_nm == second.selected.thickness_nm == 105.0


def test_no_zero_offset_still_reports_nominal_scores_separately() -> None:
    ranking = rank_thickness_candidates(
        fixture_request(),
        layer_index=0,
        offset_nm=(-10.0, -5.0, 5.0, 10.0),
        objective="mean-r",
    )
    assert 0.0 not in [candidate.offset_nm for candidate in ranking.candidates]
    assert all(candidate.delta_mean_reflectance != 0.0 for candidate in ranking.candidates)
    assert ranking.nominal.sample_count == 20
    assert ranking.tied_ordinals == (2,)


def test_near_tie_chain_uses_one_global_comparison(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base = 0.1
    rows = [
        row(
            offset_index=index,
            offset_nm=float(index),
            thickness_nm=100.0 + index,
            nominal_reflectance=0.5,
            perturbed_reflectance=base + delta,
        )
        for index, delta in enumerate(
            (0.0, 0.5 * TIE_ABSOLUTE_TOLERANCE, 1.2 * TIE_ABSOLUTE_TOLERANCE)
        )
    ]
    study = fake_study(rows, (0.0, 1.0, 2.0))
    monkeypatch.setattr(ranking_module, "thickness_sensitivity", lambda *a, **k: study)
    ranking = rank_thickness_candidates(
        fixture_request(),
        layer_index=0,
        offset_nm=(0.0, 1.0, 2.0),
        objective="mean-r",
    )
    assert ranking.minimum_score == base
    assert ranking.tied_ordinals == (0, 1)
    assert ranking.selected_ordinal == 0


def test_first_worst_case_sample_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rows = [
        row(
            offset_index=0,
            offset_nm=0.0,
            thickness_nm=100.0,
            nominal_reflectance=value,
            perturbed_reflectance=value,
            wavelength_nm=wavelength,
        )
        for value, wavelength in ((0.2, 500.0), (0.3, 550.0), (0.3, 600.0))
    ]
    study = fake_study(rows, (0.0,))
    monkeypatch.setattr(ranking_module, "thickness_sensitivity", lambda *a, **k: study)
    ranking = rank_thickness_candidates(
        fixture_request(),
        layer_index=0,
        offset_nm=(0.0,),
        objective="max-r",
    )
    assert ranking.candidates[0].worst_case.sample_index == 1
    assert ranking.candidates[0].worst_case.wavelength_nm == 550.0
    assert ranking.nominal.worst_case.sample_index == 1


def test_ranking_does_not_call_the_solver_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0
    real_solver = sensitivity_module.sweep_indexed_thinfilm

    def counting_solver(*args: object, **kwargs: object) -> object:
        nonlocal calls
        calls += 1
        return real_solver(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(sensitivity_module, "sweep_indexed_thinfilm", counting_solver)
    rank_thickness_candidates(
        single_row_request(),
        layer_index=0,
        offset_nm=(-5.0, 0.0, 5.0),
        objective="max-r",
    )
    assert calls == 4


def test_one_shot_generator_offsets_are_consumed_once() -> None:
    ranking = rank_thickness_candidates(
        single_row_request(),
        layer_index=0,
        offset_nm=(float(value) for value in (-5, 0, 5)),
        objective="mean-r",
    )
    assert [candidate.offset_nm for candidate in ranking.candidates] == [-5.0, 0.0, 5.0]


@pytest.mark.parametrize("objective", ["min-r", "mean", "", "MEAN-R", None, b"mean-r"])
def test_invalid_objectives_are_rejected_before_any_solve(
    monkeypatch: pytest.MonkeyPatch,
    objective: object,
) -> None:
    def forbidden(*args: object, **kwargs: object) -> object:
        raise AssertionError("the solver must not run for an invalid objective")

    monkeypatch.setattr(sensitivity_module, "sweep_indexed_thinfilm", forbidden)
    with pytest.raises(OpticalValidationError):
        rank_thickness_candidates(
            fixture_request(),
            layer_index=0,
            offset_nm=(0.0,),
            objective=objective,  # type: ignore[arg-type]
        )


def test_invalid_final_offset_is_rejected_before_any_solve(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden(*args: object, **kwargs: object) -> object:
        raise AssertionError("the solver must not run for an invalid offset")

    monkeypatch.setattr(sensitivity_module, "sweep_indexed_thinfilm", forbidden)
    with pytest.raises(OpticalValidationError):
        rank_thickness_candidates(
            fixture_request(),
            layer_index=0,
            offset_nm=(5.0, -200.0),
            objective="mean-r",
        )


@pytest.mark.parametrize(
    "offset_nm",
    [(), {5.0, 0.0}, frozenset({5.0}), (True,), (math.nan,), (math.inf,)],
    ids=["empty", "set", "frozenset", "bool", "nan", "inf"],
)
def test_invalid_offset_containers_are_rejected(offset_nm: object) -> None:
    with pytest.raises(OpticalValidationError):
        rank_thickness_candidates(
            fixture_request(),
            layer_index=0,
            offset_nm=offset_nm,
            objective="mean-r",
        )


@pytest.mark.parametrize("layer_index", [-1, 1, True])
def test_invalid_layer_indices_are_rejected(layer_index: object) -> None:
    with pytest.raises(OpticalValidationError):
        rank_thickness_candidates(
            fixture_request(),
            layer_index=layer_index,  # type: ignore[arg-type]
            offset_nm=(0.0,),
            objective="mean-r",
        )


def test_invalid_request_type_is_rejected() -> None:
    with pytest.raises(OpticalValidationError):
        rank_thickness_candidates(
            object(),  # type: ignore[arg-type]
            layer_index=0,
            offset_nm=(0.0,),
            objective="mean-r",
        )


def test_existing_offset_bounds_are_reused() -> None:
    accepted = rank_thickness_candidates(
        single_row_request(),
        layer_index=0,
        offset_nm=tuple(float(value) for value in range(MAX_SENSITIVITY_OFFSETS)),
        objective="mean-r",
    )
    assert accepted.candidate_count == MAX_SENSITIVITY_OFFSETS
    with pytest.raises(OpticalValidationError):
        rank_thickness_candidates(
            single_row_request(),
            layer_index=0,
            offset_nm=tuple(float(value) for value in range(MAX_SENSITIVITY_OFFSETS + 1)),
            objective="mean-r",
        )


def test_existing_row_limit_is_reused(monkeypatch: pytest.MonkeyPatch) -> None:
    request = IndexedSweepInput(
        (450.0, 500.0, 550.0, 600.0),
        tuple(float(index * 10) for index in range(8)),
        "both",
        1.0,
        1.5,
        (IndexedSweepLayerInput(thickness_nm=100.0, n=1.5),),
    )
    assert request.row_count == 64

    def forbidden(*args: object, **kwargs: object) -> object:
        raise AssertionError("the solver must not run for an over-limit study")

    monkeypatch.setattr(sensitivity_module, "sweep_indexed_thinfilm", forbidden)
    with pytest.raises(OpticalValidationError, match="rows"):
        rank_thickness_candidates(
            request,
            layer_index=0,
            offset_nm=tuple(float(value) for value in range(64)),
            objective="mean-r",
        )


def test_request_is_not_modified() -> None:
    request = fixture_request()
    table = request.layers[0].index_table
    rank_thickness_candidates(
        request,
        layer_index=0,
        offset_nm=EXAMPLE_OFFSETS,
        objective="max-r",
    )
    assert request.layers[0].thickness_nm == 100.0
    assert request.layers[0].index_table is table


def test_payload_keeps_exact_unrounded_scores_and_serializes() -> None:
    ranking = rank_thickness_candidates(
        fixture_request(),
        layer_index=0,
        offset_nm=EXAMPLE_OFFSETS,
        objective="mean-r",
    )
    payload = ranking.to_dict()
    assert payload["candidate_count"] == 5
    assert payload["selected_ordinal"] == 3
    assert payload["selected_offset_nm"] == 5.0
    assert payload["selected_thickness_nm"] == 105.0
    assert payload["tie_tolerance"] == TIE_ABSOLUTE_TOLERANCE
    assert "spectral weighting" in str(payload["sampling_model"])
    candidates = payload["candidates"]
    assert isinstance(candidates, list)
    for item, candidate in zip(candidates, ranking.candidates, strict=True):
        assert isinstance(item, dict)
        assert item["mean_reflectance"] == candidate.mean_reflectance
        assert item["max_reflectance"] == candidate.max_reflectance
        assert item["delta_mean_reflectance"] == candidate.delta_mean_reflectance
        assert item["delta_max_reflectance"] == candidate.delta_max_reflectance
    text = json.dumps(payload, allow_nan=False)
    assert json.loads(text)["minimum_score"] == ranking.minimum_score


def test_inconsistent_study_rows_are_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    base = row(
        offset_index=0,
        offset_nm=0.0,
        thickness_nm=100.0,
        nominal_reflectance=0.5,
        perturbed_reflectance=0.4,
    )
    second = row(
        offset_index=1,
        offset_nm=1.0,
        thickness_nm=101.0,
        nominal_reflectance=0.5,
        perturbed_reflectance=0.4,
    )
    cases: list[tuple[SensitivityStudy, tuple[float, ...]]] = []

    empty = SensitivityStudy(
        layer_index=0,
        nominal_thickness_nm=100.0,
        offset_nm=(0.0,),
        nominal_row_count=1,
        rows=(),
        max_abs_reflectance_change=0.0,
        max_abs_reflectance_change_case=base,
    )
    cases.append((empty, (0.0,)))
    cases.append((fake_study([base], (0.0, 1.0)), (0.0, 1.0)))
    cases.append(
        (
            fake_study(
                [
                    base,
                    row(
                        offset_index=1,
                        offset_nm=1.0,
                        thickness_nm=101.0,
                        nominal_reflectance=0.4,
                        perturbed_reflectance=0.4,
                    ),
                ],
                (0.0, 1.0),
            ),
            (0.0, 1.0),
        )
    )
    cases.append(
        (
            fake_study(
                [
                    base,
                    row(
                        offset_index=0,
                        offset_nm=0.0,
                        thickness_nm=101.0,
                        nominal_reflectance=0.5,
                        perturbed_reflectance=0.4,
                    ),
                ],
                (0.0,),
            ),
            (0.0,),
        )
    )
    cases.append((fake_study([base, second], (0.0, 1.0, 2.0)), (0.0, 1.0, 2.0)))
    for index, (study, offsets) in enumerate(cases):
        monkeypatch.setattr(
            ranking_module,
            "thickness_sensitivity",
            lambda *a, _study=study, **k: _study,
        )
        try:
            rank_thickness_candidates(
                fixture_request(),
                layer_index=0,
                offset_nm=offsets,
                objective="mean-r",
            )
        except OpticalValidationError:
            continue
        raise AssertionError(f"case {index} did not raise")


def test_inconsistent_study_sample_counts_are_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rows = [
        row(
            offset_index=0,
            offset_nm=0.0,
            thickness_nm=100.0,
            nominal_reflectance=0.5,
            perturbed_reflectance=0.4,
        ),
        row(
            offset_index=1,
            offset_nm=1.0,
            thickness_nm=101.0,
            nominal_reflectance=0.5,
            perturbed_reflectance=0.4,
        ),
        row(
            offset_index=1,
            offset_nm=1.0,
            thickness_nm=101.0,
            nominal_reflectance=0.5,
            perturbed_reflectance=0.3,
        ),
    ]
    study = fake_study(rows, (0.0, 1.0))
    monkeypatch.setattr(ranking_module, "thickness_sensitivity", lambda *a, **k: study)
    with pytest.raises(OpticalValidationError, match="sample counts"):
        rank_thickness_candidates(
            fixture_request(),
            layer_index=0,
            offset_nm=(0.0, 1.0),
            objective="mean-r",
        )


def test_nonfinite_study_scores_are_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [
        row(
            offset_index=0,
            offset_nm=0.0,
            thickness_nm=100.0,
            nominal_reflectance=0.5,
            perturbed_reflectance=math.nan,
        )
    ]
    study = fake_study(rows, (0.0,))
    monkeypatch.setattr(ranking_module, "thickness_sensitivity", lambda *a, **k: study)
    with pytest.raises(OpticalValidationError, match="nonfinite"):
        rank_thickness_candidates(
            fixture_request(),
            layer_index=0,
            offset_nm=(0.0,),
            objective="mean-r",
        )


def test_450nm_coincidence_explains_the_max_r_tie() -> None:
    request = fixture_request()
    study = thickness_sensitivity(request, layer_index=0, offset_nm=EXAMPLE_OFFSETS)
    at_450 = [
        item
        for item in study.rows
        if item.wavelength_nm == 450.0 and item.angle_deg == 45.0 and item.polarization == "s"
    ]
    assert len(at_450) == 5
    for item in at_450:
        assert item.perturbed_reflectance == pytest.approx(EXAMPLE_MAX, abs=1e-12)
        assert item.nominal_reflectance == pytest.approx(EXAMPLE_MAX, abs=1e-12)
    table = request.layers[0].index_table
    assert table is not None
    assert table.value_at(450.0) == request.n_substrate
