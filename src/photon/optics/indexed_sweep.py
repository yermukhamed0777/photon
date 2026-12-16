"""Bounded s/p sweep with constant or wavelength-dependent film indices."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

from photon.core.exceptions import OpticalValidationError, SpectralRangeError
from photon.materials.refractive_index import RefractiveIndexTable
from photon.optics.oblique import thinfilm_oblique
from photon.optics.sweep import (
    MAX_LAYERS,
    MAX_ROWS,
    _bounded_ordered_values,
    _validated_angles,
    _validated_wavelengths,
)
from photon.validation.checks import require_finite, validate_positive

__all__ = [
    "IndexedThinFilmLayer",
    "IndexedThinFilmSweepResult",
    "IndexedThinFilmSweepRow",
    "ResolvedFilmIndex",
    "ResolvedWavelengthIndex",
    "sweep_indexed_thinfilm",
]

MODEL_NAME = "photon.optics.indexed_thinfilm_oblique"
RESULT_BASIS = "simulation"
UNITS = MappingProxyType(
    {
        "wavelength_nm": "nm",
        "thickness_nm": "nm",
        "angle_deg": "deg",
        "refractive_index": "1",
        "reflectance": "1",
        "transmittance": "1",
    }
)
ASSUMPTIONS = (
    "Film refractive indices are resolved from supplied constant or tabulated "
    "values at each requested wavelength.",
    "Layer thicknesses are constant across the sweep.",
    "Layers are lossless, nonmagnetic, real-index, propagating-wave structures.",
    "Interpolated film indices are linear estimates between table knots; uncertainty "
    "is not propagated.",
    "Supplying real refractive indices alone does not model absorption; extinction "
    "would require a complex-index model.",
    "Results are simulation outputs only; no photometric, electrical, or experimental claims.",
)


@dataclass(frozen=True)
class IndexedThinFilmLayer:
    """One ordered film with a constant or tabulated real refractive index."""

    refractive_index: float | RefractiveIndexTable
    thickness_nm: float


@dataclass(frozen=True)
class ResolvedFilmIndex:
    """One film index resolved at one wavelength."""

    layer_index: int
    refractive_index: float
    is_interpolated: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "layer_index": self.layer_index,
            "refractive_index": self.refractive_index,
            "is_interpolated": self.is_interpolated,
        }


@dataclass(frozen=True)
class ResolvedWavelengthIndex:
    """All film indices resolved for one wavelength, shared across angles."""

    wavelength_nm: float
    layers: tuple[ResolvedFilmIndex, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "wavelength_nm": self.wavelength_nm,
            "layers": [layer.to_dict() for layer in self.layers],
        }


@dataclass(frozen=True)
class IndexedThinFilmSweepRow:
    """One wavelength, angle, and polarization result."""

    wavelength_nm: float
    angle_deg: float
    polarization: str
    reflectance: float
    transmittance: float

    def to_dict(self) -> dict[str, object]:
        return {
            "wavelength_nm": self.wavelength_nm,
            "angle_deg": self.angle_deg,
            "polarization": self.polarization,
            "reflectance": self.reflectance,
            "transmittance": self.transmittance,
        }


@dataclass(frozen=True)
class IndexedThinFilmSweepResult:
    """Typed result for one indexed sweep, distinct from constant-index results."""

    wavelength_nm: tuple[float, ...]
    angle_deg: tuple[float, ...]
    layers: tuple[IndexedThinFilmLayer, ...]
    polarization: str
    n_incident: float
    n_substrate: float
    resolved_indices: tuple[ResolvedWavelengthIndex, ...]
    rows: tuple[IndexedThinFilmSweepRow, ...]

    @property
    def row_count(self) -> int:
        return len(self.rows)

    @property
    def model(self) -> str:
        return MODEL_NAME

    @property
    def result_basis(self) -> str:
        return RESULT_BASIS

    @property
    def units(self) -> Mapping[str, str]:
        return UNITS

    @property
    def assumptions(self) -> tuple[str, ...]:
        return ASSUMPTIONS

    def to_dict(self) -> dict[str, object]:
        return {
            "model": MODEL_NAME,
            "result_basis": RESULT_BASIS,
            "units": dict(UNITS),
            "assumptions": list(ASSUMPTIONS),
            "inputs": {
                "wavelength_nm": list(self.wavelength_nm),
                "angle_deg": list(self.angle_deg),
                "polarization": self.polarization,
                "n_incident": self.n_incident,
                "n_substrate": self.n_substrate,
                "layers": [_layer_to_dict(layer, index) for index, layer in enumerate(self.layers)],
            },
            "resolved_indices": [resolved.to_dict() for resolved in self.resolved_indices],
            "row_count": self.row_count,
            "rows": [row.to_dict() for row in self.rows],
        }


def _layer_to_dict(layer: IndexedThinFilmLayer, index: int) -> dict[str, object]:
    if isinstance(layer.refractive_index, RefractiveIndexTable):
        return {
            "layer_index": index,
            "thickness_nm": layer.thickness_nm,
            "index_source": "table",
            "provenance": layer.refractive_index.provenance.to_dict(),
        }
    return {
        "layer_index": index,
        "thickness_nm": layer.thickness_nm,
        "index_source": "constant",
        "refractive_index": layer.refractive_index,
    }


def _validated_indexed_layers(
    layers: object,
) -> tuple[IndexedThinFilmLayer, ...]:
    items = _bounded_ordered_values(layers, MAX_LAYERS, "layers")
    validated: list[IndexedThinFilmLayer] = []
    for index, pair in enumerate(items):
        if (
            isinstance(pair, (str, bytes, Mapping, set, frozenset))
            or not isinstance(pair, Sequence)
            or len(pair) != 2
        ):
            raise OpticalValidationError(
                f"layers[{index}] must be a two-element "
                "(refractive index or table, thickness_nm) sequence."
            )
        source = pair[0]
        if isinstance(source, RefractiveIndexTable):
            refractive_index: float | RefractiveIndexTable = source
        else:
            refractive_index = validate_positive(
                source,
                f"layers[{index}][0] (refractive index)",
            )
        thickness = require_finite(
            pair[1],
            f"layers[{index}][1] (thickness_nm)",
        )
        if thickness < 0.0:
            raise OpticalValidationError(
                f"layers[{index}][1] (thickness_nm) must be non-negative; got {thickness!r}."
            )
        validated.append(
            IndexedThinFilmLayer(
                refractive_index=refractive_index,
                thickness_nm=thickness,
            )
        )
    return tuple(validated)


def _preflight_resolved_indices(
    wavelengths: tuple[float, ...],
    layers: tuple[IndexedThinFilmLayer, ...],
) -> tuple[ResolvedWavelengthIndex, ...]:
    resolved_wavelengths: list[ResolvedWavelengthIndex] = []
    for wavelength in wavelengths:
        layer_values: list[ResolvedFilmIndex] = []
        for layer_index, layer in enumerate(layers):
            source = layer.refractive_index
            if isinstance(source, RefractiveIndexTable):
                try:
                    resolved = source.value_at(wavelength)
                except SpectralRangeError as exc:
                    raise SpectralRangeError(
                        f"Layer {layer_index} refractive-index table does not cover "
                        f"wavelength_nm={wavelength:g}: {exc}"
                    ) from exc
                layer_values.append(
                    ResolvedFilmIndex(
                        layer_index=layer_index,
                        refractive_index=float(resolved),
                        is_interpolated=resolved.is_interpolated,
                    )
                )
            else:
                layer_values.append(
                    ResolvedFilmIndex(
                        layer_index=layer_index,
                        refractive_index=source,
                        is_interpolated=False,
                    )
                )
        resolved_wavelengths.append(
            ResolvedWavelengthIndex(
                wavelength_nm=wavelength,
                layers=tuple(layer_values),
            )
        )
    return tuple(resolved_wavelengths)


def sweep_indexed_thinfilm(
    wavelength_nm: Iterable[float],
    angle_deg: Iterable[float],
    layers: Iterable[tuple[float | RefractiveIndexTable, float]] = (),
    *,
    polarization: str,
    n_incident: float,
    n_substrate: float,
) -> IndexedThinFilmSweepResult:
    """Run a bounded ordered sweep with constant or tabulated film indices.

    All film-index tables are preflighted at every requested wavelength before
    any solver call. Resolution is shared across angle and polarization rows.
    Rows remain wavelength-outer, angle-next, then s/p. A table-domain failure
    identifies the layer and wavelength; a solver failure includes the one-based
    case index. No partial result is returned.
    """
    if not isinstance(polarization, str) or polarization not in ("s", "p", "both"):
        raise OpticalValidationError("polarization must be exactly 's', 'p', or 'both'.")
    validated_n_incident = validate_positive(n_incident, "n_incident")
    validated_n_substrate = validate_positive(n_substrate, "n_substrate")
    validated_layers = _validated_indexed_layers(layers)
    channels = ("s", "p") if polarization == "both" else (polarization,)
    channels_count = len(channels)
    wavelengths = _validated_wavelengths(
        wavelength_nm,
        MAX_ROWS // channels_count,
    )
    max_angles = MAX_ROWS // (len(wavelengths) * channels_count)
    angles = _validated_angles(angle_deg, max_angles)
    row_count = len(wavelengths) * len(angles) * channels_count
    if row_count > MAX_ROWS:
        raise OpticalValidationError(
            f"The sweep would produce {row_count} rows; the limit is {MAX_ROWS}."
        )

    resolved_indices = _preflight_resolved_indices(wavelengths, validated_layers)
    rows: list[IndexedThinFilmSweepRow] = []
    case_index = 1
    for wavelength_index, wavelength in enumerate(wavelengths):
        resolved = resolved_indices[wavelength_index]
        solver_layers = tuple(
            (resolved_layer.refractive_index, layer.thickness_nm)
            for resolved_layer, layer in zip(
                resolved.layers,
                validated_layers,
                strict=True,
            )
        )
        for angle in angles:
            for channel in channels:
                try:
                    reflectance, transmittance = thinfilm_oblique(
                        wavelength,
                        solver_layers,
                        angle_deg=angle,
                        polarization=channel,
                        n_incident=validated_n_incident,
                        n_substrate=validated_n_substrate,
                    )
                except OpticalValidationError as exc:
                    raise OpticalValidationError(
                        f"Sweep case {case_index} (wavelength_nm={wavelength:g}, "
                        f"angle_deg={angle:g}, polarization={channel}) failed: {exc}"
                    ) from exc
                rows.append(
                    IndexedThinFilmSweepRow(
                        wavelength_nm=wavelength,
                        angle_deg=angle,
                        polarization=channel,
                        reflectance=reflectance,
                        transmittance=transmittance,
                    )
                )
                case_index += 1

    return IndexedThinFilmSweepResult(
        wavelength_nm=wavelengths,
        angle_deg=angles,
        layers=validated_layers,
        polarization=polarization,
        n_incident=validated_n_incident,
        n_substrate=validated_n_substrate,
        resolved_indices=resolved_indices,
        rows=tuple(rows),
    )
