"""Versioned JSON input for bounded indexed thin-film sweeps."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

from photon.core.exceptions import OpticalValidationError, SerializationError
from photon.io.json_io import (
    _number,
    _provenance_from_dict,
    _require_keys,
    _require_object,
    _strict_json_loads,
    _string,
)
from photon.materials.refractive_index import RefractiveIndexTable
from photon.optics.indexed_sweep import (
    IndexedThinFilmSweepResult,
    sweep_indexed_thinfilm,
)
from photon.optics.sweep import (
    MAX_LAYERS,
    MAX_ROWS,
    _bounded_ordered_values,
    _validated_angles,
    _validated_wavelengths,
)
from photon.validation.checks import require_finite, validate_positive

__all__ = [
    "INDEXED_SWEEP_KIND",
    "INDEXED_SWEEP_SCHEMA_VERSION",
    "MAX_INDEXED_SWEEP_JSON_BYTES",
    "IndexedSweepInput",
    "IndexedSweepLayerInput",
    "indexed_sweep_from_dict",
    "indexed_sweep_from_json",
    "indexed_sweep_to_dict",
    "indexed_sweep_to_json",
    "load_indexed_sweep_file",
]

INDEXED_SWEEP_KIND = "photon.indexed_sweep"
INDEXED_SWEEP_SCHEMA_VERSION = "1.0"
MAX_INDEXED_SWEEP_JSON_BYTES = 16 * 1024 * 1024
_TOP_REQUIRED = (
    "schema_version",
    "kind",
    "wavelength_nm",
    "angle_deg",
    "polarization",
    "n_incident",
    "n_substrate",
    "layers",
)
_PROVENANCE_REQUIRED = ("basis", "source_ids", "conditions", "notes")
_READ_CHUNK_BYTES = 64 * 1024


@dataclass(frozen=True)
class IndexedSweepLayerInput:
    """One ordered film with constant n or an inline index table."""

    thickness_nm: float
    n: float | None = None
    index_table: RefractiveIndexTable | None = None

    def __post_init__(self) -> None:
        if (self.n is None) == (self.index_table is None):
            raise OpticalValidationError(
                "An indexed-sweep layer requires exactly one of n or index_table."
            )
        thickness = require_finite(self.thickness_nm, "layer.thickness_nm")
        if thickness < 0.0:
            raise OpticalValidationError(
                f"layer.thickness_nm must be non-negative; got {thickness!r}."
            )
        object.__setattr__(self, "thickness_nm", thickness)
        if self.n is not None:
            object.__setattr__(self, "n", validate_positive(self.n, "layer.n"))
        elif not isinstance(self.index_table, RefractiveIndexTable):
            raise OpticalValidationError("index_table must be a RefractiveIndexTable instance.")
        else:
            _validate_provenance_utf8(self.index_table)

    def to_sweep_layer(self) -> tuple[float | RefractiveIndexTable, float]:
        if self.n is not None:
            return self.n, self.thickness_nm
        assert self.index_table is not None
        return self.index_table, self.thickness_nm

    def to_dict(self) -> dict[str, object]:
        if self.n is not None:
            return {"thickness_nm": self.thickness_nm, "n": self.n}
        assert self.index_table is not None
        return {
            "thickness_nm": self.thickness_nm,
            "index_table": self.index_table.to_dict(),
        }


@dataclass(frozen=True)
class IndexedSweepInput:
    """Validated, round-trippable input for one indexed sweep."""

    wavelength_nm: tuple[float, ...]
    angle_deg: tuple[float, ...]
    polarization: str
    n_incident: float
    n_substrate: float
    layers: tuple[IndexedSweepLayerInput, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.polarization, str) or self.polarization not in (
            "s",
            "p",
            "both",
        ):
            raise OpticalValidationError("polarization must be exactly 's', 'p', or 'both'.")
        channels = ("s", "p") if self.polarization == "both" else (self.polarization,)
        channels_count = len(channels)
        wavelength_values = _validated_wavelengths(
            self.wavelength_nm,
            MAX_ROWS // channels_count,
        )
        max_angles = MAX_ROWS // (len(wavelength_values) * channels_count)
        angle_values = _validated_angles(self.angle_deg, max_angles)
        n_incident = validate_positive(self.n_incident, "n_incident")
        n_substrate = validate_positive(self.n_substrate, "n_substrate")
        layer_values = _bounded_ordered_values(self.layers, MAX_LAYERS, "layers")
        layers: list[IndexedSweepLayerInput] = []
        for index, layer in enumerate(layer_values):
            if not isinstance(layer, IndexedSweepLayerInput):
                raise OpticalValidationError(
                    f"layers[{index}] must be an IndexedSweepLayerInput instance."
                )
            layers.append(layer)
        object.__setattr__(self, "wavelength_nm", wavelength_values)
        object.__setattr__(self, "angle_deg", angle_values)
        object.__setattr__(self, "n_incident", n_incident)
        object.__setattr__(self, "n_substrate", n_substrate)
        object.__setattr__(self, "layers", tuple(layers))

    @property
    def row_count(self) -> int:
        channels = 2 if self.polarization == "both" else 1
        return len(self.wavelength_nm) * len(self.angle_deg) * channels

    def to_sweep_layers(self) -> tuple[tuple[float | RefractiveIndexTable, float], ...]:
        return tuple(layer.to_sweep_layer() for layer in self.layers)

    def run(self) -> IndexedThinFilmSweepResult:
        """Execute the validated request through the existing indexed helper."""
        return sweep_indexed_thinfilm(
            self.wavelength_nm,
            self.angle_deg,
            self.to_sweep_layers(),
            polarization=self.polarization,
            n_incident=self.n_incident,
            n_substrate=self.n_substrate,
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": INDEXED_SWEEP_SCHEMA_VERSION,
            "kind": INDEXED_SWEEP_KIND,
            "wavelength_nm": list(self.wavelength_nm),
            "angle_deg": list(self.angle_deg),
            "polarization": self.polarization,
            "n_incident": self.n_incident,
            "n_substrate": self.n_substrate,
            "layers": [layer.to_dict() for layer in self.layers],
        }

    def to_json(self, *, indent: int | None = 2) -> str:
        try:
            text = json.dumps(
                self.to_dict(),
                indent=indent,
                ensure_ascii=False,
                allow_nan=False,
            )
            text.encode("utf-8")
            return text
        except (TypeError, ValueError, OverflowError) as exc:
            raise SerializationError(
                "Could not serialize indexed sweep as finite UTF-8 JSON."
            ) from exc


def _number_list(value: object, path: str) -> list[float]:
    if not isinstance(value, list):
        raise SerializationError(f"{path}: expected a JSON array of numbers.")
    return [_number(item, f"{path}[{index}]") for index, item in enumerate(value)]


def _require_utf8(value: str, name: str) -> None:
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise OpticalValidationError(
            f"{name} contains a Unicode code point that cannot be represented in UTF-8."
        ) from exc


def _validate_provenance_utf8(table: RefractiveIndexTable) -> None:
    provenance = table.provenance
    for index, source_id in enumerate(provenance.source_ids):
        _require_utf8(source_id, f"index_table.provenance.source_ids[{index}]")
    for index, (key, value) in enumerate(provenance.conditions.items()):
        _require_utf8(key, f"index_table.provenance.conditions key[{index}]")
        _require_utf8(value, f"index_table.provenance.conditions value[{index}]")
    if provenance.notes is not None:
        _require_utf8(provenance.notes, "index_table.provenance.notes")


def _uncertainty_list(value: object, path: str) -> list[float | None]:
    if not isinstance(value, list):
        raise SerializationError(f"{path}: expected a JSON array of numbers and null values.")
    result: list[float | None] = []
    for index, item in enumerate(value):
        result.append(None if item is None else _number(item, f"{path}[{index}]"))
    return result


def _table_from_dict(value: object, path: str) -> RefractiveIndexTable:
    obj = _require_object(value, path)
    _require_keys(
        obj,
        path,
        ("wavelengths_nm", "indices", "provenance"),
        ("uncertainties",),
    )
    wavelengths = _number_list(obj["wavelengths_nm"], f"{path}.wavelengths_nm")
    indices = _number_list(obj["indices"], f"{path}.indices")
    uncertainty_value = obj.get("uncertainties")
    uncertainties = (
        None
        if uncertainty_value is None
        else _uncertainty_list(uncertainty_value, f"{path}.uncertainties")
    )
    provenance_obj = _require_object(obj["provenance"], f"{path}.provenance")
    _require_keys(
        provenance_obj,
        f"{path}.provenance",
        _PROVENANCE_REQUIRED,
    )
    try:
        provenance = _provenance_from_dict(
            provenance_obj,
            f"{path}.provenance",
        )
        return RefractiveIndexTable(
            wavelengths,
            indices,
            provenance,
            uncertainties=uncertainties,
        )
    except (OpticalValidationError, OverflowError) as exc:
        raise SerializationError(f"{path}: {exc}") from exc


def _layer_from_dict(value: object, path: str) -> IndexedSweepLayerInput:
    obj = _require_object(value, path)
    _require_keys(obj, path, ("thickness_nm",), ("n", "index_table"))
    has_n = "n" in obj
    has_table = "index_table" in obj
    if has_n == has_table:
        raise SerializationError(f"{path}: exactly one of 'n' or 'index_table' is required.")
    thickness = _number(obj["thickness_nm"], f"{path}.thickness_nm")
    try:
        if has_n:
            n_value = _number(obj["n"], f"{path}.n")
            return IndexedSweepLayerInput(
                thickness_nm=thickness,
                n=n_value,
            )
        table = _table_from_dict(obj["index_table"], f"{path}.index_table")
        return IndexedSweepLayerInput(
            thickness_nm=thickness,
            index_table=table,
        )
    except (OpticalValidationError, OverflowError) as exc:
        raise SerializationError(f"{path}: {exc}") from exc


def indexed_sweep_from_dict(payload: object) -> IndexedSweepInput:
    """Parse and validate an indexed-sweep payload."""
    obj = _require_object(payload, "$")
    _require_keys(obj, "$", _TOP_REQUIRED)

    version = _string(obj["schema_version"], "$.schema_version")
    if version != INDEXED_SWEEP_SCHEMA_VERSION:
        raise SerializationError(
            f"$.schema_version: unsupported schema version {version!r}; "
            f"this Photon build supports {INDEXED_SWEEP_SCHEMA_VERSION!r}."
        )
    kind = _string(obj["kind"], "$.kind")
    if kind != INDEXED_SWEEP_KIND:
        raise SerializationError(f"$.kind: expected {INDEXED_SWEEP_KIND!r}; got {kind!r}.")

    wavelengths = _number_list(obj["wavelength_nm"], "$.wavelength_nm")
    angles = _number_list(obj["angle_deg"], "$.angle_deg")
    polarization = _string(obj["polarization"], "$.polarization")
    n_incident = _number(obj["n_incident"], "$.n_incident")
    n_substrate = _number(obj["n_substrate"], "$.n_substrate")
    layers_value = obj["layers"]
    if not isinstance(layers_value, list):
        raise SerializationError("$.layers: expected a JSON array.")
    if len(layers_value) > MAX_LAYERS:
        raise SerializationError(f"$.layers: at most {MAX_LAYERS} layers are supported.")
    layers = tuple(
        _layer_from_dict(layer, f"$.layers[{index}]") for index, layer in enumerate(layers_value)
    )
    try:
        return IndexedSweepInput(
            wavelengths,  # type: ignore[arg-type]
            angles,  # type: ignore[arg-type]
            polarization,
            n_incident,
            n_substrate,
            layers,
        )
    except (OpticalValidationError, OverflowError) as exc:
        raise SerializationError(f"$: {exc}") from exc


def indexed_sweep_from_json(text: str) -> IndexedSweepInput:
    """Parse an indexed-sweep input from strict JSON text."""
    return indexed_sweep_from_dict(_strict_json_loads(text))


def load_indexed_sweep_file(
    path: str | Path,
    *,
    max_bytes: int = MAX_INDEXED_SWEEP_JSON_BYTES,
) -> IndexedSweepInput:
    """Load an indexed-sweep file with a bounded UTF-8 read."""
    data = _read_bounded_bytes(path, max_bytes)
    try:
        text = data.decode("utf-8-sig")
    except UnicodeError as exc:
        raise SerializationError(f"Could not decode indexed-sweep file as UTF-8: {exc}") from exc
    return indexed_sweep_from_json(text)


def _validate_max_bytes(max_bytes: object) -> int:
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes <= 0:
        raise SerializationError("max_bytes must be a positive integer.")
    if max_bytes >= sys.maxsize:
        raise SerializationError("max_bytes is too large for this platform.")
    return max_bytes


def _read_bounded_bytes(path: str | Path, max_bytes: object) -> bytes:
    limit = _validate_max_bytes(max_bytes)
    remaining = limit + 1
    chunks: list[bytes] = []
    try:
        with Path(path).open("rb") as stream:
            while remaining > 0:
                chunk = stream.read(min(remaining, _READ_CHUNK_BYTES))
                if not chunk:
                    break
                chunks.append(chunk)
                remaining -= len(chunk)
    except OSError:
        raise
    data = b"".join(chunks)
    if len(data) > limit:
        raise SerializationError(f"Indexed-sweep file exceeds the {limit}-byte limit.")
    return data


def indexed_sweep_to_dict(record: IndexedSweepInput) -> dict[str, object]:
    """Return the deterministic JSON-ready request for an input record."""
    if not isinstance(record, IndexedSweepInput):
        raise SerializationError("record must be an IndexedSweepInput instance.")
    return record.to_dict()


def indexed_sweep_to_json(
    record: IndexedSweepInput,
    *,
    indent: int | None = 2,
) -> str:
    """Serialize an indexed-sweep input deterministically."""
    if not isinstance(record, IndexedSweepInput):
        raise SerializationError("record must be an IndexedSweepInput instance.")
    return record.to_json(indent=indent)
