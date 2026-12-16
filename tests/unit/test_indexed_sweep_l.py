"""Regression tests for indexed-loader size overrides and UTF-8 provenance."""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import pytest

from photon import Provenance, RefractiveIndexTable, ValueBasis
from photon.core.exceptions import OpticalValidationError, SerializationError
from photon.io import (
    IndexedSweepInput,
    IndexedSweepLayerInput,
    indexed_sweep_from_json,
    load_indexed_sweep_file,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FIXTURE = PROJECT_ROOT / "examples" / "fixtures" / "indexed_sweep.json"
SURROGATES = ("\ud800", "\udc00")


def base_payload() -> dict[str, object]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "max_bytes",
    [False, True, 0, -1, -2, 1.5, "10", sys.maxsize, 10**40],
    ids=[
        "false",
        "true",
        "zero",
        "minus-one",
        "minus-two",
        "float",
        "string",
        "sys-maxsize",
        "huge-int",
    ],
)
def test_invalid_max_bytes_are_rejected_before_open(
    monkeypatch: pytest.MonkeyPatch,
    max_bytes: object,
) -> None:
    opened: list[Path] = []

    def forbidden_open(path: Path, *args: object, **kwargs: object) -> object:
        opened.append(path)
        raise AssertionError("Path.open must not be called for invalid max_bytes")

    monkeypatch.setattr(Path, "open", forbidden_open)
    with pytest.raises(SerializationError):
        load_indexed_sweep_file(
            FIXTURE,
            max_bytes=max_bytes,  # type: ignore[arg-type]
        )
    assert opened == []


def test_exact_multibyte_file_length_is_accepted_and_one_below_is_rejected(
    work_tmp: Path,
) -> None:
    payload = base_payload()
    provenance = payload["layers"][0]["index_table"]["provenance"]  # type: ignore[index]
    assert isinstance(provenance, dict)
    provenance["notes"] = "café 😀"
    path = work_tmp / "multibyte.json"
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    data = path.read_bytes()
    assert load_indexed_sweep_file(path, max_bytes=len(data)).wavelength_nm == (
        450.0,
        500.0,
        550.0,
        600.0,
        650.0,
    )
    with pytest.raises(SerializationError, match="exceeds"):
        load_indexed_sweep_file(path, max_bytes=len(data) - 1)


def test_large_valid_override_uses_bounded_reads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class RecordingStream(io.BytesIO):
        def __init__(self, data: bytes) -> None:
            super().__init__(data)
            self.read_sizes: list[int] = []

        def read(self, size: int = -1) -> bytes:
            self.read_sizes.append(size)
            return super().read(size)

    stream = RecordingStream(FIXTURE.read_bytes())
    monkeypatch.setattr(
        Path,
        "open",
        lambda path, *args, **kwargs: stream,
    )
    record = load_indexed_sweep_file(
        FIXTURE,
        max_bytes=sys.maxsize - 1,
    )
    assert record.row_count == 20
    assert stream.read_sizes
    assert max(stream.read_sizes) < 1024 * 1024


def _set_payload_surrogate(
    payload: dict[str, object],
    field: str,
    surrogate: str,
) -> None:
    provenance = payload["layers"][0]["index_table"]["provenance"]  # type: ignore[index]
    assert isinstance(provenance, dict)
    if field == "notes":
        provenance["notes"] = surrogate
    elif field == "source_id":
        provenance["source_ids"] = [surrogate]
    elif field == "condition_key":
        provenance["conditions"] = {surrogate: "value"}
    else:
        provenance["conditions"] = {"definition": surrogate}


def _bad_provenance(field: str, surrogate: str) -> Provenance:
    source_ids = ("synthetic:ok",)
    conditions = {"definition": "ok"}
    notes: str | None = "ok"
    if field == "notes":
        notes = surrogate
    elif field == "source_id":
        source_ids = (surrogate,)
    elif field == "condition_key":
        conditions = {surrogate: "ok"}
    else:
        conditions = {"definition": surrogate}
    return Provenance(
        basis=ValueBasis.SYNTHETIC,
        source_ids=source_ids,
        conditions=conditions,
        notes=notes,
    )


