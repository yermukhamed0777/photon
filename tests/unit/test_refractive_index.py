"""Tests for immutable refractive-index tables."""

from __future__ import annotations

import math

import pytest

from photon import Provenance, RefractiveIndexTable, ValueBasis
from photon.core.exceptions import OpticalValidationError, SpectralRangeError


def make_table(
    *,
    wavelengths: tuple[float, ...] = (450.0, 550.0, 650.0),
    indices: tuple[float, ...] = (1.50, 1.46, 1.44),
    uncertainties: tuple[float | None, ...] | None = None,
    basis: ValueBasis = ValueBasis.SYNTHETIC,
    source_ids: tuple[str, ...] = ("synthetic:local-index-table",),
) -> RefractiveIndexTable:
    provenance = Provenance(
        basis=basis,
        source_ids=source_ids,
        conditions={
            "definition": "local synthetic linear index table for regression tests",
            "temperature_k": "293.15",
        },
        notes="Not measured data or a published material reference.",
    )
    return RefractiveIndexTable(
        wavelengths,
        indices,
        provenance,
        uncertainties=uncertainties,
    )


def test_synthetic_table_exact_and_interpolated_values() -> None:
    table = make_table()
    assert table.range_nm == (450.0, 650.0)
    for wavelength, expected in (
        (450.0, 1.50),
        (550.0, 1.46),
        (650.0, 1.44),
    ):
        value = table.value_at(wavelength)
        assert isinstance(value, float)
        assert value == expected
        assert value.value == expected
        assert value.is_sample is True
        assert value.is_interpolated is False
        assert value.wavelength_nm == wavelength

    at_500 = table.value_at(500.0)
    at_600 = table.value_at(600.0)
    assert at_500 == pytest.approx(1.48, abs=1e-12)
    assert at_600 == pytest.approx(1.45, abs=1e-12)
    assert at_500.is_sample is False
    assert at_500.is_interpolated is True
    assert at_600.is_interpolated is True


def test_endpoints_are_exact_and_outside_requests_are_not_clipped() -> None:
    table = make_table()
    assert table.value_at(450.0) == 1.50
    assert table.value_at(650.0) == 1.44
    with pytest.raises(SpectralRangeError):
        table.value_at(449.999)
    with pytest.raises(SpectralRangeError):
        table.value_at(650.001)
    with pytest.raises(SpectralRangeError):
        table.value_at(700.0)


@pytest.mark.parametrize("query", [math.nan, math.inf, -math.inf, 0.0, -1.0, True, 1 + 2j])
def test_invalid_queries_are_validation_errors(query: object) -> None:
    table = make_table()
    with pytest.raises(OpticalValidationError):
        table.value_at(query)  # type: ignore[arg-type]


def test_caller_mutation_does_not_change_table() -> None:
    wavelengths = [450.0, 550.0, 650.0]
    indices = [1.50, 1.46, 1.44]
    uncertainties = [0.01, None, 0.02]
    provenance = make_table().provenance
    table = RefractiveIndexTable(
        wavelengths,
        indices,
        provenance,
        uncertainties=uncertainties,
    )
    original = table.to_dict()
    wavelengths[0] = 999.0
    wavelengths.append(1000.0)
    indices[0] = 9.0
    uncertainties[0] = 9.0
    assert table.to_dict() == original
    assert table.wavelengths_nm == (450.0, 550.0, 650.0)
    assert table.indices == (1.50, 1.46, 1.44)
    assert table.uncertainties == (0.01, None, 0.02)


def test_provenance_is_preserved_and_required_to_be_numeric() -> None:
    table = make_table()
    assert table.provenance.basis is ValueBasis.SYNTHETIC
    assert table.provenance.source_ids == ("synthetic:local-index-table",)
    assert dict(table.provenance.conditions)["temperature_k"] == "293.15"
    assert table.provenance.notes == "Not measured data or a published material reference."

    with pytest.raises(OpticalValidationError, match="basis"):
        make_table(basis=ValueBasis.UNKNOWN)
    with pytest.raises(OpticalValidationError, match="source_id"):
        make_table(source_ids=())
    with pytest.raises(OpticalValidationError, match="Provenance"):
        RefractiveIndexTable(
            [450.0, 550.0],
            [1.5, 1.46],
            object(),  # type: ignore[arg-type]
        )


def test_missing_uncertainty_is_distinct_from_zero() -> None:
    missing = make_table()
    zero = make_table(uncertainties=(0.0, 0.0, 0.0))
    partial = make_table(uncertainties=(None, 0.01, None))
    assert missing.uncertainties is None
    assert zero.uncertainties == (0.0, 0.0, 0.0)
    assert partial.uncertainties == (None, 0.01, None)
    assert missing.uncertainties != zero.uncertainties


@pytest.mark.parametrize(
    ("wavelengths", "indices"),
    [
        ((450.0,), (1.5,)),
        ((450.0, 550.0), (1.5,)),
        ((550.0, 450.0), (1.5, 1.4)),
        ((450.0, 450.0), (1.5, 1.4)),
        ((450.0, 550.0), (0.0, 1.4)),
        ((450.0, 550.0), (-1.0, 1.4)),
        ((450.0, 550.0), (math.nan, 1.4)),
        ((450.0, 550.0), (math.inf, 1.4)),
        ((450.0, 550.0), (True, 1.4)),
        ((450.0, 550.0), (1.4 + 1j, 1.4)),
        ({450.0, 550.0}, (1.5, 1.4)),
        ((450.0, 550.0), {1.5, 1.4}),
        ({"450": 1}, (1.5, 1.4)),
    ],
    ids=[
        "one-sample",
        "length-mismatch",
        "decreasing",
        "duplicate",
        "zero-index",
        "negative-index",
        "nan-index",
        "infinite-index",
        "bool-index",
        "complex-index",
        "unordered-wavelengths",
        "unordered-indices",
        "mapping-wavelengths",
    ],
)
def test_invalid_samples_are_rejected(
    wavelengths: object,
    indices: object,
) -> None:
    with pytest.raises(OpticalValidationError):
        RefractiveIndexTable(
            wavelengths,  # type: ignore[arg-type]
            indices,  # type: ignore[arg-type]
            make_table().provenance,
        )


@pytest.mark.parametrize(
    "uncertainties",
    [
        (0.01, 0.02),
        (0.01, -0.01, 0.02),
        (0.01, math.nan, 0.02),
        (0.01, math.inf, 0.02),
        (0.01, True, 0.02),
        (0.01, 1 + 2j, 0.02),
        {0.01, 0.02, 0.03},
    ],
    ids=[
        "length-mismatch",
        "negative",
        "nan",
        "infinite",
        "bool",
        "complex",
        "unordered",
    ],
)
def test_invalid_uncertainties_are_rejected(uncertainties: object) -> None:
    with pytest.raises(OpticalValidationError):
        make_table(uncertainties=uncertainties)  # type: ignore[arg-type]


def test_index_values_above_one_are_valid() -> None:
    table = make_table(
        wavelengths=(450.0, 550.0),
        indices=(1.50, 2.25),
    )
    assert table.value_at(450.0) == 1.50
    assert table.value_at(500.0) == pytest.approx(1.875, abs=1e-12)


def test_index_value_is_read_only() -> None:
    value = make_table().value_at(500.0)
    with pytest.raises(AttributeError):
        value.is_interpolated = False  # type: ignore[misc]
