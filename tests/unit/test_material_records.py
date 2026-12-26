"""Unit tests for immutable optical-material records and the JSON contract."""

from __future__ import annotations

import json
from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import Any

import pytest

from photon.core.exceptions import MaterialValidationError, SerializationError, SpectralRangeError
from photon.core.provenance import ValueBasis
from photon.io.material_record import (
    MATERIAL_KIND,
    SCHEMA_VERSION,
    load_material_file,
    material_from_dict,
    material_from_json,
    material_to_dict,
    material_to_json,
    save_material_file,
    strict_loads,
)
from photon.materials import WAVELENGTH_UNITS, OpticalMaterial, wavelength_to_nm


def make_material(**overrides: Any) -> OpticalMaterial:
    values: dict[str, Any] = {
        "material_id": "synthetic-film",
        "version_id": "v1",
        "wavelengths": [400.0, 500.0, 700.0],
        "indices": [1.5, 1.52, 1.55],
        "classification": "synthetic",
        "source_ids": ["synthetic-fixture-001"],
        "table_uncertainties": [0.001, None, 0.002],
        "source_url": "https://example.invalid/source",
        "doi": "10.1234/example",
        "temperature_k": 293.15,
        "conditions": {"environment": "air"},
        "uncertainty_metadata": {"coverage": "k=2"},
        "provenance_notes": "Synthetic test fixture, not measured data.",
        "display_name": "Synthetic film",
    }
    values.update(overrides)
    return OpticalMaterial(**values)


def test_material_identity_provenance_and_range() -> None:
    material = make_material()
    assert material.material_id == "synthetic-film"
    assert material.version_id == "v1"
    assert material.classification is ValueBasis.SYNTHETIC
    assert material.valid_range_nm == (400.0, 700.0)
    assert material.valid_range == (400.0, 700.0)
    assert material.table.provenance.basis is ValueBasis.SYNTHETIC
    assert material.table.provenance.source_ids == ("synthetic-fixture-001",)
    assert material.temperature_k == 293.15
    assert dict(material.conditions) == {"environment": "air"}
    assert dict(material.uncertainty_metadata) == {"coverage": "k=2"}


def test_exact_sample_and_deterministic_interpolation() -> None:
    material = make_material()
    exact = material.index_at(500.0)
    assert float(exact) == pytest.approx(1.52)
    assert exact.is_sample is True
    middle = material.index_at(450.0)
    assert float(middle) == pytest.approx(1.51)
    assert middle.is_interpolated is True
    assert material.index_at(450.0) == middle
    assert float(material.index_at(600.0)) == pytest.approx(1.535)


def test_explicit_units_and_no_extrapolation() -> None:
    material = make_material(wavelength_unit="um", wavelengths=[0.4, 0.5, 0.7])
    assert material.valid_range == (0.4, 0.7)
    assert material.valid_range_nm == (400.0, 700.0)
    assert float(material.index_at(0.5)) == pytest.approx(1.52)
    assert float(material.index_at(500.0, unit="nm")) == pytest.approx(1.52)
    with pytest.raises(SpectralRangeError):
        material.index_at(0.39)
    with pytest.raises(SpectralRangeError):
        material.index_at(0.71)
    with pytest.raises(MaterialValidationError):
        material.index_at(500.0, unit="cm")
    with pytest.raises(MaterialValidationError):
        make_material(wavelength_unit="cm")


def test_invalid_classification_and_source_metadata() -> None:
    for classification in ("unknown", "estimated", "bogus"):
        with pytest.raises(MaterialValidationError):
            make_material(classification=classification)
    with pytest.raises(MaterialValidationError):
        make_material(source_ids=[])
    with pytest.raises(MaterialValidationError):
        make_material(source_ids="one-string")
    with pytest.raises(MaterialValidationError):
        make_material(source_url="http://example.invalid/source")
    with pytest.raises(MaterialValidationError):
        make_material(doi="not-a-doi")
    with pytest.raises(MaterialValidationError):
        make_material(temperature_k=0.0)
    with pytest.raises(MaterialValidationError):
        make_material(conditions={"bad": 3})
    with pytest.raises(MaterialValidationError):
        make_material(material_id="  ")


