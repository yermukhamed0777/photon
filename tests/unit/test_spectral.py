"""Tests for validated spectral transmission data."""

from __future__ import annotations

import math

import numpy as np
import pytest

from photon.core.exceptions import SpectralRangeError, SpectralValidationError
from photon.optics.spectral import OutOfRangeBehavior, SpectralTransmission


def base_spectrum() -> SpectralTransmission:
    return SpectralTransmission([400, 500, 600], [0.1, 0.5, 0.9])


def test_exact_samples_and_piecewise_linear_interpolation() -> None:
    spectrum = base_spectrum()
    assert spectrum.value_at(400) == pytest.approx(0.1)
    assert spectrum.value_at(450) == pytest.approx(0.3)
    assert spectrum.value_at(500) == pytest.approx(0.5)
    assert spectrum.value_at(550) == pytest.approx(0.7)
    assert spectrum.value_at(600) == pytest.approx(0.9)
    assert spectrum.range_nm == (400.0, 600.0)


def test_interpolate_returns_array_for_multiple_queries() -> None:
    result = base_spectrum().interpolate([450, 475, 600])
    assert result == pytest.approx(np.array([0.3, 0.4, 0.9]))


def test_empty_query_returns_empty_array() -> None:
    result = base_spectrum().interpolate([])
    assert result.shape == (0,)


@pytest.mark.parametrize("wavelength", [399.9, 600.1, -10, 1000])
def test_out_of_range_raises_by_default(wavelength: float) -> None:
    with pytest.raises(SpectralRangeError, match="Extrapolation is not performed"):
        base_spectrum().value_at(wavelength)
    with pytest.raises(SpectralRangeError):
        base_spectrum().interpolate([450, wavelength])


def test_out_of_range_nan_is_explicit_and_only_marks_outside_queries() -> None:
    result = base_spectrum().interpolate([350, 450, 650], out_of_range="nan")
    assert math.isnan(result[0])
    assert result[1] == pytest.approx(0.3)
    assert math.isnan(result[2])
    assert math.isnan(base_spectrum().value_at(650, out_of_range="nan"))


def test_out_of_range_accepts_enum_value() -> None:
    assert math.isnan(base_spectrum().value_at(700, out_of_range=OutOfRangeBehavior.NAN))


def test_invalid_out_of_range_policy_is_rejected() -> None:
    with pytest.raises(SpectralValidationError):
        base_spectrum().value_at(450, out_of_range="clip")


@pytest.mark.parametrize("bad", [math.nan, math.inf, "450", 450.0])
def test_query_validation_rejects_nonfinite_or_non_sequence(bad: object) -> None:
    with pytest.raises(SpectralValidationError):
        base_spectrum().interpolate(bad)  # type: ignore[arg-type]
    if isinstance(bad, str):
        with pytest.raises(SpectralValidationError):
            base_spectrum().value_at(450, out_of_range=bad)  # type: ignore[arg-type]


def test_multidimensional_query_rejected() -> None:
    with pytest.raises(SpectralValidationError):
        base_spectrum().interpolate([[450, 550]])


@pytest.mark.parametrize(
    ("wavelengths", "values"),
    [
        ([400], [0.5]),
        ([400, 400], [0.2, 0.3]),
        ([500, 400], [0.2, 0.3]),
        ([0, 400], [0.2, 0.3]),
        ([-1, 400], [0.2, 0.3]),
        ([400, math.nan], [0.2, 0.3]),
        ([400, 500], [0.2]),
        ([400, 500], [0.2, 1.1]),
        ([400, 500], [-0.1, 0.2]),
        ([400, 500], [0.2, math.inf]),
        ([[400, 500]], [0.2, 0.3]),
        ("not-a-sequence", [0.2, 0.3]),
        ([400, 500], [0.2, "0.3"]),
        ([400, 500], [True, False]),
    ],
)
def test_spectral_validation_rejects_invalid_datasets(wavelengths: object, values: object) -> None:
    with pytest.raises(SpectralValidationError):
        SpectralTransmission(wavelengths, values)  # type: ignore[arg-type]


def test_spectral_validation_rejects_string_arrays() -> None:
    with pytest.raises(SpectralValidationError):
        SpectralTransmission("400,500", "0.2,0.3")


def test_spectral_arrays_are_copied_and_read_only() -> None:
    wavelengths = np.array([400.0, 500.0])
    values = np.array([0.2, 0.8])
    spectrum = SpectralTransmission(wavelengths, values)
    wavelengths[0] = 1.0
    values[0] = 1.0
    assert spectrum.wavelengths_nm.tolist() == [400.0, 500.0]
    assert spectrum.transmittance.tolist() == [0.2, 0.8]
    with pytest.raises(ValueError):
        spectrum.wavelengths_nm[0] = 300.0
    with pytest.raises(ValueError):
        spectrum.transmittance[0] = 0.0


def test_spectral_equality_is_value_based() -> None:
    assert base_spectrum() == SpectralTransmission([400, 500, 600], [0.1, 0.5, 0.9])
    assert base_spectrum() != SpectralTransmission([400, 500, 600], [0.1, 0.5, 0.8])
    assert base_spectrum() != ["not", "a", "spectrum"]
    assert hash(base_spectrum()) == hash(SpectralTransmission([400, 500, 600], [0.1, 0.5, 0.9]))


def test_negative_zero_transmittance_is_normalized_for_equality_and_hash() -> None:
    positive_zero = SpectralTransmission([400, 500], [0.0, 0.5])
    negative_zero = SpectralTransmission([400, 500], [-0.0, 0.5])
    assert positive_zero == negative_zero
    assert hash(positive_zero) == hash(negative_zero)
    assert not bool(np.signbit(negative_zero.transmittance[0]))


def test_spectral_to_dict_uses_plain_lists() -> None:
    payload = SpectralTransmission([400, 500], [0.2, 0.8]).to_dict()
    assert payload == {
        "wavelengths_nm": [400.0, 500.0],
        "transmittance": [0.2, 0.8],
    }


def test_multiply_on_merged_breakpoints() -> None:
    first = base_spectrum()
    second = SpectralTransmission([400, 450, 550, 600], [0.2, 0.4, 0.6, 0.8])
    product = first.multiply(second)
    assert product.wavelengths_nm.tolist() == [400, 450, 500, 550, 600]
    assert product.transmittance.tolist() == pytest.approx([0.02, 0.12, 0.25, 0.42, 0.72])


def test_multiply_on_partial_overlap_uses_only_shared_range() -> None:
    first = base_spectrum()
    second = SpectralTransmission([500, 550, 600, 700], [0.5, 0.6, 0.8, 1.0])
    product = first.multiply(second)
    assert product.range_nm == (500.0, 600.0)
    assert product.wavelengths_nm.tolist() == [500, 550, 600]
    assert product.transmittance.tolist() == pytest.approx([0.25, 0.42, 0.72])


def test_multiply_disjoint_ranges_is_rejected() -> None:
    with pytest.raises(SpectralRangeError, match="do not overlap"):
        base_spectrum().multiply(SpectralTransmission([700, 800], [0.5, 0.5]))


def test_multiply_at_one_touching_point_is_insufficient() -> None:
    with pytest.raises(SpectralRangeError, match="fewer than two"):
        base_spectrum().multiply(SpectralTransmission([600, 700], [0.5, 0.5]))


def test_multiply_rejects_non_spectrum() -> None:
    with pytest.raises(SpectralValidationError):
        base_spectrum().multiply("not-a-spectrum")  # type: ignore[arg-type]
