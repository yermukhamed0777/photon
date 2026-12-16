"""Deterministic regression checks for the illustrative LCD benchmark."""

from __future__ import annotations

from pathlib import Path

import pytest

from photon import (
    equal_luminance_power_ratio,
    lcd_reference_stack,
    lcd_reference_stack_with_external_filter,
)
from photon.io.json_io import load_stack_file

PROJECT_ROOT = Path(__file__).resolve().parents[2]

EXPECTED_BASELINE = 0.071491437864
EXPECTED_FILTERED = 0.0571931502912


def test_illustrative_lcd_reference_benchmark() -> None:
    result = lcd_reference_stack().calculate_transmission()
    # The decimal reference is rounded to 12 decimal places; the unrounded
    # binary64 result is 0.07149143786400002.
    assert result.total_transmittance == pytest.approx(EXPECTED_BASELINE, rel=0, abs=1e-15)
    assert format(result.total_transmittance, ".12f") == "0.071491437864"
    assert len(result.stages) == 9
    assert result.stages[-1].cumulative_transmittance == result.total_transmittance
    assert result.total_transmittance == pytest.approx(0.071491437864, rel=1e-14)


def test_external_filter_comparison_regression() -> None:
    baseline = lcd_reference_stack()
    modified = lcd_reference_stack_with_external_filter(0.80)
    baseline_total = baseline.calculate_transmission().total_transmittance
    modified_total = modified.calculate_transmission().total_transmittance
    assert modified_total == pytest.approx(EXPECTED_FILTERED, rel=0, abs=1e-15)
    assert modified_total == pytest.approx(baseline_total * 0.80)
    assert format(modified_total, ".13f") == "0.0571931502912"

    comparison = baseline.compare(modified)
    assert comparison.added_layer_ids == ("external-filter",)
    assert comparison.removed_layer_ids == ()
    assert comparison.changed_layer_ids == ()
    assert comparison.relative_change == pytest.approx(-0.2)
    assert comparison.transmission_ratio == pytest.approx(0.8)

    power = equal_luminance_power_ratio(baseline_total, modified_total)
    assert power.power_ratio == pytest.approx(1.25)
    assert power.relative_change == pytest.approx(0.25)
    assert power.assumptions[-1].endswith("not total device electrical power.")


def test_json_examples_match_the_generated_presets() -> None:
    baseline_from_file = load_stack_file(PROJECT_ROOT / "data" / "examples" / "lcd_reference.json")
    filtered_from_file = load_stack_file(
        PROJECT_ROOT / "data" / "examples" / "lcd_external_filter.json"
    )
    assert baseline_from_file.calculate_transmission().total_transmittance == pytest.approx(
        lcd_reference_stack().calculate_transmission().total_transmittance
    )
    assert filtered_from_file.calculate_transmission().total_transmittance == pytest.approx(
        lcd_reference_stack_with_external_filter(0.80).calculate_transmission().total_transmittance
    )


def test_model_scope_is_part_of_the_reported_result() -> None:
    result = lcd_reference_stack().calculate_transmission()
    assert result.model == "single_pass_scalar"
    joined = " ".join(result.assumptions)
    assert "Coherent interference" in joined
    assert "Optional spectral data" in joined
    assert "product" in joined


def test_a_synthetic_filter_does_not_claim_a_medical_benefit() -> None:
    stack = lcd_reference_stack_with_external_filter(0.80)
    text = stack.to_json().lower()
    assert "medical" not in text
    assert "blue-light" not in text
    assert "power consumption" not in text
