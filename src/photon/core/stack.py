"""Ordered optical stack, scalar transmission results, and comparisons."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from photon.core.exceptions import StackValidationError
from photon.core.layer import OpticalLayer
from photon.optics.scalar import (
    SCALAR_MODEL_ASSUMPTIONS,
    SCALAR_MODEL_ID,
    cumulative_transmissions,
    scalar_transmission,
)
from photon.validation.checks import (
    require_non_empty_string,
    validate_string_sequence,
)


@dataclass(frozen=True)
class LayerTransmissionStage:
    """The cumulative scalar transmission after one layer."""

    layer_id: str
    layer_name: str
    layer_transmittance: float
    cumulative_transmittance: float

    def to_dict(self) -> dict[str, object]:
        return {
            "layer_id": self.layer_id,
            "layer_name": self.layer_name,
            "layer_transmittance": self.layer_transmittance,
            "cumulative_transmittance": self.cumulative_transmittance,
        }


@dataclass(frozen=True)
class TransmissionResult:
    """Result of the explicitly single-pass scalar stack calculation."""

    total_transmittance: float
    stages: tuple[LayerTransmissionStage, ...]
    model: str = SCALAR_MODEL_ID
    assumptions: tuple[str, ...] = SCALAR_MODEL_ASSUMPTIONS

    @property
    def layer_count(self) -> int:
        return len(self.stages)

    def to_dict(self) -> dict[str, object]:
        return {
            "model": self.model,
            "total_transmittance": self.total_transmittance,
            "layer_count": self.layer_count,
            "stages": [stage.to_dict() for stage in self.stages],
            "assumptions": list(self.assumptions),
        }


@dataclass(frozen=True)
class StackComparison:
    """Numerical comparison of two stacks plus their layer-set differences."""

    baseline_total_transmittance: float
    modified_total_transmittance: float
    absolute_difference: float
    relative_change: float | None
    transmission_ratio: float | None
    added_layer_ids: tuple[str, ...]
    removed_layer_ids: tuple[str, ...]
    changed_layer_ids: tuple[str, ...]
    model: str = SCALAR_MODEL_ID

    def to_dict(self) -> dict[str, object]:
        return {
            "model": self.model,
            "baseline_total_transmittance": self.baseline_total_transmittance,
            "modified_total_transmittance": self.modified_total_transmittance,
            "absolute_difference": self.absolute_difference,
            "relative_change": self.relative_change,
            "transmission_ratio": self.transmission_ratio,
            "added_layer_ids": list(self.added_layer_ids),
            "removed_layer_ids": list(self.removed_layer_ids),
            "changed_layer_ids": list(self.changed_layer_ids),
        }


class OpticalStack:
    """An ordered, mutable collection of uniquely identified optical layers."""

    def __init__(
        self,
        layers: Iterable[OpticalLayer] = (),
        *,
        name: str | None = None,
        description: str | None = None,
        assumptions: Iterable[str] = (),
    ) -> None:
        if name is not None:
            require_non_empty_string(name, "name")
        if description is not None:
            require_non_empty_string(description, "description")
        self.name = name
        self.description = description
        self.assumptions = validate_string_sequence(assumptions, "assumptions")
        self._layers: list[OpticalLayer] = []
        for layer in layers:
            self.add_layer(layer)

    @property
    def layers(self) -> tuple[OpticalLayer, ...]:
        """Return the layers in order as an immutable snapshot."""
        return tuple(self._layers)

    def __len__(self) -> int:
        return len(self._layers)

    def __iter__(self) -> Iterator[OpticalLayer]:
        return iter(self._layers)

    def _index_of(self, layer_id: str) -> int:
        if not isinstance(layer_id, str) or not layer_id:
            raise StackValidationError("layer_id must be a non-empty string.")
        for index, layer in enumerate(self._layers):
            if layer.id == layer_id:
                return index
        raise StackValidationError(f"Layer id {layer_id!r} was not found in the stack.")

    def get_layer(self, layer_id: str) -> OpticalLayer:
        """Return a layer by identifier or raise ``StackValidationError``."""
        return self._layers[self._index_of(layer_id)]

    def add_layer(self, layer: OpticalLayer) -> OpticalStack:
        """Append a layer, rejecting duplicate identifiers."""
        if not isinstance(layer, OpticalLayer):
            raise StackValidationError("layer must be an OpticalLayer instance.")
        if any(existing.id == layer.id for existing in self._layers):
            raise StackValidationError(
                f"Layer id {layer.id!r} is already present; identifiers must be unique."
            )
        self._layers.append(layer)
        return self

    def remove_layer(self, layer_id: str) -> OpticalLayer:
        """Remove and return a layer by identifier."""
        index = self._index_of(layer_id)
        return self._layers.pop(index)

    def replace_layer(self, layer_id: str, layer: OpticalLayer) -> OpticalStack:
        """Replace a layer at its existing position.

        The replacement may have a different identifier, but that identifier
        must not collide with any other layer in the stack.
        """
        if not isinstance(layer, OpticalLayer):
            raise StackValidationError("layer must be an OpticalLayer instance.")
        index = self._index_of(layer_id)
        if layer.id != layer_id and any(
            existing.id == layer.id and existing.id != layer_id for existing in self._layers
        ):
            raise StackValidationError(
                f"Layer id {layer.id!r} is already present; identifiers must be unique."
            )
        self._layers[index] = layer
        return self

    def calculate_transmission(self) -> TransmissionResult:
        """Multiply scalar layer transmittances in order."""
        transmittances = [layer.transmittance for layer in self._layers]
        cumulative = cumulative_transmissions(transmittances)
        total = scalar_transmission(transmittances)
        stages = tuple(
            LayerTransmissionStage(
                layer_id=layer.id,
                layer_name=layer.name,
                layer_transmittance=layer.transmittance,
                cumulative_transmittance=running,
            )
            for layer, running in zip(self._layers, cumulative, strict=True)
        )
        return TransmissionResult(total_transmittance=total, stages=stages)

    def compare(self, other: OpticalStack) -> StackComparison:
        """Compare this stack (baseline) with another (modified) configuration."""
        if not isinstance(other, OpticalStack):
            raise StackValidationError("other must be an OpticalStack instance.")
        baseline = self.calculate_transmission().total_transmittance
        modified = other.calculate_transmission().total_transmittance
        absolute_difference = modified - baseline
        if baseline == 0.0:
            relative_change = None
            transmission_ratio = None
        else:
            relative_change = (modified - baseline) / baseline
            transmission_ratio = modified / baseline

        baseline_by_id = {layer.id: layer for layer in self._layers}
        modified_by_id = {layer.id: layer for layer in other._layers}
        return StackComparison(
            baseline_total_transmittance=baseline,
            modified_total_transmittance=modified,
            absolute_difference=absolute_difference,
            relative_change=relative_change,
            transmission_ratio=transmission_ratio,
            added_layer_ids=tuple(
                layer.id for layer in other._layers if layer.id not in baseline_by_id
            ),
            removed_layer_ids=tuple(
                layer.id for layer in self._layers if layer.id not in modified_by_id
            ),
            changed_layer_ids=tuple(
                layer.id
                for layer in self._layers
                if layer.id in modified_by_id and layer != modified_by_id[layer.id]
            ),
        )

    def to_dict(self) -> dict[str, object]:
        """Return the versioned JSON representation."""
        from photon.io.json_io import stack_to_dict

        return stack_to_dict(self)

    def to_json(self, *, indent: int | None = 2) -> str:
        """Render the stack as JSON."""
        from photon.io.json_io import stack_to_json

        return stack_to_json(self, indent=indent)

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> OpticalStack:
        """Parse a versioned stack payload."""
        from photon.io.json_io import stack_from_dict

        return stack_from_dict(payload)

    @classmethod
    def from_json(cls, text: str) -> OpticalStack:
        """Parse a versioned stack from JSON text."""
        from photon.io.json_io import stack_from_json

        return stack_from_json(text)

    @classmethod
    def load(cls, path: str | Path) -> OpticalStack:
        """Load a stack from a UTF-8 JSON file."""
        from photon.io.json_io import load_stack_file

        return load_stack_file(path)

    def save(self, path: str | Path, *, indent: int | None = 2) -> None:
        """Write the stack to a UTF-8 JSON file with LF newlines."""
        from photon.io.json_io import save_stack_file

        save_stack_file(self, path, indent=indent)
