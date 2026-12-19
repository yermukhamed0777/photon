"""Tests for comparing screening on original and nested refined grids."""

from __future__ import annotations

import math
from dataclasses import replace
from pathlib import Path

import pytest

import photon.ranking as ranking_module
from photon import compare_grid_sampling, screen_thickness_grid
from photon.core.exceptions import OpticalValidationError, SpectralRangeError
from photon.io import load_indexed_sweep_file
from photon.optics.sweep import MAX_ROWS

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FIXTURE = PROJECT_ROOT / "examples" / "fixtures" / "two_film_grid.json"
INDEXED_FIXTURE = PROJECT_ROOT / "examples" / "fixtures" / "indexed_sweep.json"
OFFSETS = (0.0, 30.0, 60.0)
REFINED_WAVELENGTHS = (450.0, 475.0, 500.0, 525.0, 550.0, 575.0, 600.0, 625.0, 650.0)
REFINED_ANGLES = (0.0, 15.0, 30.0, 45.0)


def fixture_request():
    return load_indexed_sweep_file(FIXTURE)


def comparison_kwargs(**overrides: object) -> dict[str, object]:
    values: dict[str, object] = {
        "layer_a": 0,
        "layer_b": 1,
        "offset_a_nm": OFFSETS,
        "offset_b_nm": OFFSETS,
        "objective": "mean-r",
        "mean_r_limit": 0.016,
        "peak_r_limit": 0.04,
        "refined_wavelength_nm": REFINED_WAVELENGTHS,
        "refined_angle_deg": REFINED_ANGLES,
    }
    values.update(overrides)
    return values


def refined_request(request):
    return replace(
        request,
        wavelength_nm=REFINED_WAVELENGTHS,
        angle_deg=REFINED_ANGLES,
    )


@pytest.mark.parametrize("objective", ["mean-r", "max-r"])
def test_reference_comparison_matches_two_standalone_screens(objective: str) -> None:
    request = fixture_request()
    result = compare_grid_sampling(
        request,
        **comparison_kwargs(objective=objective),
    )
    assert result.original_sample_count == 12
    assert result.refined_sample_count == 72
    assert result.candidate_count == 9
    assert result.original.qualifying_ordinals == (4, 5, 7)
    assert result.refined.qualifying_ordinals == (4, 5)
    assert result.original.tied_ordinals == (4,)
    assert result.refined.tied_ordinals == (4,)
    assert result.original.selected_ordinal == 4
    assert result.refined.selected_ordinal == 4
    assert result.newly_qualifying_ordinals == ()
    assert result.newly_disqualified_ordinals == (7,)

    standalone_original = screen_thickness_grid(
        request,
        layer_a=0,
        layer_b=1,
        offset_a_nm=OFFSETS,
        offset_b_nm=OFFSETS,
        objective=objective,
        mean_r_limit=0.016,
        peak_r_limit=0.04,
    )
    standalone_refined = screen_thickness_grid(
        refined_request(request),
        layer_a=0,
        layer_b=1,
        offset_a_nm=OFFSETS,
        offset_b_nm=OFFSETS,
        objective=objective,
        mean_r_limit=0.016,
        peak_r_limit=0.04,
    )
    assert result.original == standalone_original
    assert result.refined == standalone_refined
    assert result.candidates[7].original_mean_reflectance == pytest.approx(
        0.015218544057017287,
        abs=1e-12,
        rel=0,
    )
    assert result.candidates[7].original_max_reflectance == pytest.approx(
        0.030658875568697046,
        abs=1e-12,
        rel=0,
    )
    assert result.candidates[7].refined_mean_reflectance == pytest.approx(
        0.01620062156863942,
        abs=1e-12,
        rel=0,
    )
    assert result.candidates[7].refined_max_reflectance == pytest.approx(
        0.03962302527652769,
        abs=1e-12,
        rel=0,
    )
    ordinal_seven = result.candidates[7]
    assert ordinal_seven.original_failed_criteria == ()
    assert ordinal_seven.refined_failed_criteria == ("mean-r",)
    assert ordinal_seven.original_qualifies is True
    assert ordinal_seven.refined_qualifies is False
    assert ordinal_seven.delta_mean_reflectance == pytest.approx(
        ordinal_seven.refined_mean_reflectance - ordinal_seven.original_mean_reflectance,
        abs=0.0,
    )
    assert all(candidate.delta_max_reflectance >= -1e-12 for candidate in result.candidates)


@pytest.mark.parametrize("objective", ["mean-r", "max-r"])
def test_gains_and_losses_are_reported_separately(objective: str) -> None:
    result = compare_grid_sampling(
        fixture_request(),
        **comparison_kwargs(
            objective=objective,
            mean_r_limit=0.012,
            peak_r_limit=0.06,
        ),
    )
    assert result.original.qualifying_ordinals == (4, 5)
    assert result.refined.qualifying_ordinals == (3, 4, 5, 8)
    assert result.newly_qualifying_ordinals == (3, 8)
    assert result.newly_disqualified_ordinals == ()


