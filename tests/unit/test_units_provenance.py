"""Tests for thickness units and provenance records."""

from __future__ import annotations

import math

import pytest

from photon import Provenance, Thickness, ValueBasis
from photon.core.exceptions import OpticalValidationError


@pytest.mark.parametrize(
    ("value", "unit", "expected_nm"),
    [
        (1.0, "nm", 1.0),
        (1.0, "um", 1000.0),
        (1.5, "mm", 1.5e6),
        (2.0, "cm", 2.0e7),
        (0.5, "m", 5.0e8),
    ],
)
def test_thickness_conversion(value: float, unit: str, expected_nm: float) -> None:
    thickness = Thickness(value, unit)
    assert thickness.to_nm() == pytest.approx(expected_nm)
    assert thickness.to_dict() == {"value": value, "unit": unit}


@pytest.mark.parametrize("value", [0, -1, math.nan, math.inf, True, "1"])
def test_thickness_rejects_invalid_value(value: object) -> None:
    with pytest.raises(OpticalValidationError):
        Thickness(value, "nm")  # type: ignore[arg-type]


@pytest.mark.parametrize("unit", ["", "µm", "μm", "NM", "inch", None, 1])
def test_thickness_rejects_unsupported_or_ambiguous_unit(unit: object) -> None:
    with pytest.raises(OpticalValidationError):
        Thickness(1.0, unit)  # type: ignore[arg-type]


def test_provenance_defaults_to_unknown() -> None:
    provenance = Provenance()
    assert provenance.basis is ValueBasis.UNKNOWN
    assert provenance.source_ids == ()
    assert dict(provenance.conditions) == {}
    assert provenance.notes is None
    assert provenance.to_dict() == {
        "basis": "unknown",
        "source_ids": [],
        "conditions": {},
        "notes": None,
    }


def test_provenance_preserves_metadata_and_makes_conditions_read_only() -> None:
    conditions = {"temperature": "298 K"}
    provenance = Provenance(
        basis=ValueBasis.PUBLISHED,
        source_ids=("source-a",),
        conditions=conditions,
        notes="Source conditions are recorded, not applied automatically.",
    )
    conditions["temperature"] = "999 K"
    assert provenance.conditions["temperature"] == "298 K"
    with pytest.raises(TypeError):
        provenance.conditions["temperature"] = "300 K"  # type: ignore[index]
    assert provenance.to_dict()["basis"] == "published"


@pytest.mark.parametrize("basis", ["measured", ValueBasis.SYNTHETIC, "unknown"])
def test_provenance_accepts_all_bases(basis: object) -> None:
    assert isinstance(Provenance(basis=basis).basis, ValueBasis)  # type: ignore[arg-type]


@pytest.mark.parametrize("basis", ["not-a-basis", 1, None])
def test_provenance_rejects_invalid_basis(basis: object) -> None:
    with pytest.raises(OpticalValidationError, match="basis must be one of"):
        Provenance(basis=basis)  # type: ignore[arg-type]


def test_provenance_rejects_invalid_notes_and_sources() -> None:
    with pytest.raises(OpticalValidationError):
        Provenance(notes=" ")
    with pytest.raises(OpticalValidationError):
        Provenance(source_ids=("",))
    with pytest.raises(OpticalValidationError):
        Provenance(conditions={"": "value"})
