"""Versioned JSON interchange for optical stacks."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import NoReturn

from photon.core.exceptions import (
    OpticalValidationError,
    SerializationError,
)
from photon.core.layer import LayerKind, OpticalLayer
from photon.core.provenance import Provenance, coerce_value_basis
from photon.core.stack import OpticalStack
from photon.core.units import Thickness
from photon.optics.spectral import SpectralTransmission

SCHEMA_VERSION = "1.0"
STACK_KIND = "photon.optical_stack"

EXPORTED_UNITS: dict[str, str] = {
    "wavelength": "nm",
    "transmittance": "1",
    "reflectance": "1",
    "absorptance": "1",
    "thickness": "explicit per layer",
}

_TOP_REQUIRED = ("schema_version", "kind", "units", "stack")
_STACK_REQUIRED = ("layers",)
_STACK_OPTIONAL = ("name", "description", "assumptions")
_LAYER_REQUIRED = ("id", "name", "kind", "transmittance", "provenance")
_LAYER_OPTIONAL = (
    "reflectance",
    "absorptance",
    "thickness",
    "spectral_transmittance",
    "material_ref",
    "assumptions",
)
_PROVENANCE_REQUIRED = ("basis",)
_PROVENANCE_OPTIONAL = ("source_ids", "conditions", "notes")
_SPECTRAL_REQUIRED = ("wavelengths_nm", "transmittance")
_THICKNESS_REQUIRED = ("value", "unit")


def _path(parent: str, key: str) -> str:
    return f"{parent}.{key}" if parent else key


def _require_object(value: object, path: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise SerializationError(f"{path}: expected a JSON object.")
    return value


def _require_keys(
    obj: Mapping[str, object],
    path: str,
    required: Sequence[str],
    optional: Sequence[str] = (),
) -> None:
    allowed = set(required) | set(optional)
    for key in required:
        if key not in obj:
            raise SerializationError(f"{_path(path, key)}: required field is missing.")
    for key in obj:
        if key not in allowed:
            raise SerializationError(f"{_path(path, str(key))}: unknown field.")


def _string(value: object, path: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SerializationError(f"{path}: expected a non-empty string.")
    return value


def _optional_string(value: object, path: str) -> str | None:
    if value is None:
        return None
    return _string(value, path)


def _number(value: object, path: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SerializationError(f"{path}: expected a finite JSON number.")
    try:
        number = float(value)
    except (OverflowError, ValueError) as exc:
        raise SerializationError(f"{path}: number is outside the finite binary64 range.") from exc
    if not math.isfinite(number):
        raise SerializationError(f"{path}: number must be finite.")
    return number


def _string_list(value: object, path: str) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise SerializationError(f"{path}: expected a JSON array of strings.")
    result = []
    for index, item in enumerate(value):
        result.append(_string(item, f"{path}[{index}]"))
    return tuple(result)


def _provenance_to_dict(provenance: Provenance) -> dict[str, object]:
    return provenance.to_dict()


def _provenance_from_dict(value: object, path: str) -> Provenance:
    obj = _require_object(value, path)
    _require_keys(obj, path, _PROVENANCE_REQUIRED, _PROVENANCE_OPTIONAL)
    basis = _string(obj["basis"], f"{path}.basis")
    source_ids = _string_list(obj.get("source_ids", []), f"{path}.source_ids")
    conditions_value = obj.get("conditions", {})
    conditions_obj = _require_object(conditions_value, f"{path}.conditions")
    conditions: dict[str, str] = {}
    for key, item in conditions_obj.items():
        if not isinstance(key, str):
            raise SerializationError(f"{path}.conditions: keys must be strings.")
        conditions[key] = _string(item, f"{path}.conditions[{key!r}]")
    notes = _optional_string(obj.get("notes"), f"{path}.notes")
    try:
        return Provenance(
            basis=coerce_value_basis(basis),
            source_ids=source_ids,
            conditions=conditions,
            notes=notes,
        )
    except OpticalValidationError as exc:
        raise SerializationError(f"{path}: {exc}") from exc


def _thickness_to_dict(thickness: Thickness) -> dict[str, object]:
    return thickness.to_dict()


def _thickness_from_dict(value: object, path: str) -> Thickness:
    obj = _require_object(value, path)
    _require_keys(obj, path, _THICKNESS_REQUIRED)
    value_number = _number(obj["value"], f"{path}.value")
    unit = _string(obj["unit"], f"{path}.unit")
    try:
        return Thickness(value=value_number, unit=unit)
    except OpticalValidationError as exc:
        raise SerializationError(f"{path}: {exc}") from exc


def _spectral_to_dict(spectral: SpectralTransmission) -> dict[str, object]:
    return spectral.to_dict()


def _spectral_from_dict(value: object, path: str) -> SpectralTransmission:
    obj = _require_object(value, path)
    _require_keys(obj, path, _SPECTRAL_REQUIRED)

    def number_list(item: object, item_path: str) -> list[float]:
        if not isinstance(item, list):
            raise SerializationError(f"{item_path}: expected a JSON array of numbers.")
        return [_number(element, f"{item_path}[{index}]") for index, element in enumerate(item)]

    try:
        return SpectralTransmission(
            wavelengths_nm=number_list(obj["wavelengths_nm"], f"{path}.wavelengths_nm"),
            transmittance=number_list(obj["transmittance"], f"{path}.transmittance"),
        )
    except OpticalValidationError as exc:
        raise SerializationError(f"{path}: {exc}") from exc


def layer_to_dict(layer: OpticalLayer) -> dict[str, object]:
    """Return a JSON-ready layer payload without a standalone version envelope."""
    if not isinstance(layer, OpticalLayer):
        raise SerializationError("layer must be an OpticalLayer instance.")
    payload: dict[str, object] = {
        "id": layer.id,
        "name": layer.name,
        "kind": layer.kind.value,
        "transmittance": layer.transmittance,
    }
    if layer.reflectance is not None:
        payload["reflectance"] = layer.reflectance
    if layer.absorptance is not None:
        payload["absorptance"] = layer.absorptance
    if layer.thickness is not None:
        payload["thickness"] = _thickness_to_dict(layer.thickness)
    if layer.spectral_transmittance is not None:
        payload["spectral_transmittance"] = _spectral_to_dict(layer.spectral_transmittance)
    if layer.material_ref is not None:
        payload["material_ref"] = layer.material_ref
    payload["provenance"] = _provenance_to_dict(layer.provenance)
    payload["assumptions"] = list(layer.assumptions)
    return payload


def layer_from_dict(value: object, *, path: str = "layer") -> OpticalLayer:
    """Parse one layer payload."""
    obj = _require_object(value, path)
    _require_keys(obj, path, _LAYER_REQUIRED, _LAYER_OPTIONAL)
    layer_id = _string(obj["id"], f"{path}.id")
    name = _string(obj["name"], f"{path}.name")
    kind_value = _string(obj["kind"], f"{path}.kind")
    try:
        kind = LayerKind(kind_value)
    except ValueError as exc:
        raise SerializationError(f"{path}.kind: unknown layer kind {kind_value!r}.") from exc
    transmittance = _number(obj["transmittance"], f"{path}.transmittance")
    reflectance_value = obj.get("reflectance")
    reflectance = (
        None if reflectance_value is None else _number(reflectance_value, f"{path}.reflectance")
    )
    absorptance_value = obj.get("absorptance")
    absorptance = (
        None if absorptance_value is None else _number(absorptance_value, f"{path}.absorptance")
    )
    thickness = (
        None
        if obj.get("thickness") is None
        else _thickness_from_dict(obj["thickness"], f"{path}.thickness")
    )
    spectral = (
        None
        if obj.get("spectral_transmittance") is None
        else _spectral_from_dict(obj["spectral_transmittance"], f"{path}.spectral_transmittance")
    )
    material_ref = _optional_string(obj.get("material_ref"), f"{path}.material_ref")
    provenance = _provenance_from_dict(obj["provenance"], f"{path}.provenance")
    assumptions = _string_list(obj.get("assumptions", []), f"{path}.assumptions")
    try:
        return OpticalLayer(
            id=layer_id,
            name=name,
            kind=kind,
            transmittance=transmittance,
            reflectance=reflectance,
            absorptance=absorptance,
            thickness=thickness,
            spectral_transmittance=spectral,
            material_ref=material_ref,
            provenance=provenance,
            assumptions=assumptions,
        )
    except OpticalValidationError as exc:
        raise SerializationError(f"{path}: {exc}") from exc


def stack_to_dict(stack: OpticalStack) -> dict[str, object]:
    """Return the versioned JSON representation of a stack."""
    if not isinstance(stack, OpticalStack):
        raise SerializationError("stack must be an OpticalStack instance.")
    return {
        "schema_version": SCHEMA_VERSION,
        "kind": STACK_KIND,
        "units": dict(EXPORTED_UNITS),
        "stack": {
            "name": stack.name,
            "description": stack.description,
            "assumptions": list(stack.assumptions),
            "layers": [layer_to_dict(layer) for layer in stack],
        },
    }


def stack_from_dict(payload: object) -> OpticalStack:
    """Parse and validate a versioned stack payload."""
    obj = _require_object(payload, "$")
    _require_keys(obj, "$", _TOP_REQUIRED)

    version = obj["schema_version"]
    if version != SCHEMA_VERSION:
        raise SerializationError(
            f"$.schema_version: unsupported schema version {version!r}; "
            f"this Photon build supports {SCHEMA_VERSION!r}."
        )
    if obj["kind"] != STACK_KIND:
        raise SerializationError(f"$.kind: expected {STACK_KIND!r}; got {obj['kind']!r}.")

    units_obj = _require_object(obj["units"], "$.units")
    _require_keys(units_obj, "$.units", tuple(EXPORTED_UNITS))
    if dict(units_obj) != EXPORTED_UNITS:
        raise SerializationError(
            "$.units: unsupported units declaration; expected "
            + json.dumps(EXPORTED_UNITS, ensure_ascii=False)
        )

    stack_obj = _require_object(obj["stack"], "$.stack")
    _require_keys(stack_obj, "$.stack", _STACK_REQUIRED, _STACK_OPTIONAL)
    stack_name = _optional_string(stack_obj.get("name"), "$.stack.name")
    stack_description = _optional_string(stack_obj.get("description"), "$.stack.description")
    stack_assumptions = _string_list(stack_obj.get("assumptions", []), "$.stack.assumptions")
    layers_value = stack_obj["layers"]
    if not isinstance(layers_value, list):
        raise SerializationError("$.stack.layers: expected a JSON array.")
    layers: list[OpticalLayer] = []
    seen_ids: set[str] = set()
    for index, layer_value in enumerate(layers_value):
        layer_path = f"$.stack.layers[{index}]"
        layer = layer_from_dict(layer_value, path=layer_path)
        if layer.id in seen_ids:
            raise SerializationError(f"{layer_path}.id: duplicate layer id {layer.id!r}.")
        seen_ids.add(layer.id)
        layers.append(layer)
    return OpticalStack(
        layers,
        name=stack_name,
        description=stack_description,
        assumptions=stack_assumptions,
    )


def stack_to_json(stack: OpticalStack, *, indent: int | None = 2) -> str:
    """Serialize a stack with strict JSON (no NaN or Infinity tokens)."""
    try:
        return json.dumps(
            stack_to_dict(stack),
            indent=indent,
            ensure_ascii=False,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise SerializationError(f"Could not serialize stack: {exc}") from exc


_MAX_ECHOED_TOKEN_CHARS = 32


def _bounded_token_repr(token: str) -> str:
    """Return a length-bounded repr of an untrusted JSON token.

    Error messages are written to stderr by the CLI, and inputs may be up to
    :data:`photon.io.material_record.DEFAULT_MAX_BYTES`, so echoing a token
    verbatim would let a crafted number produce a multi-megabyte diagnostic.
    """
    if len(token) <= _MAX_ECHOED_TOKEN_CHARS:
        return repr(token)
    head = token[:_MAX_ECHOED_TOKEN_CHARS]
    return f"{head!r}... ({len(token)} characters total)"


def _reject_constant(token: str) -> NoReturn:
    raise SerializationError(
        f"Non-standard JSON constant {_bounded_token_repr(token)} is not allowed; "
        "only finite JSON numbers are accepted."
    )


def _finite_json_float(token: str) -> float:
    try:
        value = float(token)
    except (ValueError, OverflowError) as exc:
        raise SerializationError(
            f"JSON number {_bounded_token_repr(token)} cannot be represented as a finite float."
        ) from exc
    if not math.isfinite(value):
        raise SerializationError(
            f"Non-finite JSON number {_bounded_token_repr(token)} is not allowed; "
            "only finite numbers are accepted."
        )
    return value


def _unique_object_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise SerializationError(f"Duplicate JSON object key: {_bounded_token_repr(key)}.")
        result[key] = value
    return result


def strict_json_loads(text: str) -> object:
    """Parse strict JSON while rejecting duplicate keys and non-finite numbers."""
    if not isinstance(text, str):
        raise SerializationError("JSON input must be a string.")
    try:
        return json.loads(
            text,
            parse_constant=_reject_constant,
            parse_float=_finite_json_float,
            object_pairs_hook=_unique_object_pairs,
        )
    except SerializationError:
        raise
    except (ValueError, RecursionError) as exc:
        raise SerializationError(f"Invalid JSON: {exc}") from exc


def stack_from_json(text: str) -> OpticalStack:
    """Parse a stack from JSON text, rejecting duplicate keys and non-finite numbers."""
    return stack_from_dict(strict_json_loads(text))


def load_stack_file(path: str | Path) -> OpticalStack:
    """Load a UTF-8 (optionally BOM-prefixed) JSON stack file."""
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except UnicodeError as exc:
        raise SerializationError(f"Could not decode stack file as UTF-8: {exc}") from exc
    return stack_from_json(text)


def save_stack_file(
    stack: OpticalStack,
    path: str | Path,
    *,
    indent: int | None = 2,
) -> None:
    """Write a stack as UTF-8 JSON with LF line endings and a final newline."""
    text = stack_to_json(stack, indent=indent) + "\n"
    Path(path).write_text(text, encoding="utf-8", newline="\n")
