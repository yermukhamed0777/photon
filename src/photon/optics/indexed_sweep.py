"""Bounded s/p sweep with constant or wavelength-dependent film indices."""

from __future__ import annotations

import math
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
    "IndexedThinFilmUncertaintyResult",
    "IndexedThinFilmUncertaintyRow",
    "MAX_UNCERTAINTY_CASES",
    "ResolvedFilmIndex",
    "ResolvedUncertaintyFilmIndex",
    "ResolvedUncertaintyWavelengthIndex",
    "ResolvedWavelengthIndex",
    "UNCERTAINTY_ASSUMPTIONS",
    "UNCERTAINTY_PROPAGATION_METHOD",
    "sweep_indexed_thinfilm",
    "sweep_indexed_thinfilm_uncertainty",
]

MODEL_NAME = "photon.optics.indexed_thinfilm_oblique"
RESULT_BASIS = "simulation"
UNCERTAINTY_PROPAGATION_METHOD = "bounded-one-at-a-time-index-perturbation"
MAX_UNCERTAINTY_CASES = 4096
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
UNCERTAINTY_ASSUMPTIONS = ASSUMPTIONS + (
    "Index uncertainty is propagated by a bounded one-at-a-time perturbation: for each "
    "layer and wavelength with a resolved positive absolute uncertainty u_j, reflectance "
    "and transmittance are recomputed at n_j + u_j and n_j - u_j with all other layers "
    "held at nominal; n_j - u_j must remain strictly positive.",
    "Delta R and Delta T are the maximum absolute deviation from the nominal result over "
    "those one-at-a-time perturbations and over all requested angles and polarizations.",
    "Layer perturbations are not combined jointly, and index uncertainty is not treated "
    "as a probability distribution; the result is a deterministic sensitivity bound, not "
    "a statistical confidence interval, manufacturing yield, or experimental validation.",
    "Missing uncertainty (None) contributes no perturbation and is never fabricated; "
    "constant-index layers carry no uncertainty.",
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


@dataclass(frozen=True)
class ResolvedUncertaintyFilmIndex:
    """One resolved film index with its absolute uncertainty (or ``None``)."""

    layer_index: int
    refractive_index: float
    uncertainty: float | None
    is_interpolated: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "layer_index": self.layer_index,
            "refractive_index": self.refractive_index,
            "uncertainty": self.uncertainty,
            "is_interpolated": self.is_interpolated,
        }


@dataclass(frozen=True)
class ResolvedUncertaintyWavelengthIndex:
    """All resolved film indices and uncertainties for one wavelength."""

    wavelength_nm: float
    layers: tuple[ResolvedUncertaintyFilmIndex, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "wavelength_nm": self.wavelength_nm,
            "layers": [layer.to_dict() for layer in self.layers],
        }


@dataclass(frozen=True)
class IndexedThinFilmUncertaintyRow:
    """One nominal power result plus one-at-a-time index-uncertainty deviation bounds."""

    wavelength_nm: float
    angle_deg: float
    polarization: str
    reflectance: float
    transmittance: float
    reflectance_delta: float
    transmittance_delta: float

    @property
    def reflectance_upper(self) -> float:
        """Upper reflectance bound clipped to the physical [0, 1] interval."""
        return min(1.0, self.reflectance + self.reflectance_delta)

    @property
    def reflectance_lower(self) -> float:
        """Lower reflectance bound clipped to the physical [0, 1] interval."""
        return max(0.0, self.reflectance - self.reflectance_delta)

    @property
    def transmittance_upper(self) -> float:
        """Upper transmittance bound clipped to the physical [0, 1] interval."""
        return min(1.0, self.transmittance + self.transmittance_delta)

    @property
    def transmittance_lower(self) -> float:
        """Lower transmittance bound clipped to the physical [0, 1] interval."""
        return max(0.0, self.transmittance - self.transmittance_delta)

    def to_dict(self) -> dict[str, object]:
        return {
            "wavelength_nm": self.wavelength_nm,
            "angle_deg": self.angle_deg,
            "polarization": self.polarization,
            "reflectance": self.reflectance,
            "transmittance": self.transmittance,
            "reflectance_delta": self.reflectance_delta,
            "transmittance_delta": self.transmittance_delta,
            "reflectance_interval": [self.reflectance_lower, self.reflectance_upper],
            "transmittance_interval": [self.transmittance_lower, self.transmittance_upper],
        }


