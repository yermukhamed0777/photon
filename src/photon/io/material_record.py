"""Strict versioned JSON contract for optical-material records."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from photon.core.exceptions import MaterialValidationError, SerializationError
from photon.io.json_io import _bounded_token_repr, strict_json_loads
from photon.materials.optical_material import WAVELENGTH_UNITS, OpticalMaterial

SCHEMA_VERSION = "1.0"
MATERIAL_KIND = "photon.optical_material"
_READ_CHUNK_BYTES = 65_536


def _bounded_value(value: object) -> str:
    if isinstance(value, str):
        return _bounded_token_repr(value)
    return _bounded_token_repr(repr(value))


DEFAULT_MAX_BYTES = 16 * 1024 * 1024

_MATERIAL_REQUIRED = (
    "material_id",
    "version_id",
    "wavelength_unit",
    "classification",
    "wavelengths",
    "indices",
    "source_ids",
)
_MATERIAL_OPTIONAL = (
    "display_name",
    "uncertainties",
    "source_url",
    "doi",
    "temperature_k",
    "conditions",
    "uncertainty_metadata",
    "provenance_notes",
)


def strict_loads(text: str) -> object:
    """Parse JSON text through the shared strict loader.

    Delegates to :func:`photon.io.json_io.strict_json_loads` so material
    records reject duplicate keys and non-finite numeric tokens with exactly
    the same rules as stack and sweep inputs.
    """
    return strict_json_loads(text)


def _object(value: Any, path: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise SerializationError(f"{path}: expected a JSON object.")
    return value


def _keys(
    obj: Mapping[str, Any], path: str, required: Sequence[str], optional: Sequence[str]
) -> None:
    allowed = set(required) | set(optional)
    for key in required:
        if key not in obj:
            raise SerializationError(f"{path}.{key}: required field is missing.")
    for key in obj:
        if key not in allowed:
            raise SerializationError(f"{path}.{key}: unknown field.")


def _string(value: Any, path: str, *, nullable: bool = False) -> str | None:
    if value is None and nullable:
        return None
    if not isinstance(value, str) or not value.strip():
        raise SerializationError(f"{path}: expected a non-empty string.")
    return value


def _number(value: Any, path: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SerializationError(f"{path}: expected a finite JSON number.")
    try:
        number = float(value)
    except (OverflowError, ValueError) as exc:
        raise SerializationError(f"{path}: number is outside the finite binary64 range.") from exc
    if not math.isfinite(number):
        raise SerializationError(f"{path}: number must be finite.")
    return number


def _number_list(value: Any, path: str) -> tuple[float, ...]:
    if not isinstance(value, list):
        raise SerializationError(f"{path}: expected a JSON array of numbers.")
    return tuple(_number(item, f"{path}[{index}]") for index, item in enumerate(value))


def _string_list(value: Any, path: str) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise SerializationError(f"{path}: expected a JSON array of strings.")
    result: list[str] = []
    for index, item in enumerate(value):
        text = _string(item, f"{path}[{index}]")
        assert text is not None
        result.append(text)
    return tuple(result)


def _string_map(value: Any, path: str) -> dict[str, str]:
    obj = _object(value, path)
    result: dict[str, str] = {}
    for key, item in obj.items():
        name = _string(key, f"{path} key")
        text = _string(item, f"{path}.{key}")
        assert name is not None and text is not None
        result[name] = text
    return result


def material_from_dict(value: Any) -> OpticalMaterial:
    """Build an OpticalMaterial from a versioned JSON-ready mapping."""
    top = _object(value, "document")
    _keys(top, "document", ("schema_version", "kind", "material"), ())
    if top["schema_version"] != SCHEMA_VERSION:
        raise SerializationError(f"unsupported schema_version: {top['schema_version']!r}.")
    if top["kind"] != MATERIAL_KIND:
        raise SerializationError(f"unsupported kind: {top['kind']!r}.")
    material = _object(top["material"], "material")
    _keys(material, "material", _MATERIAL_REQUIRED, _MATERIAL_OPTIONAL)

    wavelengths = _number_list(material["wavelengths"], "material.wavelengths")
    indices = _number_list(material["indices"], "material.indices")
    if len(wavelengths) < 2:
        raise SerializationError("material.wavelengths requires at least two samples.")
    if len(wavelengths) != len(indices):
        raise SerializationError("material.wavelengths and material.indices differ in length.")
    for index in range(1, len(wavelengths)):
        if wavelengths[index] <= wavelengths[index - 1]:
            raise SerializationError(
                "material.wavelengths must be strictly increasing in the declared unit."
            )

    uncertainties_value = material.get("uncertainties")
    uncertainties: list[float | None] | None
    if uncertainties_value is None:
        uncertainties = None
    elif isinstance(uncertainties_value, list):
        if len(uncertainties_value) != len(indices):
            raise SerializationError("material.uncertainties must match the sample count.")
        uncertainties = []
        for index, item in enumerate(uncertainties_value):
            if item is None:
                uncertainties.append(None)
            else:
                value_number = _number(item, f"material.uncertainties[{index}]")
                if value_number < 0.0:
                    raise SerializationError(
                        f"material.uncertainties[{index}] must be non-negative."
                    )
                uncertainties.append(value_number)
    else:
        raise SerializationError("material.uncertainties must be null or an array.")

    unit = _string(material["wavelength_unit"], "material.wavelength_unit")
    classification = _string(material["classification"], "material.classification")
    material_id = _string(material["material_id"], "material.material_id")
    version_id = _string(material["version_id"], "material.version_id")
    assert unit is not None and classification is not None
    assert material_id is not None and version_id is not None
    if unit not in WAVELENGTH_UNITS:
        raise SerializationError(
            f"material.wavelength_unit must be one of {', '.join(WAVELENGTH_UNITS)}."
        )

    temperature = material.get("temperature_k")
    if temperature is not None:
        temperature = _number(temperature, "material.temperature_k")
        if temperature <= 0.0:
            raise SerializationError("material.temperature_k must be positive.")

    try:
        return OpticalMaterial(
            material_id=material_id,
            version_id=version_id,
            wavelengths=wavelengths,
            indices=indices,
            classification=classification,
            source_ids=_string_list(material["source_ids"], "material.source_ids"),
            wavelength_unit=unit,
            table_uncertainties=uncertainties,
            source_url=_string(material.get("source_url"), "material.source_url", nullable=True),
            doi=_string(material.get("doi"), "material.doi", nullable=True),
            temperature_k=temperature,
            conditions=_string_map(material.get("conditions", {}), "material.conditions"),
            uncertainty_metadata=_string_map(
                material.get("uncertainty_metadata", {}), "material.uncertainty_metadata"
            ),
            provenance_notes=_string(
                material.get("provenance_notes"), "material.provenance_notes", nullable=True
            ),
            display_name=_string(
                material.get("display_name"), "material.display_name", nullable=True
            ),
        )
    except MaterialValidationError as exc:
        raise SerializationError(f"material record is invalid: {exc}") from exc


def material_from_json(text: str) -> OpticalMaterial:
    """Parse a versioned material JSON document."""
    return material_from_dict(strict_loads(text))


def material_to_dict(material: OpticalMaterial) -> dict[str, object]:
    """Return a versioned JSON-ready document."""
    return {
        "schema_version": SCHEMA_VERSION,
        "kind": MATERIAL_KIND,
        "material": material.to_dict(),
    }


def material_to_json(material: OpticalMaterial, *, indent: int | None = 2) -> str:
    """Serialize a material record as JSON text."""
    return json.dumps(material_to_dict(material), ensure_ascii=True, indent=indent, allow_nan=False)


def load_material_file(path: str | Path, *, max_bytes: int = DEFAULT_MAX_BYTES) -> OpticalMaterial:
    """Load a UTF-8 material JSON file with a pre-read size bound."""
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes <= 0:
        raise SerializationError("max_bytes must be a positive integer.")
    file_path = Path(path)
    if not file_path.is_file():
        raise SerializationError("material file is not a readable regular file.")
    if file_path.stat().st_size > max_bytes:
        raise SerializationError("material file exceeds the size limit.")
    chunks: list[bytes] = []
    total = 0
    with file_path.open("rb") as handle:
        while True:
            remaining = max_bytes - total
            to_read = min(_READ_CHUNK_BYTES, remaining + 1)
            chunk = handle.read(to_read)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise SerializationError("material file exceeds the size limit.")
            chunks.append(chunk)
    try:
        text = b"".join(chunks).decode("utf-8-sig")
    except UnicodeError as exc:
        raise SerializationError(f"Could not decode material file as UTF-8: {exc}") from exc
    return material_from_json(text)


def save_material_file(
    material: OpticalMaterial, path: str | Path, *, indent: int | None = 2
) -> None:
    """Write a material record as UTF-8 JSON with LF endings and a final newline."""
    Path(path).write_text(
        material_to_json(material, indent=indent) + "\n", encoding="utf-8", newline="\n"
    )
