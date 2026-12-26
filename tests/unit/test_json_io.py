"""Tests for versioned Photon JSON interchange."""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import pytest

from photon import (
    OpticalLayer,
    OpticalStack,
    Provenance,
    SpectralTransmission,
    Thickness,
    ValueBasis,
)
from photon.core.exceptions import SerializationError
from photon.io.json_io import (
    EXPORTED_UNITS,
    SCHEMA_VERSION,
    STACK_KIND,
    layer_from_dict,
    layer_to_dict,
    load_stack_file,
    save_stack_file,
    stack_from_dict,
    stack_from_json,
    stack_to_dict,
    stack_to_json,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def full_stack() -> OpticalStack:
    layer = OpticalLayer(
        id="coating",
        name="Measured-like coating",
        kind="anti_reflection",  # type: ignore[arg-type]
        transmittance=0.5,
        reflectance=0.3,
        absorptance=0.2,
        thickness=Thickness(100, "nm"),
        spectral_transmittance=SpectralTransmission([400, 500, 600], [0.4, 0.5, 0.6]),
        material_ref="material-1",
        provenance=Provenance(
            basis=ValueBasis.MEASURED,
            source_ids=("lab-a",),
            conditions={"angle": "0 deg"},
            notes="Synthetic fixture, not a real measurement.",
        ),
        assumptions=("Single-pass interpretation.",),
    )
    return OpticalStack(
        [layer, OpticalLayer(id="polarizer", name="Polarizer", transmittance=0.4)],
        name="Full fixture",
        description="All supported fields.",
        assumptions=("For JSON round-trip tests.",),
    )


def minimal_payload() -> dict[str, object]:
    return stack_to_dict(
        OpticalStack(
            [OpticalLayer(id="a", name="A", transmittance=0.5)],
            name="Minimal",
        )
    )


def test_stack_round_trip_preserves_all_fields() -> None:
    original = full_stack()
    payload = stack_to_dict(original)
    restored = stack_from_dict(payload)
    assert stack_to_dict(restored) == payload
    assert restored.name == original.name
    assert restored.description == original.description
    assert restored.assumptions == original.assumptions
    assert restored.calculate_transmission().total_transmittance == pytest.approx(
        original.calculate_transmission().total_transmittance
    )
    restored_layer = restored.get_layer("coating")
    assert restored_layer.kind.value == "anti_reflection"
    assert restored_layer.reflectance == 0.3
    assert restored_layer.absorptance == 0.2
    assert restored_layer.thickness == Thickness(100, "nm")
    assert restored_layer.spectral_transmittance == SpectralTransmission(
        [400, 500, 600], [0.4, 0.5, 0.6]
    )
    assert restored_layer.spectral_transmittance is not None
    assert restored_layer.spectral_transmittance.range_nm == (400.0, 600.0)
    assert restored_layer.material_ref == "material-1"
    assert restored_layer.provenance.basis is ValueBasis.MEASURED
    assert restored_layer.provenance.conditions["angle"] == "0 deg"
    assert restored_layer.assumptions == ("Single-pass interpretation.",)


def test_full_stack_round_trip_via_json_text() -> None:
    original = full_stack()
    text = stack_to_json(original)
    restored = stack_from_json(text)
    assert stack_to_dict(restored) == stack_to_dict(original)
    assert json.loads(text)["schema_version"] == SCHEMA_VERSION
    assert json.loads(text)["kind"] == STACK_KIND
    assert json.loads(text)["units"] == EXPORTED_UNITS
    assert stack_to_json(original, indent=None)


def test_stack_method_serialization_round_trip() -> None:
    original = full_stack()
    restored = OpticalStack.from_json(original.to_json())
    assert stack_to_dict(restored) == stack_to_dict(original)
    assert OpticalStack.from_dict(original.to_dict()) is not None
    with pytest.raises(SerializationError):
        OpticalStack.from_json("{not-json")


def test_empty_stack_round_trip() -> None:
    stack = OpticalStack(name="Empty")
    restored = stack_from_json(stack_to_json(stack))
    assert len(restored) == 0
    assert restored.name == "Empty"
    assert restored.calculate_transmission().total_transmittance == 1.0


def test_save_and_load_file_with_bom(work_tmp: Path) -> None:
    original = full_stack()
    path = work_tmp / "stack.json"
    save_stack_file(original, path)
    assert path.read_text(encoding="utf-8").endswith("\n")
    assert "\r\n" not in path.read_text(encoding="utf-8")
    restored = load_stack_file(path)
    assert stack_to_dict(restored) == stack_to_dict(original)

    bom_path = work_tmp / "bom.json"
    bom_path.write_text(stack_to_json(original), encoding="utf-8-sig")
    assert load_stack_file(bom_path).calculate_transmission().total_transmittance == pytest.approx(
        original.calculate_transmission().total_transmittance
    )


def test_load_missing_file_raises_file_error(work_tmp: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_stack_file(work_tmp / "missing.json")


def test_invalid_utf8_file_is_reported(work_tmp: Path) -> None:
    path = work_tmp / "bad-encoding.json"
    path.write_bytes(b"\xff\xfe\x00")
    with pytest.raises(SerializationError, match="UTF-8"):
        load_stack_file(path)


def test_example_files_are_valid_and_consistent() -> None:
    baseline = load_stack_file(PROJECT_ROOT / "data" / "examples" / "lcd_reference.json")
    modified = load_stack_file(PROJECT_ROOT / "data" / "examples" / "lcd_external_filter.json")
    assert len(baseline) == 9
    assert len(modified) == 10
    comparison = baseline.compare(modified)
    assert comparison.added_layer_ids == ("external-filter",)
    assert comparison.relative_change == pytest.approx(-0.2)


@pytest.mark.parametrize("payload", [None, [], "text", 4])
def test_root_must_be_an_object(payload: object) -> None:
    with pytest.raises(SerializationError, match=r"\$: expected a JSON object"):
        stack_from_dict(payload)


def test_missing_required_top_level_fields_are_named() -> None:
    for key in ("schema_version", "kind", "units", "stack"):
        payload = minimal_payload()
        del payload[key]
        with pytest.raises(SerializationError, match=key):
            stack_from_dict(payload)


def test_unknown_top_level_field_is_rejected() -> None:
    payload = minimal_payload()
    payload["unexpected"] = 1
    with pytest.raises(SerializationError, match="unknown field"):
        stack_from_dict(payload)


def test_unsupported_schema_version_and_kind_are_rejected() -> None:
    payload = minimal_payload()
    payload["schema_version"] = "2.0"
    with pytest.raises(SerializationError, match="unsupported schema version"):
        stack_from_dict(payload)
    payload = minimal_payload()
    payload["kind"] = "something.else"
    with pytest.raises(SerializationError, match="expected 'photon.optical_stack'"):
        stack_from_dict(payload)


def test_units_must_be_complete_exact_mapping() -> None:
    payload = minimal_payload()
    units = dict(payload["units"])  # type: ignore[arg-type]
    del units["wavelength"]
    payload["units"] = units
    with pytest.raises(SerializationError, match="units.wavelength"):
        stack_from_dict(payload)

    payload = minimal_payload()
    units = dict(payload["units"])  # type: ignore[arg-type]
    units["wavelength"] = "um"
    payload["units"] = units
    with pytest.raises(SerializationError, match="unsupported units declaration"):
        stack_from_dict(payload)

    payload = minimal_payload()
    payload["units"] = []
    with pytest.raises(SerializationError, match="expected a JSON object"):
        stack_from_dict(payload)


def test_stack_payload_validation() -> None:
    payload = minimal_payload()
    payload["stack"] = []
    with pytest.raises(SerializationError, match="expected a JSON object"):
        stack_from_dict(payload)

    payload = minimal_payload()
    stack = payload["stack"]
    assert isinstance(stack, dict)
    del stack["layers"]
    with pytest.raises(SerializationError, match="layers"):
        stack_from_dict(payload)

    payload = minimal_payload()
    stack = payload["stack"]
    assert isinstance(stack, dict)
    stack["unexpected"] = True
    with pytest.raises(SerializationError, match="unknown field"):
        stack_from_dict(payload)

    payload = minimal_payload()
    stack = payload["stack"]
    assert isinstance(stack, dict)
    stack["layers"] = {}
    with pytest.raises(SerializationError, match="expected a JSON array"):
        stack_from_dict(payload)

    payload = minimal_payload()
    stack = payload["stack"]
    assert isinstance(stack, dict)
    stack["name"] = ""
    with pytest.raises(SerializationError, match="non-empty string"):
        stack_from_dict(payload)

    payload = minimal_payload()
    stack = payload["stack"]
    assert isinstance(stack, dict)
    stack["assumptions"] = "text"
    with pytest.raises(SerializationError, match="array of strings"):
        stack_from_dict(payload)


def test_layer_required_and_optional_fields_validate() -> None:
    for key in ("id", "name", "kind", "transmittance", "provenance"):
        payload = minimal_payload()
        layer = payload["stack"]["layers"][0]  # type: ignore[index]
        del layer[key]
        with pytest.raises(SerializationError, match=key):
            stack_from_dict(payload)

    payload = minimal_payload()
    layer = payload["stack"]["layers"][0]  # type: ignore[index]
    layer["unexpected"] = 1
    with pytest.raises(SerializationError, match="unknown field"):
        stack_from_dict(payload)

    payload = minimal_payload()
    layer = payload["stack"]["layers"][0]  # type: ignore[index]
    layer["kind"] = "unknown-kind"
    with pytest.raises(SerializationError, match="unknown layer kind"):
        stack_from_dict(payload)


def test_layer_invalid_optical_values_are_rejected() -> None:
    payload = minimal_payload()
    layer = payload["stack"]["layers"][0]  # type: ignore[index]
    layer["transmittance"] = 1.2
    with pytest.raises(SerializationError, match="between 0 and 1"):
        stack_from_dict(payload)

    payload = minimal_payload()
    layer = payload["stack"]["layers"][0]  # type: ignore[index]
    layer.update({"reflectance": 0.4, "absorptance": 0.4})
    with pytest.raises(SerializationError, match="not normalized"):
        stack_from_dict(payload)

    payload = minimal_payload()
    layer = payload["stack"]["layers"][0]  # type: ignore[index]
    layer["transmittance"] = float("nan")
    with pytest.raises(SerializationError, match="finite"):
        stack_from_dict(payload)

    payload = minimal_payload()
    layer = payload["stack"]["layers"][0]  # type: ignore[index]
    layer["transmittance"] = True
    with pytest.raises(SerializationError, match="finite JSON number"):
        stack_from_dict(payload)

    payload = minimal_payload()
    layer = payload["stack"]["layers"][0]  # type: ignore[index]
    layer["name"] = ""
    with pytest.raises(SerializationError, match="non-empty string"):
        stack_from_dict(payload)


def test_layer_optional_fields_validation() -> None:
    payload = minimal_payload()
    layer = payload["stack"]["layers"][0]  # type: ignore[index]
    layer["thickness"] = {"value": 10, "unit": "inch"}
    with pytest.raises(SerializationError, match="thickness.unit"):
        stack_from_dict(payload)

    payload = minimal_payload()
    layer = payload["stack"]["layers"][0]  # type: ignore[index]
    layer["thickness"] = {"value": True, "unit": "nm"}
    with pytest.raises(SerializationError, match="finite JSON number"):
        stack_from_dict(payload)

    payload = minimal_payload()
    layer = payload["stack"]["layers"][0]  # type: ignore[index]
    layer["spectral_transmittance"] = {
        "wavelengths_nm": [400, 400],
        "transmittance": [0.2, 0.3],
    }
    with pytest.raises(SerializationError, match="Duplicate wavelengths"):
        stack_from_dict(payload)

    payload = minimal_payload()
    layer = payload["stack"]["layers"][0]  # type: ignore[index]
    layer["spectral_transmittance"] = {
        "wavelengths_nm": [400, 500],
        "transmittance": "not-a-list",
    }
    with pytest.raises(SerializationError, match="array of numbers"):
        stack_from_dict(payload)

    payload = minimal_payload()
    layer = payload["stack"]["layers"][0]  # type: ignore[index]
    layer["material_ref"] = ""
    with pytest.raises(SerializationError, match="non-empty string"):
        stack_from_dict(payload)


def test_provenance_payload_validation() -> None:
    for key in ("basis",):
        payload = minimal_payload()
        provenance = payload["stack"]["layers"][0]["provenance"]  # type: ignore[index]
        del provenance[key]
        with pytest.raises(SerializationError, match=key):
            stack_from_dict(payload)

    payload = minimal_payload()
    provenance = payload["stack"]["layers"][0]["provenance"]  # type: ignore[index]
    provenance["basis"] = "imaginary"
    with pytest.raises(SerializationError, match="basis must be one of"):
        stack_from_dict(payload)

    payload = minimal_payload()
    provenance = payload["stack"]["layers"][0]["provenance"]  # type: ignore[index]
    provenance["source_ids"] = "source"
    with pytest.raises(SerializationError, match="array of strings"):
        stack_from_dict(payload)

    payload = minimal_payload()
    provenance = payload["stack"]["layers"][0]["provenance"]  # type: ignore[index]
    provenance["conditions"] = []
    with pytest.raises(SerializationError, match="expected a JSON object"):
        stack_from_dict(payload)

    payload = minimal_payload()
    provenance = payload["stack"]["layers"][0]["provenance"]  # type: ignore[index]
    provenance["conditions"] = {"temperature": ""}
    with pytest.raises(SerializationError, match="non-empty string"):
        stack_from_dict(payload)

    payload = minimal_payload()
    provenance = payload["stack"]["layers"][0]["provenance"]  # type: ignore[index]
    provenance["notes"] = ""
    with pytest.raises(SerializationError, match="non-empty string"):
        stack_from_dict(payload)


def test_layer_assumptions_validation() -> None:
    payload = minimal_payload()
    layer = payload["stack"]["layers"][0]  # type: ignore[index]
    layer["assumptions"] = "not-a-list"
    with pytest.raises(SerializationError, match="array of strings"):
        stack_from_dict(payload)

    payload = minimal_payload()
    layer = payload["stack"]["layers"][0]  # type: ignore[index]
    layer["assumptions"] = ["ok", ""]
    with pytest.raises(SerializationError, match="non-empty string"):
        stack_from_dict(payload)


def test_duplicate_layer_ids_are_rejected() -> None:
    payload = minimal_payload()
    layers = payload["stack"]["layers"]  # type: ignore[index]
    layers.append(copy.deepcopy(layers[0]))
    with pytest.raises(SerializationError, match="duplicate layer id"):
        stack_from_dict(payload)


def test_minimal_optional_fields_can_be_omitted() -> None:
    payload = minimal_payload()
    stack = payload["stack"]
    assert isinstance(stack, dict)
    del stack["name"]
    del stack["description"]
    del stack["assumptions"]
    layer = stack["layers"][0]
    del layer["assumptions"]
    restored = stack_from_dict(payload)
    assert restored.name is None
    assert restored.description is None
    assert restored.assumptions == ()
    assert restored.layers[0].assumptions == ()


def test_extra_stack_defaults_when_only_layers_present() -> None:
    payload = minimal_payload()
    payload["stack"] = {
        "layers": [layer_to_dict(OpticalLayer(id="only", name="Only", transmittance=1))]
    }
    restored = stack_from_dict(payload)
    assert restored.name is None
    assert restored.calculate_transmission().total_transmittance == 1.0


def test_layer_helpers_reject_wrong_types() -> None:
    with pytest.raises(SerializationError):
        layer_to_dict("not-a-layer")  # type: ignore[arg-type]
    with pytest.raises(SerializationError):
        stack_to_dict("not-a-stack")  # type: ignore[arg-type]
    with pytest.raises(SerializationError):
        layer_from_dict([])
    layer = OpticalLayer(id="a", name="A", transmittance=0.5)
    assert layer_from_dict(layer_to_dict(layer), path="custom") == layer


def test_json_text_errors_are_structured() -> None:
    with pytest.raises(SerializationError, match="must be a string"):
        stack_from_json(b"{}")  # type: ignore[arg-type]
    with pytest.raises(SerializationError, match="Invalid JSON"):
        stack_from_json("{")
    with pytest.raises(SerializationError, match="Duplicate JSON object key"):
        stack_from_json('{"schema_version": "1.0", "schema_version": "1.0"}')
    with pytest.raises(SerializationError, match="Non-standard JSON constant"):
        stack_from_json('{"schema_version": NaN}')
    with pytest.raises(SerializationError, match="Non-standard JSON constant"):
        stack_from_json('{"stack": {"layers": Infinity}}')
    with pytest.raises(SerializationError, match="expected a JSON object"):
        stack_from_json("[]")


def test_stack_with_spectral_layer_round_trips_without_array_truth_errors() -> None:
    stack = OpticalStack(
        [
            OpticalLayer(
                id="spectral",
                name="Spectral",
                transmittance=0.5,
                spectral_transmittance=SpectralTransmission([400, 500], [0.2, 0.8]),
            )
        ]
    )
    restored = stack_from_json(stack.to_json())
    assert restored.layers[0].spectral_transmittance == SpectralTransmission([400, 500], [0.2, 0.8])


def test_nonfinite_direct_values_are_rejected() -> None:
    payload = minimal_payload()
    layer = payload["stack"]["layers"][0]  # type: ignore[index]
    layer["transmittance"] = math.inf
    with pytest.raises(SerializationError, match="finite"):
        stack_from_dict(payload)


def test_huge_integer_transmittance_is_rejected_without_overflow() -> None:
    payload = minimal_payload()
    layer = payload["stack"]["layers"][0]  # type: ignore[index]
    layer["transmittance"] = 10**400
    with pytest.raises(SerializationError, match="finite binary64"):
        stack_from_dict(payload)


def test_json_integer_over_digit_limit_is_rejected() -> None:
    base = OpticalStack([OpticalLayer(id="a", name="A", transmittance=0.5)]).to_json()
    literal = "9" * 5000
    text = base.replace('"transmittance": 0.5', f'"transmittance": {literal}')
    assert literal in text
    with pytest.raises(SerializationError):
        stack_from_json(text)


def test_nonfinite_float_literal_is_rejected_by_parser() -> None:
    base = OpticalStack([OpticalLayer(id="a", name="A", transmittance=0.5)]).to_json()
    text = base.replace('"transmittance": 0.5', '"transmittance": 1e999')
    with pytest.raises(SerializationError, match="Non-finite JSON number"):
        stack_from_json(text)


def test_non_finite_number_error_message_is_bounded() -> None:
    token = "1e" + "9" * 99_998
    with pytest.raises(SerializationError) as excinfo:
        stack_from_json(f'{{"a": {token}}}')
    message = str(excinfo.value)
    assert len(message) <= 256
    assert "100000 characters total" in message


def test_oversized_integer_token_message_is_bounded() -> None:
    token = "9" * 100_000
    with pytest.raises(SerializationError) as excinfo:
        stack_from_json(f'{{"a": {token}}}')
    assert len(str(excinfo.value)) <= 256