@dataclass(frozen=True)
class IndexedThinFilmUncertaintyResult:
    """Explicitly labeled result of an uncertainty-aware indexed sweep."""

    wavelength_nm: tuple[float, ...]
    angle_deg: tuple[float, ...]
    layers: tuple[IndexedThinFilmLayer, ...]
    polarization: str
    n_incident: float
    n_substrate: float
    resolved_indices: tuple[ResolvedUncertaintyWavelengthIndex, ...]
    rows: tuple[IndexedThinFilmUncertaintyRow, ...]
    perturbation_case_count: int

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
    def propagation_method(self) -> str:
        return UNCERTAINTY_PROPAGATION_METHOD

    @property
    def units(self) -> Mapping[str, str]:
        return UNITS

    @property
    def assumptions(self) -> tuple[str, ...]:
        return UNCERTAINTY_ASSUMPTIONS

    def to_dict(self) -> dict[str, object]:
        return {
            "model": MODEL_NAME,
            "result_basis": RESULT_BASIS,
            "propagation_method": UNCERTAINTY_PROPAGATION_METHOD,
            "units": dict(UNITS),
            "assumptions": list(UNCERTAINTY_ASSUMPTIONS),
            "inputs": {
                "wavelength_nm": list(self.wavelength_nm),
                "angle_deg": list(self.angle_deg),
                "polarization": self.polarization,
                "n_incident": self.n_incident,
                "n_substrate": self.n_substrate,
                "layers": [_layer_to_dict(layer, index) for index, layer in enumerate(self.layers)],
            },
            "resolved_indices": [resolved.to_dict() for resolved in self.resolved_indices],
            "perturbation_case_count": self.perturbation_case_count,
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


def _validated_sweep_setup(
    wavelength_nm: Iterable[float],
    angle_deg: Iterable[float],
    layers: Iterable[tuple[float | RefractiveIndexTable, float]],
    *,
    polarization: str,
    n_incident: float,
    n_substrate: float,
) -> tuple[
    tuple[float, ...],
    tuple[float, ...],
    tuple[IndexedThinFilmLayer, ...],
    tuple[str, ...],
    float,
    float,
]:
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
    return (
        wavelengths,
        angles,
        validated_layers,
        channels,
        validated_n_incident,
        validated_n_substrate,
    )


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
    (
        wavelengths,
        angles,
        validated_layers,
        channels,
        validated_n_incident,
        validated_n_substrate,
    ) = _validated_sweep_setup(
        wavelength_nm,
        angle_deg,
        layers,
        polarization=polarization,
        n_incident=n_incident,
        n_substrate=n_substrate,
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


def _preflight_uncertainty_indices(
    wavelengths: tuple[float, ...],
    layers: tuple[IndexedThinFilmLayer, ...],
) -> tuple[ResolvedUncertaintyWavelengthIndex, ...]:
    """Resolve every film index and its uncertainty, validating perturbations."""
    resolved_wavelengths: list[ResolvedUncertaintyWavelengthIndex] = []
    for wavelength in wavelengths:
        layer_values: list[ResolvedUncertaintyFilmIndex] = []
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
                index_value = float(resolved)
                uncertainty = resolved.uncertainty
                is_interpolated = resolved.is_interpolated
            else:
                index_value = source
                uncertainty = None
                is_interpolated = False
            if uncertainty is not None:
                upper = index_value + uncertainty
                lower = index_value - uncertainty
                if not (math.isfinite(upper) and math.isfinite(lower)):
                    raise OpticalValidationError(
                        f"Layer {layer_index} uncertainty at wavelength_nm={wavelength:g} "
                        "produces a non-finite perturbed refractive index."
                    )
                if lower <= 0.0:
                    raise OpticalValidationError(
                        f"Layer {layer_index} uncertainty at wavelength_nm={wavelength:g} "
                        "produces a non-positive lower refractive index (n - u <= 0)."
                    )
            layer_values.append(
                ResolvedUncertaintyFilmIndex(
                    layer_index=layer_index,
                    refractive_index=index_value,
                    uncertainty=uncertainty,
                    is_interpolated=is_interpolated,
                )
            )
        resolved_wavelengths.append(
            ResolvedUncertaintyWavelengthIndex(
                wavelength_nm=wavelength,
                layers=tuple(layer_values),
            )
        )
    return tuple(resolved_wavelengths)


def _solve_uncertainty_case(
    wavelength: float,
    solver_layers: tuple[tuple[float, float], ...],
    angle: float,
    channel: str,
    n_incident: float,
    n_substrate: float,
    label: str,
) -> tuple[float, float]:
    try:
        return thinfilm_oblique(
            wavelength,
            solver_layers,
            angle_deg=angle,
            polarization=channel,
            n_incident=n_incident,
            n_substrate=n_substrate,
        )
    except OpticalValidationError as exc:
        raise OpticalValidationError(f"{label} failed: {exc}") from exc


def sweep_indexed_thinfilm_uncertainty(
    wavelength_nm: Iterable[float],
    angle_deg: Iterable[float],
    layers: Iterable[tuple[float | RefractiveIndexTable, float]] = (),
    *,
    polarization: str,
    n_incident: float,
    n_substrate: float,
) -> IndexedThinFilmUncertaintyResult:
    """Run a bounded sweep with deterministic one-at-a-time index-uncertainty bands.

    Nominal ``(R, T)`` are computed exactly as in :func:`sweep_indexed_thinfilm`.
    For each layer and wavelength with a resolved positive absolute uncertainty
    ``u_j``, the solver is evaluated again at ``n_j + u_j`` and ``n_j - u_j``
    while holding all other layers at nominal. The reported ``reflectance_delta``
    and ``transmittance_delta`` are the maximum absolute deviations from nominal
    over these perturbations and over all requested angles and polarizations.

    This is a deterministic sensitivity bound under the supplied index
    uncertainties, not a statistical confidence interval, manufacturing yield,
    joint worst-case analysis, or experimental validation. All table domains,
    perturbation positivity, and the work cap are preflighted before any solve;
    no partial result is returned. See ADR 0018.
    """
    (
        wavelengths,
        angles,
        validated_layers,
        channels,
        validated_n_incident,
        validated_n_substrate,
    ) = _validated_sweep_setup(
        wavelength_nm,
        angle_deg,
        layers,
        polarization=polarization,
        n_incident=n_incident,
        n_substrate=n_substrate,
    )
    resolved_indices = _preflight_uncertainty_indices(wavelengths, validated_layers)

    perturbations_by_wavelength: list[list[tuple[int, float, float]]] = []
    for resolved in resolved_indices:
        wavelength_perturbations: list[tuple[int, float, float]] = []
        for layer_value in resolved.layers:
            uncertainty = layer_value.uncertainty
            if uncertainty is not None and uncertainty > 0.0:
                wavelength_perturbations.append(
                    (
                        layer_value.layer_index,
                        layer_value.refractive_index - uncertainty,
                        layer_value.refractive_index + uncertainty,
                    )
                )
        perturbations_by_wavelength.append(wavelength_perturbations)
    angle_channel_count = len(angles) * len(channels)
    perturbation_case_count = (
        sum(len(items) for items in perturbations_by_wavelength) * 2 * angle_channel_count
    )
    if perturbation_case_count > MAX_UNCERTAINTY_CASES:
        raise OpticalValidationError(
            f"The uncertainty study would require {perturbation_case_count} perturbation "
            f"solves; the limit is {MAX_UNCERTAINTY_CASES}."
        )

    rows: list[IndexedThinFilmUncertaintyRow] = []
    case_index = 1
    for wavelength_index, wavelength in enumerate(wavelengths):
        resolved = resolved_indices[wavelength_index]
        nominal_layers = tuple(
            (resolved_layer.refractive_index, layer.thickness_nm)
            for resolved_layer, layer in zip(
                resolved.layers,
                validated_layers,
                strict=True,
            )
        )
        nominal_powers: list[list[tuple[float, float]]] = []
        for angle in angles:
            angle_powers: list[tuple[float, float]] = []
            for channel in channels:
                angle_powers.append(
                    _solve_uncertainty_case(
                        wavelength,
                        nominal_layers,
                        angle,
                        channel,
                        validated_n_incident,
                        validated_n_substrate,
                        f"Sweep case {case_index} (wavelength_nm={wavelength:g}, "
                        f"angle_deg={angle:g}, polarization={channel})",
                    )
                )
                case_index += 1
            nominal_powers.append(angle_powers)

        max_deltas = [[[0.0, 0.0] for _ in channels] for _ in angles]
        for layer_index, lower_index, upper_index in perturbations_by_wavelength[wavelength_index]:
            for perturbed_index in (lower_index, upper_index):
                perturbed_layers = list(nominal_layers)
                perturbed_layers[layer_index] = (
                    perturbed_index,
                    nominal_layers[layer_index][1],
                )
                candidate_layers = tuple(perturbed_layers)
                for angle_index, angle in enumerate(angles):
                    for channel_index, channel in enumerate(channels):
                        perturbed_r, perturbed_t = _solve_uncertainty_case(
                            wavelength,
                            candidate_layers,
                            angle,
                            channel,
                            validated_n_incident,
                            validated_n_substrate,
                            f"Uncertainty perturbation (wavelength_nm={wavelength:g}, "
                            f"layer={layer_index}, angle_deg={angle:g}, "
                            f"polarization={channel})",
                        )
                        nominal_r, nominal_t = nominal_powers[angle_index][channel_index]
                        slot = max_deltas[angle_index][channel_index]
                        slot[0] = max(slot[0], abs(perturbed_r - nominal_r))
                        slot[1] = max(slot[1], abs(perturbed_t - nominal_t))

        for angle_index, angle in enumerate(angles):
            for channel_index, channel in enumerate(channels):
                reflectance, transmittance = nominal_powers[angle_index][channel_index]
                delta_r, delta_t = max_deltas[angle_index][channel_index]
                rows.append(
                    IndexedThinFilmUncertaintyRow(
                        wavelength_nm=wavelength,
                        angle_deg=angle,
                        polarization=channel,
                        reflectance=reflectance,
                        transmittance=transmittance,
                        reflectance_delta=delta_r,
                        transmittance_delta=delta_t,
                    )
                )

    return IndexedThinFilmUncertaintyResult(
        wavelength_nm=wavelengths,
        angle_deg=angles,
        layers=validated_layers,
        polarization=channels[0] if len(channels) == 1 else "both",
        n_incident=validated_n_incident,
        n_substrate=validated_n_substrate,
        resolved_indices=resolved_indices,
        rows=tuple(rows),
        perturbation_case_count=perturbation_case_count,
    )