def test_immutable_records_and_conditions() -> None:
    material = make_material()
    with pytest.raises(FrozenInstanceError):
        material.material_id = "changed"  # type: ignore[misc]
    with pytest.raises(TypeError):
        material.conditions["environment"] = "vacuum"  # type: ignore[index]
    with pytest.raises(TypeError):
        material.table.indices[0] = 9.0  # type: ignore[index]


def test_json_round_trip_preserves_declared_unit() -> None:
    material = make_material(wavelength_unit="um", wavelengths=[0.4, 0.5, 0.7])
    document = material_to_dict(material)
    assert document["schema_version"] == SCHEMA_VERSION
    assert document["kind"] == MATERIAL_KIND
    assert document["material"]["wavelength_unit"] == "um"
    restored = material_from_dict(document)
    assert material_to_dict(restored) == document
    assert material_to_dict(material_from_json(material_to_json(material))) == document


def test_file_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "material.json"
    material = make_material()
    save_material_file(material, path)
    assert path.read_text(encoding="utf-8").endswith("\n")
    assert load_material_file(path).to_dict() == material.to_dict()


def test_file_limits_and_missing_file(tmp_path: Path) -> None:
    with pytest.raises(SerializationError):
        load_material_file(tmp_path / "missing.json")
    with pytest.raises(SerializationError):
        load_material_file(tmp_path / "missing.json", max_bytes=0)
    path = tmp_path / "large.json"
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(SerializationError):
        load_material_file(path, max_bytes=1)


def base_dict() -> dict[str, Any]:
    return material_to_dict(make_material())


def test_json_contract_rejects_duplicate_keys() -> None:
    text = material_to_json(make_material())
    text = text.replace(
        '"material_id": "synthetic-film"',
        '"material_id": "synthetic-film", "material_id": "other"',
        1,
    )
    with pytest.raises(SerializationError, match="[Dd]uplicate JSON (object )?key"):
        material_from_json(text)


def test_json_contract_rejects_unknown_and_missing_fields() -> None:
    document = base_dict()
    document["material"]["unexpected"] = 1
    with pytest.raises(SerializationError, match="unknown field"):
        material_from_dict(document)
    document = base_dict()
    del document["material"]["indices"]
    with pytest.raises(SerializationError, match="required field is missing"):
        material_from_dict(document)


def test_json_contract_rejects_bad_schema_and_kind() -> None:
    document = base_dict()
    document["schema_version"] = "9.9"
    with pytest.raises(SerializationError, match="unsupported schema_version"):
        material_from_dict(document)
    document = base_dict()
    document["kind"] = "photon.other"
    with pytest.raises(SerializationError, match="unsupported kind"):
        material_from_dict(document)


def test_json_contract_rejects_invalid_samples() -> None:
    document = base_dict()
    document["material"]["wavelengths"] = [400.0, 300.0, 700.0]
    with pytest.raises(SerializationError, match="strictly increasing"):
        material_from_dict(document)
    document = base_dict()
    document["material"]["indices"] = [1.5, 1.52]
    with pytest.raises(SerializationError, match="differ in length"):
        material_from_dict(document)
    document = base_dict()
    document["material"]["uncertainties"] = [0.1]
    with pytest.raises(SerializationError, match="sample count"):
        material_from_dict(document)


def test_json_contract_rejects_invalid_metadata() -> None:
    document = base_dict()
    document["material"]["classification"] = "unknown"
    with pytest.raises(SerializationError, match="invalid"):
        material_from_dict(document)
    document = base_dict()
    document["material"]["wavelength_unit"] = "cm"
    with pytest.raises(SerializationError, match="wavelength_unit"):
        material_from_dict(document)
    document = base_dict()
    document["material"]["temperature_k"] = -1.0
    with pytest.raises(SerializationError, match="positive"):
        material_from_dict(document)
    text = material_to_json(make_material()).replace('"indices": [', '"indices": [NaN, ', 1)
    with pytest.raises(SerializationError):
        material_from_json(text)


def test_default_units_and_exports_are_stable() -> None:
    assert WAVELENGTH_UNITS == ("nm", "um")
    material = make_material()
    as_dict = material.to_dict()
    assert as_dict["uncertainties"] == [0.001, None, 0.002]
    assert as_dict["provenance_notes"] == "Synthetic test fixture, not measured data."
    assert json.loads(material_to_json(material)) == material_to_dict(material)


NON_FINITE_LITERALS = [
    "1e400",
    "-1e400",
    "1e999999999999",
    "NaN",
    "Infinity",
    "-Infinity",
]