@pytest.mark.parametrize(
    ("field", "surrogate"),
    [
        ("notes", "\ud800"),
        ("notes", "\udc00"),
        ("source_id", "\ud800"),
        ("source_id", "\udc00"),
        ("condition_key", "\ud800"),
        ("condition_key", "\udc00"),
        ("condition_value", "\ud800"),
        ("condition_value", "\udc00"),
    ],
)
def test_parsed_requests_reject_surrogate_provenance(
    field: str,
    surrogate: str,
) -> None:
    payload = base_payload()
    _set_payload_surrogate(payload, field, surrogate)
    text = json.dumps(payload, ensure_ascii=True)
    assert text.encode("utf-8")
    with pytest.raises(SerializationError):
        indexed_sweep_from_json(text)


@pytest.mark.parametrize(
    ("field", "surrogate"),
    [
        ("notes", "\ud800"),
        ("notes", "\udc00"),
        ("source_id", "\ud800"),
        ("source_id", "\udc00"),
        ("condition_key", "\ud800"),
        ("condition_key", "\udc00"),
        ("condition_value", "\ud800"),
        ("condition_value", "\udc00"),
    ],
)
def test_direct_requests_reject_surrogate_provenance(
    field: str,
    surrogate: str,
) -> None:
    table = RefractiveIndexTable(
        (450.0, 550.0),
        (1.50, 1.46),
        _bad_provenance(field, surrogate),
    )
    with pytest.raises(OpticalValidationError):
        IndexedSweepInput(
            (550.0,),
            (0.0,),
            "s",
            1.0,
            1.5,
            (IndexedSweepLayerInput(100.0, index_table=table),),
        )


@pytest.mark.parametrize(
    "notes",
    [
        None,
        "café 😀",
        "cafe\u0301",
        "Привет Қазақ 日本語",
    ],
    ids=["null-notes", "emoji", "combining-mark", "multilingual"],
)
def test_valid_unicode_provenance_round_trips_with_unused_knots(
    notes: str | None,
) -> None:
    source_ids = ("synthetic:é😀", "идентификатор-қазақ")
    conditions = {
        "cafe\u0301": "combining 日本語",
        "emoji": "😀",
    }
    table = RefractiveIndexTable(
        (400.0, 450.0, 550.0, 650.0, 700.0),
        (1.70, 1.50, 1.46, 1.44, 1.40),
        Provenance(
            basis=ValueBasis.SYNTHETIC,
            source_ids=source_ids,
            conditions=conditions,
            notes=notes,
        ),
        uncertainties=(None, 0.0, 0.01, None, 0.02),
    )
    record = IndexedSweepInput(
        (500.0, 600.0),
        (0.0, 45.0),
        "both",
        1.0,
        1.5,
        (IndexedSweepLayerInput(100.0, index_table=table),),
    )
    encoded = record.to_json().encode("utf-8")
    reloaded = indexed_sweep_from_json(encoded.decode("utf-8"))
    assert reloaded == record
    reloaded_table = reloaded.layers[0].index_table
    assert reloaded_table is not None
    assert reloaded_table.provenance.notes == notes
    assert reloaded_table.provenance.source_ids == source_ids
    assert dict(reloaded_table.provenance.conditions) == conditions
    assert reloaded_table.wavelengths_nm == (
        400.0,
        450.0,
        550.0,
        650.0,
        700.0,
    )
    assert reloaded_table.uncertainties == (None, 0.0, 0.01, None, 0.02)


def test_json_escaped_emoji_pair_round_trips() -> None:
    payload = base_payload()
    provenance = payload["layers"][0]["index_table"]["provenance"]  # type: ignore[index]
    assert isinstance(provenance, dict)
    provenance["notes"] = "😀"
    text = json.dumps(payload, ensure_ascii=True)
    assert "\\ud83d\\ude00" in text.lower()
    record = indexed_sweep_from_json(text)
    assert record.layers[0].index_table is not None
    assert record.layers[0].index_table.provenance.notes == "😀"
    assert record.to_json().encode("utf-8")
