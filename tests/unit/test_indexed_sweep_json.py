"""Tests for versioned indexed-sweep JSON input and strict loading."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from photon import Provenance, RefractiveIndexTable, ValueBasis
from photon.core.exceptions import SerializationError, SpectralRangeError
from photon.io import (
    INDEXED_SWEEP_KIND,
    INDEXED_SWEEP_SCHEMA_VERSION,
    MAX_INDEXED_SWEEP_JSON_BYTES,
    IndexedSweepInput,
    IndexedSweepLayerInput,
    indexed_sweep_from_dict,
    indexed_sweep_from_json,
    indexed_sweep_to_dict,
    indexed_sweep_to_json,
    load_indexed_sweep_file,
)
from photon.optics.sweep import MAX_LAYERS, MAX_ROWS

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FIXTURE = PROJECT_ROOT / "examples" / "fixtures" / "indexed_sweep.json"


def base_payload() -> dict[str, object]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_fixture_round_trips_equally_and_serializes_deterministically() -> None:
    record = indexed_sweep_from_json(FIXTURE.read_text(encoding="utf-8"))
    serialized = indexed_sweep_to_json(record)
    assert serialized == indexed_sweep_to_json(record)
    assert indexed_sweep_from_json(serialized) == record
    assert indexed_sweep_to_dict(record) == record.to_dict()
    payload = record.to_dict()
    assert payload["schema_version"] == INDEXED_SWEEP_SCHEMA_VERSION
    assert payload["kind"] == INDEXED_SWEEP_KIND
    assert payload["layers"][0]["index_table"]["uncertainties"] is None


def test_mixed_duplicate_layers_unused_knots_and_uncertainties_round_trip() -> None:
    table = RefractiveIndexTable(
        (400.0, 450.0, 550.0, 650.0, 700.0),
        (1.70, 1.50, 1.46, 1.44, 1.40),
        Provenance(
            basis=ValueBasis.SYNTHETIC,
            source_ids=("synthetic:round-trip-table",),
            conditions={"definition": "local synthetic interpolation test table"},
            notes="Not measured data.",
        ),
        uncertainties=(None, 0.0, 0.01, None, 0.02),
    )
    layers = (
        IndexedSweepLayerInput(20.0, n=2.0),
        IndexedSweepLayerInput(70.0, index_table=table),
        IndexedSweepLayerInput(20.0, n=2.0),
        IndexedSweepLayerInput(70.0, index_table=table),
    )
    record = IndexedSweepInput(
        (500.0, 600.0),
        (0.0, 45.0),
        "both",
        1.0,
        1.5,
        layers,
    )
    serialized = indexed_sweep_to_json(record)
    reloaded = indexed_sweep_from_json(serialized)
    assert reloaded == record
    assert reloaded.layers == layers
    assert reloaded.layers[1].index_table is not None
    assert reloaded.layers[1].index_table.wavelengths_nm == (
        400.0,
        450.0,
        550.0,
        650.0,
        700.0,
    )
    assert reloaded.layers[1].index_table.uncertainties == (
        None,
        0.0,
        0.01,
        None,
        0.02,
    )
    assert dict(reloaded.layers[1].index_table.provenance.conditions) == {
        "definition": "local synthetic interpolation test table"
    }
    assert reloaded.layers[1].index_table.provenance.notes == "Not measured data."


def test_absent_zero_and_null_uncertainties_are_distinct() -> None:
    for value, expected in (
        ("absent", None),
        (None, None),
        ([0.0, 0.0, 0.0], (0.0, 0.0, 0.0)),
        ([None, 0.0, 0.01], (None, 0.0, 0.01)),
    ):
        payload = base_payload()
        table = payload["layers"][0]["index_table"]  # type: ignore[index]
        assert isinstance(table, dict)
        if value == "absent":
            del table["uncertainties"]
        else:
            table["uncertainties"] = value
        record = indexed_sweep_from_dict(payload)
        assert record.layers[0].index_table is not None
        assert record.layers[0].index_table.uncertainties == expected
        assert indexed_sweep_from_json(indexed_sweep_to_json(record)) == record


def test_required_provenance_fields_and_validation() -> None:
    for field in ("basis", "source_ids", "conditions", "notes"):
        payload = base_payload()
        provenance = payload["layers"][0]["index_table"]["provenance"]  # type: ignore[index]
        assert isinstance(provenance, dict)
        del provenance[field]
        with pytest.raises(SerializationError):
            indexed_sweep_from_dict(payload)

    payload = base_payload()
    provenance = payload["layers"][0]["index_table"]["provenance"]  # type: ignore[index]
    assert isinstance(provenance, dict)
    provenance["extra"] = "not allowed"
    with pytest.raises(SerializationError):
        indexed_sweep_from_dict(payload)

    payload = base_payload()
    provenance = payload["layers"][0]["index_table"]["provenance"]  # type: ignore[index]
    assert isinstance(provenance, dict)
    provenance["basis"] = "unknown"
    with pytest.raises(SerializationError):
        indexed_sweep_from_dict(payload)

    payload = base_payload()
    provenance = payload["layers"][0]["index_table"]["provenance"]  # type: ignore[index]
    assert isinstance(provenance, dict)
    provenance["source_ids"] = []
    with pytest.raises(SerializationError):
        indexed_sweep_from_dict(payload)


def test_layer_requires_exactly_one_index_source() -> None:
    payload = base_payload()
    layer = payload["layers"][0]  # type: ignore[index]
    assert isinstance(layer, dict)
    layer["n"] = 1.5
    with pytest.raises(SerializationError, match="exactly one"):
        indexed_sweep_from_dict(payload)

    payload = base_payload()
    layer = payload["layers"][0]  # type: ignore[index]
    assert isinstance(layer, dict)
    del layer["index_table"]
    with pytest.raises(SerializationError, match="exactly one"):
        indexed_sweep_from_dict(payload)


@pytest.mark.parametrize(
    "uncertainties",
    [
        [0.0],
        [-0.01, 0.0, 0.0],
        [True, 0.0, 0.0],
        ["0.1", 0.0, 0.0],
        {"value": 0.0},
    ],
    ids=["length", "negative", "bool", "string", "object"],
)
def test_invalid_uncertainties_are_rejected(uncertainties: object) -> None:
    payload = base_payload()
    table = payload["layers"][0]["index_table"]  # type: ignore[index]
    assert isinstance(table, dict)
    table["uncertainties"] = uncertainties
    with pytest.raises(SerializationError):
        indexed_sweep_from_dict(payload)


def test_schema_version_kind_fields_and_types() -> None:
    payload = base_payload()
    payload["schema_version"] = "2.0"
    with pytest.raises(SerializationError, match="schema version"):
        indexed_sweep_from_dict(payload)

    payload = base_payload()
    payload["kind"] = "photon.optical_stack"
    with pytest.raises(SerializationError, match="kind"):
        indexed_sweep_from_dict(payload)

    for field in ("layers", "wavelength_nm", "n_incident"):
        payload = base_payload()
        del payload[field]
        with pytest.raises(SerializationError):
            indexed_sweep_from_dict(payload)

    payload = base_payload()
    payload["path"] = "not allowed"
    with pytest.raises(SerializationError):
        indexed_sweep_from_dict(payload)

    payload = base_payload()
    payload["layers"][0]["thickness_nm"] = True  # type: ignore[index]
    with pytest.raises(SerializationError):
        indexed_sweep_from_dict(payload)

    payload = base_payload()
    payload["layers"] = [{"thickness_nm": 100.0, "n": True}]  # type: ignore[assignment]
    with pytest.raises(SerializationError):
        indexed_sweep_from_dict(payload)


def test_strict_json_parser_rejects_duplicate_nonfinite_and_excessively_nested() -> None:
    for text in (
        '{"outer": {"key": 1, "key": 2}}',
        '{"value": NaN}',
        '{"value": Infinity}',
        '{"value": -Infinity}',
    ):
        with pytest.raises(SerializationError):
            indexed_sweep_from_json(text)
    with pytest.raises(SerializationError):
        indexed_sweep_from_json("[" * 2000 + "]" * 2000)
    with pytest.raises(SerializationError):
        indexed_sweep_from_json("[]")


def test_excessive_integer_and_file_read_failures() -> None:
    text = FIXTURE.read_text(encoding="utf-8")
    huge_integer = "9" * 400
    text = text.replace('"n_incident": 1.0', f'"n_incident": {huge_integer}')
    with pytest.raises(SerializationError):
        indexed_sweep_from_json(text)


def test_file_loader_utf8_and_byte_limit(work_tmp: Path) -> None:
    malformed = work_tmp / "malformed.json"
    malformed.write_bytes(b"\xff\xfe")
    with pytest.raises(SerializationError):
        load_indexed_sweep_file(malformed)

    assert MAX_INDEXED_SWEEP_JSON_BYTES == 16 * 1024 * 1024
    oversized = work_tmp / "oversized.json"
    oversized.write_bytes(b" " * (MAX_INDEXED_SWEEP_JSON_BYTES + 1))
    with pytest.raises(SerializationError, match="exceeds"):
        load_indexed_sweep_file(oversized)


def test_range_error_identifies_layer_and_wavelength() -> None:
    payload = base_payload()
    payload["wavelength_nm"].append(700.0)  # type: ignore[union-attr]
    record = indexed_sweep_from_dict(payload)
    with pytest.raises(SpectralRangeError, match=r"Layer 0.*700"):
        record.run()


def test_256_layer_and_4096_row_boundaries() -> None:
    payload = base_payload()
    payload["wavelength_nm"] = [550.0]
    payload["angle_deg"] = [0.0]
    payload["polarization"] = "s"
    payload["layers"] = [{"thickness_nm": 0.0, "n": 1.5} for _ in range(MAX_LAYERS)]  # type: ignore[union-attr]
    record = indexed_sweep_from_dict(payload)
    assert len(record.layers) == MAX_LAYERS

    payload["layers"].append({"thickness_nm": 0.0, "n": 1.5})  # type: ignore[union-attr]
    with pytest.raises(SerializationError, match="at most 256"):
        indexed_sweep_from_dict(payload)

    payload = base_payload()
    payload["wavelength_nm"] = [550.0] * MAX_ROWS
    payload["angle_deg"] = [0.0]
    payload["polarization"] = "s"
    payload["layers"] = [{"thickness_nm": 0.0, "n": 1.5}]  # type: ignore[union-attr]
    record = indexed_sweep_from_dict(payload)
    assert record.row_count == MAX_ROWS

    payload["wavelength_nm"].append(550.0)  # type: ignore[union-attr]
    with pytest.raises(SerializationError):
        indexed_sweep_from_dict(payload)


def test_empty_layers_are_valid_for_a_bare_interface() -> None:
    payload = base_payload()
    payload["layers"] = []
    record = indexed_sweep_from_dict(payload)
    assert record.layers == ()
    assert record.row_count == 20
