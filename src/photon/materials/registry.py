"""A small in-memory material registry."""

from __future__ import annotations

from collections.abc import Iterable, Iterator

from photon.core.exceptions import MaterialValidationError
from photon.materials.schema import MaterialRecord


class MaterialRegistry:
    """Store material records by identifier without external services."""

    def __init__(self, records: Iterable[MaterialRecord] = ()) -> None:
        self._records: dict[str, MaterialRecord] = {}
        for record in records:
            self.add(record)

    def __len__(self) -> int:
        return len(self._records)

    def __iter__(self) -> Iterator[MaterialRecord]:
        return iter(self._records.values())

    def __contains__(self, material_id: object) -> bool:
        return material_id in self._records

    def add(self, record: MaterialRecord) -> None:
        """Add a record, rejecting duplicate identifiers."""
        if not isinstance(record, MaterialRecord):
            raise MaterialValidationError("record must be a MaterialRecord instance.")
        if record.material_id in self._records:
            raise MaterialValidationError(
                f"Material id {record.material_id!r} is already registered."
            )
        self._records[record.material_id] = record

    def get(self, material_id: str) -> MaterialRecord:
        """Return a record by identifier or raise ``KeyError``."""
        try:
            return self._records[material_id]
        except KeyError as exc:
            raise KeyError(f"Unknown material id: {material_id!r}") from exc

    @property
    def records(self) -> tuple[MaterialRecord, ...]:
        """Return registered records in insertion order."""
        return tuple(self._records.values())
