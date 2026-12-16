"""Tests for material-property provenance and the in-memory registry."""

from __future__ import annotations

import math

import pytest

from photon import MaterialProperty, MaterialRecord, MaterialRegistry, ValueBasis
from photon.core.exceptions import MaterialValidationError, OpticalValidationError


@pytest.mark.parametrize(
    ("basis", "value", "source_ids"),
    [
        (ValueBasis.MEASURED, 1.0, ("lab-notebook-1",)),
        (ValueBasis.PUBLISHED, 1.1, ("publisher-1",)),
        (ValueBasis.SYNTHETIC, 1.2, ("synthetic-1",)),
        (ValueBasis.ESTIMATED, 1.3, ("model-1",)),
    ],
)
def test_known_property_requires_unit_basis_and_source(
    basis: ValueBasis,
    value: float,
    source_ids: tuple[str, ...],
) -> None:
    prop = MaterialProperty(
        name="refractive_index",
        value=value,
        unit="1",
        basis=basis,
        source_ids=source_ids,
        conditions={"temperature": "298 K"},
        wavelength_range_nm=(400, 700),
        uncertainty=0.02,
    )
    assert prop.value == value
    assert prop.unit == "1"
    assert prop.basis is basis
    assert prop.source_ids == source_ids
    assert dict(prop.conditions) == {"temperature": "298 K"}
    assert prop.wavelength_range_nm == (400.0, 700.0)
    assert prop.uncertainty == 0.02
    payload = prop.to_dict()
    assert payload["basis"] == basis.value
    assert payload["wavelength_range_nm"] == [400.0, 700.0]
    assert payload["source_ids"] == list(source_ids)


def test_unknown_property_has_no_value_and_no_numeric_uncertainty() -> None:
    prop = MaterialProperty(name="yield_strength", unit="MPa", basis=ValueBasis.UNKNOWN)
    assert prop.value is None
    assert prop.basis is ValueBasis.UNKNOWN
    assert prop.uncertainty is None
    assert prop.to_dict()["value"] is None


@pytest.mark.parametrize("basis", ["published", "estimated"])
def test_property_accepts_basis_strings(basis: str) -> None:
    prop = MaterialProperty(
        name="value",
        value=1.0,
        unit="1",
        basis=basis,  # type: ignore[arg-type]
        source_ids=("source-1",),
    )
    assert isinstance(prop.basis, ValueBasis)


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        (
            {
                "value": 1.0,
                "basis": ValueBasis.SYNTHETIC,
                "source_ids": ("s",),
            },
            "requires a non-empty unit",
        ),
        (
            {
                "value": 1.0,
                "unit": "1",
                "basis": ValueBasis.PUBLISHED,
            },
            "requires at least one source_id",
        ),
        ({"basis": ValueBasis.PUBLISHED, "unit": "1"}, "requires a numeric value"),
        ({"basis": ValueBasis.UNKNOWN, "value": 1.0, "unit": "1"}, "basis other than 'unknown'"),
        (
            {
                "value": 1.0,
                "unit": "1",
                "basis": ValueBasis.SYNTHETIC,
                "source_ids": ("s",),
                "uncertainty": -1.0,
            },
            "non-negative",
        ),
        (
            {
                "value": 1.0,
                "unit": "1",
                "basis": ValueBasis.SYNTHETIC,
                "source_ids": ("s",),
                "uncertainty": math.nan,
            },
            "finite",
        ),
    ],
)
def test_property_rejects_inconsistent_provenance(kwargs: dict[str, object], message: str) -> None:
    with pytest.raises(OpticalValidationError, match=message):
        MaterialProperty(name="property", **kwargs)  # type: ignore[arg-type]


def test_unknown_property_rejects_uncertainty() -> None:
    with pytest.raises(MaterialValidationError, match="unknown property"):
        MaterialProperty(name="x", uncertainty=0.1)


@pytest.mark.parametrize("value", [math.nan, math.inf, True, "1.0", None])
def test_numeric_property_rejects_nonfinite_or_wrong_types(value: object) -> None:
    kwargs: dict[str, object] = {
        "name": "x",
        "value": value,
        "unit": "1",
        "basis": ValueBasis.SYNTHETIC,
        "source_ids": ("s",),
    }
    if value is None:
        kwargs["basis"] = ValueBasis.SYNTHETIC
    with pytest.raises(OpticalValidationError):
        MaterialProperty(**kwargs)  # type: ignore[arg-type]