@pytest.mark.parametrize("literal", NON_FINITE_LITERALS)
def test_strict_loads_rejects_non_finite_numeric_tokens(literal: str) -> None:
    with pytest.raises(SerializationError):
        strict_loads(f'{{"a": {literal}}}')


def test_strict_loads_rejects_duplicate_keys() -> None:
    with pytest.raises(SerializationError, match="[Dd]uplicate JSON"):
        strict_loads('{"a": 1, "a": 2}')


@pytest.mark.parametrize("literal", NON_FINITE_LITERALS)
def test_material_json_rejects_non_finite_numeric_tokens(literal: str) -> None:
    text = f'{{"schema_version": "1.0", "kind": "photon.optical_material", "material": {literal}}}'
    with pytest.raises(SerializationError):
        material_from_json(text)


@pytest.mark.parametrize("literal", NON_FINITE_LITERALS)
def test_load_material_file_rejects_non_finite_numeric_tokens(tmp_path: Path, literal: str) -> None:
    path = tmp_path / "material.json"
    path.write_text(
        f'{{"schema_version": "1.0", "kind": "photon.optical_material", "material": {literal}}}',
        encoding="utf-8",
    )
    with pytest.raises(SerializationError):
        load_material_file(path)


def test_oversized_integer_literal_is_rejected() -> None:
    document = base_dict()
    document["material"]["wavelengths"] = [int("9" * 400)]
    with pytest.raises(SerializationError, match="outside the finite binary64 range"):
        material_from_dict(document)


def test_micrometre_conversion_preserves_decimal_exact_knots() -> None:
    assert wavelength_to_nm(0.56, "um") == 560.0
    assert wavelength_to_nm(0.5876, "um") == 587.6
    mat = OpticalMaterial(
        material_id="um_exact",
        version_id="1",
        wavelength_unit="um",
        wavelengths=(0.56, 0.5876),
        indices=(1.50, 1.52),
        classification=ValueBasis.PUBLISHED,
        source_ids=("src-1",),
    )
    val = mat.index_at(560.0, unit="nm")
    assert not val.is_interpolated
    assert float(val) == 1.50


def test_wavelength_validation_and_error_wrapping() -> None:
    with pytest.raises(MaterialValidationError):
        OpticalMaterial(
            material_id="bad_container",
            version_id="1",
            wavelength_unit="nm",
            wavelengths={400.0, 500.0},  # type: ignore[arg-type]
            indices=(1.5, 1.6),
            classification=ValueBasis.PUBLISHED,
            source_ids=("src-1",),
        )
    with pytest.raises(MaterialValidationError):
        OpticalMaterial(
            material_id="bad_bool",
            version_id="1",
            wavelength_unit="nm",
            wavelengths=(True, 500.0),  # type: ignore[arg-type]
            indices=(1.5, 1.6),
            classification=ValueBasis.PUBLISHED,
            source_ids=("src-1",),
        )
    with pytest.raises(SerializationError):
        material_from_dict(
            {
                "schema_version": SCHEMA_VERSION,
                "kind": MATERIAL_KIND,
                "material": {
                    "material_id": "neg_wl",
                    "version_id": "1",
                    "wavelength_unit": "nm",
                    "wavelengths": [-500.0, 600.0],
                    "indices": [1.5, 1.6],
                    "classification": "published",
                    "source_ids": ["src-1"],
                },
            }
        )


def test_load_material_file_handles_huge_max_bytes_and_byte_limit(tmp_path: Path) -> None:
    mat = OpticalMaterial(
        material_id="byte_bound",
        version_id="1",
        wavelength_unit="nm",
        wavelengths=(500.0, 600.0),
        indices=(1.5, 1.6),
        classification=ValueBasis.PUBLISHED,
        source_ids=("src-1",),
    )
    p = tmp_path / "mat.json"
    save_material_file(mat, p)
    loaded = load_material_file(p, max_bytes=10**30)
    assert loaded.material_id == "byte_bound"
    # Multi-byte UTF-8 file larger in bytes than limit is rejected
    mb_path = tmp_path / "mb.json"
    mb_path.write_bytes(("\u00e9" * 50).encode("utf-8"))
    with pytest.raises(SerializationError, match="size limit"):
        load_material_file(mb_path, max_bytes=60)