def test_no_qualifying_design_preserves_null_winners() -> None:
    result = compare_grid_sampling(
        fixture_request(),
        **comparison_kwargs(mean_r_limit=0.005, peak_r_limit=0.02),
    )
    assert result.original.qualifying_ordinals == ()
    assert result.refined.qualifying_ordinals == ()
    assert result.original.selected_ordinal is None
    assert result.refined.selected_ordinal is None
    assert result.original.tied_ordinals == ()
    assert result.refined.tied_ordinals == ()
    assert result.newly_qualifying_ordinals == ()
    assert result.newly_disqualified_ordinals == ()
    assert result.to_dict()["refined"]["selected_thickness_a_nm"] is None


def test_repeated_candidate_offsets_stay_aligned_by_ordinal() -> None:
    offsets_a = (0.0, 30.0, 0.0, 30.0)
    offsets_b = (30.0, 0.0)
    request = fixture_request()
    result = compare_grid_sampling(
        request,
        **comparison_kwargs(offset_a_nm=offsets_a, offset_b_nm=offsets_b),
    )
    assert result.candidate_count == 8
    assert [candidate.ordinal for candidate in result.candidates] == list(range(8))
    assert result.candidates[2].thickness_a_nm == result.candidates[6].thickness_a_nm
    assert result.candidates[2].thickness_b_nm == result.candidates[6].thickness_b_nm
    standalone_original = screen_thickness_grid(
        request,
        layer_a=0,
        layer_b=1,
        offset_a_nm=offsets_a,
        offset_b_nm=offsets_b,
        objective="mean-r",
        mean_r_limit=0.016,
        peak_r_limit=0.04,
    )
    standalone_refined = screen_thickness_grid(
        refined_request(request),
        layer_a=0,
        layer_b=1,
        offset_a_nm=offsets_a,
        offset_b_nm=offsets_b,
        objective="mean-r",
        mean_r_limit=0.016,
        peak_r_limit=0.04,
    )
    assert result.original == standalone_original
    assert result.refined == standalone_refined


def test_changed_winners_and_gain_loss_are_preserved(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = fixture_request()
    kwargs = comparison_kwargs()
    original = screen_thickness_grid(
        request,
        layer_a=0,
        layer_b=1,
        offset_a_nm=OFFSETS,
        offset_b_nm=OFFSETS,
        objective="mean-r",
        mean_r_limit=0.016,
        peak_r_limit=0.04,
    )
    refined = screen_thickness_grid(
        refined_request(request),
        layer_a=0,
        layer_b=1,
        offset_a_nm=OFFSETS,
        offset_b_nm=OFFSETS,
        objective="mean-r",
        mean_r_limit=0.016,
        peak_r_limit=0.04,
    )
    controlled_original = replace(
        original,
        qualifying_ordinals=(0,),
        tied_ordinals=(0,),
        selected_ordinal=0,
    )
    controlled_refined = replace(
        refined,
        qualifying_ordinals=(1,),
        tied_ordinals=(1,),
        selected_ordinal=1,
    )
    returned = iter((controlled_original, controlled_refined))
    calls = 0

    def fake_screen(*args: object, **call_kwargs: object):
        nonlocal calls
        calls += 1
        return next(returned)

    monkeypatch.setattr(ranking_module, "screen_thickness_grid", fake_screen)
    result = compare_grid_sampling(request, **kwargs)
    assert calls == 2
    assert result.original.selected_ordinal == 0
    assert result.refined.selected_ordinal == 1
    assert result.newly_qualifying_ordinals == (1,)
    assert result.newly_disqualified_ordinals == (0,)


def test_valid_comparison_uses_exactly_two_screen_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_screen = ranking_module.screen_thickness_grid
    calls = 0

    def spy(*args: object, **kwargs: object):
        nonlocal calls
        calls += 1
        return real_screen(*args, **kwargs)

    monkeypatch.setattr(ranking_module, "screen_thickness_grid", spy)
    result = compare_grid_sampling(fixture_request(), **comparison_kwargs())
    assert calls == 2
    assert result.candidate_count == 9


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        (
            {"refined_wavelength_nm": (450.0, 500.0, 650.0)},
            "retain every original sample",
        ),
        (
            {"refined_wavelength_nm": (400.0, 450.0, 500.0, 550.0, 650.0)},
            "retain both original endpoints",
        ),
        (
            {
                "refined_wavelength_nm": (450.0, 550.0, 650.0),
                "refined_angle_deg": (0.0, 45.0),
            },
            "add at least one sample",
        ),
        (
            {"refined_wavelength_nm": (450.0, 450.0, 550.0, 650.0)},
            "strictly increasing",
        ),
        (
            {"refined_angle_deg": (0.0, 30.0, 15.0, 45.0)},
            "strictly increasing",
        ),
        (
            {"refined_angle_deg": (0.0, 15.0, 30.0, 45.0, math.nan)},
            "finite",
        ),
    ],
    ids=[
        "missing-original-point",
        "expanded-domain",
        "no-added-point",
        "duplicate-refined-point",
        "unordered-refined-axis",
        "invalid-last-value",
    ],
)
def test_invalid_refined_axes_make_zero_screen_calls(
    monkeypatch: pytest.MonkeyPatch,
    overrides: dict[str, object],
    message: str,
) -> None:
    calls = 0

    def forbidden(*args: object, **kwargs: object) -> object:
        nonlocal calls
        calls += 1
        raise AssertionError("screen must not run for invalid refined axes")

    monkeypatch.setattr(ranking_module, "screen_thickness_grid", forbidden)
    with pytest.raises(OpticalValidationError, match=message):
        compare_grid_sampling(
            fixture_request(),
            **comparison_kwargs(**overrides),
        )
    assert calls == 0