@pytest.mark.parametrize("basis", ["bad", 1, None])
def test_property_rejects_unknown_basis(basis: object) -> None:
    with pytest.raises(OpticalValidationError):
        MaterialProperty(name="x", basis=basis)  # type: ignore[arg-type]


@pytest.mark.parametrize("name", ["", "   ", None, 4])
def test_property_rejects_invalid_name(name: object) -> None:
    with pytest.raises(OpticalValidationError):
        MaterialProperty(name=name)  # type: ignore[arg-type]


@pytest.mark.parametrize("unit", ["", "   ", 4])
def test_property_rejects_invalid_unit_even_when_value_unknown(unit: object) -> None:
    with pytest.raises(MaterialValidationError):
        MaterialProperty(name="x", unit=unit)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "wavelength_range",
    [
        (400,),
        "400-700",
        (400, 700, 800),
        (0, 700),
        (700, 400),
        (400, math.inf),
        (math.nan, 700),
    ],
)
def test_property_rejects_invalid_wavelength_range(wavelength_range: object) -> None:
    with pytest.raises((MaterialValidationError, OpticalValidationError)):
        MaterialProperty(name="x", wavelength_range_nm=wavelength_range)  # type: ignore[arg-type]


def test_property_accepts_point_wavelength_range() -> None:
    prop = MaterialProperty(name="x", wavelength_range_nm=(532, 532))
    assert prop.wavelength_range_nm == (532.0, 532.0)


def test_property_conditions_are_read_only() -> None:
    prop = MaterialProperty(name="x", conditions={"temperature": "298 K"})
    with pytest.raises(TypeError):
        prop.conditions["temperature"] = "300 K"  # type: ignore[index]


def test_property_rejects_invalid_source_ids_and_conditions() -> None:
    with pytest.raises(OpticalValidationError):
        MaterialProperty(name="x", source_ids=("ok", ""))
    with pytest.raises(OpticalValidationError):
        MaterialProperty(name="x", conditions={"": "value"})


def test_material_record_and_property_lookup() -> None:
    first = MaterialProperty(
        name="refractive_index",
        value=1.5,
        unit="1",
        basis=ValueBasis.SYNTHETIC,
        source_ids=("fixture",),
    )
    second = MaterialProperty(name="refractive_index")
    record = MaterialRecord(
        material_id="demo-1",
        name="Demo material",
        properties=(first, second),
        description="Synthetic test record.",
    )
    assert record.properties == (first, second)
    assert record.properties_named("refractive_index") == (first, second)
    assert record.properties_named("missing") == ()
    payload = record.to_dict()
    assert payload["material_id"] == "demo-1"
    assert len(payload["properties"]) == 2


@pytest.mark.parametrize(
    "kwargs",
    [
        {"material_id": "", "name": "A"},
        {"material_id": "a", "name": " "},
        {"material_id": "a", "name": "A", "description": ""},
        {"material_id": "a", "name": "A", "properties": ("not-a-property",)},
    ],
)
def test_material_record_rejects_invalid_fields(kwargs: dict[str, object]) -> None:
    with pytest.raises(OpticalValidationError):
        MaterialRecord(**kwargs)  # type: ignore[arg-type]


def test_registry_add_get_contains_iterate_and_duplicate() -> None:
    first = MaterialRecord(material_id="a", name="A")
    second = MaterialRecord(material_id="b", name="B")
    registry = MaterialRegistry([first])
    registry.add(second)
    assert len(registry) == 2
    assert "a" in registry and "missing" not in registry
    assert registry.get("a") is first
    assert list(registry) == [first, second]
    assert registry.records == (first, second)
    with pytest.raises(MaterialValidationError, match="already registered"):
        registry.add(first)
    with pytest.raises(KeyError, match="Unknown material id"):
        registry.get("missing")


def test_registry_rejects_non_record() -> None:
    with pytest.raises(MaterialValidationError):
        MaterialRegistry(["not-a-record"])  # type: ignore[list-item]
