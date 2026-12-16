"""Tests for the simplified equal-luminance drive-power model."""

from __future__ import annotations

import math

import pytest

from photon import equal_luminance_power_ratio, linear_luminance
from photon.core.exceptions import ModelInputError, OpticalValidationError


def test_linear_luminance_equation() -> None:
    assert linear_luminance(2.0, 3.0, 0.5) == pytest.approx(3.0)
    assert linear_luminance(2.0, 0.0, 0.5) == 0.0
    assert linear_luminance(2.0, 3.0, 0.0) == 0.0


@pytest.mark.parametrize("scale", [0.0, -1.0, math.nan, math.inf, True, "2"])
def test_linear_luminance_rejects_invalid_scale(scale: object) -> None:
    with pytest.raises((OpticalValidationError, ModelInputError)):
        linear_luminance(scale, 1.0, 0.5)  # type: ignore[arg-type]


@pytest.mark.parametrize("power", [-1.0, math.nan, math.inf, "1", True])
def test_linear_luminance_rejects_invalid_power(power: object) -> None:
    with pytest.raises((OpticalValidationError, ModelInputError)):
        linear_luminance(1.0, power, 0.5)  # type: ignore[arg-type]


@pytest.mark.parametrize("transmittance", [-0.1, 1.1, math.nan, "0.5"])
def test_linear_luminance_rejects_invalid_transmittance(transmittance: object) -> None:
    with pytest.raises(OpticalValidationError):
        linear_luminance(1.0, 1.0, transmittance)  # type: ignore[arg-type]


def test_linear_luminance_rejects_overflow() -> None:
    with pytest.raises(ModelInputError, match="finite"):
        linear_luminance(1e308, 1e308, 1.0)


def test_equal_luminance_ratio_for_080_filter() -> None:
    result = equal_luminance_power_ratio(0.071491437864, 0.0571931502912)
    assert result.power_ratio == pytest.approx(1.25)
    assert result.relative_change == pytest.approx(0.25)
    assert result.baseline_transmittance == 0.071491437864
    assert result.modified_transmittance == 0.0571931502912


def test_equal_luminance_ratio_identity_and_lower_power_direction() -> None:
    assert equal_luminance_power_ratio(0.4, 0.4).power_ratio == pytest.approx(1.0)
    assert equal_luminance_power_ratio(0.4, 0.8).power_ratio == pytest.approx(0.5)
    assert equal_luminance_power_ratio(0.4, 0.8).relative_change == pytest.approx(-0.5)


@pytest.mark.parametrize(("baseline", "modified"), [(0.0, 0.5), (0.5, 0.0), (0.0, 0.0)])
def test_equal_luminance_ratio_excludes_zero_transmittance_domain(
    baseline: float, modified: float
) -> None:
    with pytest.raises(ModelInputError, match="positive transmittance"):
        equal_luminance_power_ratio(baseline, modified)


@pytest.mark.parametrize(("baseline", "modified"), [(-0.1, 0.5), (0.5, 1.1), (math.nan, 0.5)])
def test_equal_luminance_ratio_rejects_invalid_fractions(baseline: float, modified: float) -> None:
    with pytest.raises(OpticalValidationError):
        equal_luminance_power_ratio(baseline, modified)


def test_equal_luminance_result_serialization_records_assumptions() -> None:
    payload = equal_luminance_power_ratio(0.8, 0.4).to_dict()
    assert payload["power_ratio"] == pytest.approx(2.0)
    assert payload["relative_change"] == pytest.approx(1.0)
    assumptions = payload["assumptions"]
    assert isinstance(assumptions, list)
    assert any("not total device electrical power" in item for item in assumptions)