def test_original_duplicate_or_unordered_axes_rejected_before_screen(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0

    def forbidden(*args: object, **kwargs: object) -> object:
        nonlocal calls
        calls += 1
        raise AssertionError("screen must not run for invalid original axes")

    monkeypatch.setattr(ranking_module, "screen_thickness_grid", forbidden)
    for axis in ((450.0, 450.0, 650.0), (450.0, 650.0, 550.0)):
        with pytest.raises(OpticalValidationError, match="strictly increasing"):
            compare_grid_sampling(
                replace(fixture_request(), wavelength_nm=axis),
                **comparison_kwargs(),
            )
    assert calls == 0


def test_excess_combined_work_makes_zero_screen_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0

    def forbidden(*args: object, **kwargs: object) -> object:
        nonlocal calls
        calls += 1
        raise AssertionError("screen must not run for excessive work")

    monkeypatch.setattr(ranking_module, "screen_thickness_grid", forbidden)
    with pytest.raises(OpticalValidationError, match="rows"):
        compare_grid_sampling(
            fixture_request(),
            **comparison_kwargs(
                offset_a_nm=tuple(float(index) for index in range(64)),
                offset_b_nm=(0.0,),
            ),
        )
    assert calls == 0


def test_pair_limit_is_retained(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = 0

    def forbidden(*args: object, **kwargs: object) -> object:
        nonlocal calls
        calls += 1
        raise AssertionError("screen must not run for excessive pairs")

    monkeypatch.setattr(ranking_module, "screen_thickness_grid", forbidden)
    with pytest.raises(OpticalValidationError, match="at most 64"):
        compare_grid_sampling(
            fixture_request(),
            **comparison_kwargs(
                offset_a_nm=tuple(range(8)),
                offset_b_nm=tuple(range(9)),
            ),
        )
    assert calls == 0


def test_index_table_domain_is_preflighted_before_screen(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base_request = fixture_request()
    tabulated_layer = load_indexed_sweep_file(INDEXED_FIXTURE).layers[0]
    table_request = replace(
        base_request,
        wavelength_nm=(440.0, 550.0, 660.0),
        angle_deg=(0.0, 45.0),
        layers=(base_request.layers[0], tabulated_layer),
    )
    calls = 0

    def forbidden(*args: object, **kwargs: object) -> object:
        nonlocal calls
        calls += 1
        raise AssertionError("screen must not run before table-domain preflight")

    monkeypatch.setattr(ranking_module, "screen_thickness_grid", forbidden)
    with pytest.raises(SpectralRangeError):
        compare_grid_sampling(
            table_request,
            **comparison_kwargs(
                offset_a_nm=(0.0,),
                offset_b_nm=(0.0,),
                refined_wavelength_nm=(
                    440.0,
                    500.0,
                    550.0,
                    600.0,
                    660.0,
                ),
                refined_angle_deg=(0.0, 15.0, 30.0, 45.0),
            ),
        )
    assert calls == 0


def test_refined_iterable_is_bounded_before_materialization(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    consumed = 0

    def huge_axis():
        nonlocal consumed
        for index in range(MAX_ROWS + 100):
            consumed += 1
            yield 450.0 + index

    calls = 0

    def forbidden(*args: object, **kwargs: object) -> object:
        nonlocal calls
        calls += 1
        raise AssertionError("screen must not run for oversized refined axis")

    monkeypatch.setattr(ranking_module, "screen_thickness_grid", forbidden)
    with pytest.raises(OpticalValidationError):
        compare_grid_sampling(
            fixture_request(),
            **comparison_kwargs(refined_wavelength_nm=huge_axis()),
        )
    assert consumed <= MAX_ROWS + 1
    assert calls == 0
