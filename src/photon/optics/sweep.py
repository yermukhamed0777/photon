"""Bounded thin-film wavelength and angle sweeps over the oblique model."""

from __future__ import annotations

import itertools
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType

from photon.core.exceptions import OpticalValidationError
from photon.optics.oblique import thinfilm_oblique
from photon.optics.thinfilm import _validated_layers
from photon.validation.checks import require_finite, validate_positive

__all__ = [
    "MAX_LAYERS",
    "MAX_ROWS",
    "ThinFilmSweepResult",
    "ThinFilmSweepRow",
    "sweep_thinfilm",
]

MAX_LAYERS = 256
MAX_ROWS = 4096
MODEL_NAME = "photon.optics.thinfilm_oblique"
RESULT_BASIS = "simulation"
UNITS = MappingProxyType(
    {
        "wavelength_nm": "nm",
        "thickness_nm": "nm",
        "angle_deg": "deg",
        "reflectance": "1",
        "transmittance": "1",
    }
)
ASSUMPTIONS = (
    "Refractive indices and layer thicknesses are constant across the sweep.",
    "Layers are lossless, nonmagnetic, real-index, propagating-wave structures.",
    "Results are simulation outputs only; no photometric, electrical, or experimental claims.",
)


@dataclass(frozen=True)
class ThinFilmSweepRow:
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
class ThinFilmSweepResult:
    """Typed inputs and rows for one bounded sweep."""

    wavelength_nm: tuple[float, ...]
    angle_deg: tuple[float, ...]
    layers: tuple[tuple[float, float], ...]
    polarization: str
    n_incident: float
    n_substrate: float
    rows: tuple[ThinFilmSweepRow, ...]

    @property
    def row_count(self) -> int:
        return len(self.rows)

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
                "layers": [{"n": n, "thickness_nm": thickness} for n, thickness in self.layers],
            },
            "row_count": self.row_count,
            "rows": [row.to_dict() for row in self.rows],
        }


def _bounded_ordered_values(
    values: object,
    maximum: int,
    name: str,
) -> tuple[object, ...]:
    if isinstance(values, (str, bytes, Mapping, set, frozenset)) or not isinstance(
        values,
        Iterable,
    ):
        raise OpticalValidationError(
            f"{name} must be an ordered iterable; got {type(values).__name__}."
        )
    items = tuple(itertools.islice(values, maximum + 1))
    if len(items) > maximum:
        raise OpticalValidationError(f"{name} exceeds the supported limit of {maximum} values.")
    return items


def _bounded_layers(layers: object) -> tuple[tuple[float, float], ...]:
    if isinstance(layers, (str, bytes, Mapping, set, frozenset)) or not isinstance(
        layers,
        Iterable,
    ):
        return _validated_layers(layers)
    bounded = tuple(itertools.islice(layers, MAX_LAYERS + 1))
    if len(bounded) > MAX_LAYERS:
        raise OpticalValidationError(f"layers must contain at most {MAX_LAYERS} films.")
    return _validated_layers(bounded)


def _validated_wavelengths(
    values: object,
    maximum: int,
) -> tuple[float, ...]:
    items = _bounded_ordered_values(values, maximum, "wavelength_nm")
    if not items:
        raise OpticalValidationError("wavelength_nm must not be empty.")
    return tuple(
        validate_positive(value, f"wavelength_nm[{index}]") for index, value in enumerate(items)
    )


def _validated_angles(
    values: object,
    maximum: int,
) -> tuple[float, ...]:
    items = _bounded_ordered_values(values, maximum, "angle_deg")
    if not items:
        raise OpticalValidationError("angle_deg must not be empty.")
    validated: list[float] = []
    for index, value in enumerate(items):
        angle = require_finite(value, f"angle_deg[{index}]")
        if angle < 0.0 or angle >= 90.0:
            raise OpticalValidationError(f"angle_deg[{index}] must be in [0, 90); got {angle!r}.")
        validated.append(angle)
    return tuple(validated)


def sweep_thinfilm(
    wavelength_nm: Iterable[float],
    angle_deg: Iterable[float],
    layers: Iterable[tuple[float, float]] = (),
    *,
    polarization: str,
    n_incident: float,
    n_substrate: float,
) -> ThinFilmSweepResult:
    """Run a bounded, ordered s/p sweep using ``thinfilm_oblique`` for every row.

    Wavelengths are the outer axis, angles are next, and ``both`` polarization
    yields s then p for each pair. Input order and duplicates are preserved.
    One-shot iterables are materialized once under the ``MAX_LAYERS`` and
    ``MAX_ROWS`` bounds before any solver call. Layers remain ordered and
    unordered layer containers remain rejected.

    A solver failure raises ``OpticalValidationError`` with a one-based case
    index, wavelength, angle, and polarization. No partial result is returned.
    """
    if not isinstance(polarization, str) or polarization not in ("s", "p", "both"):
        raise OpticalValidationError("polarization must be exactly 's', 'p', or 'both'.")
    validated_n_incident = validate_positive(n_incident, "n_incident")
    validated_n_substrate = validate_positive(n_substrate, "n_substrate")
    validated_layers = _bounded_layers(layers)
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

    rows: list[ThinFilmSweepRow] = []
    case_index = 1
    for wavelength in wavelengths:
        for angle in angles:
            for channel in channels:
                try:
                    reflectance, transmittance = thinfilm_oblique(
                        wavelength,
                        validated_layers,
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
                    ThinFilmSweepRow(
                        wavelength_nm=wavelength,
                        angle_deg=angle,
                        polarization=channel,
                        reflectance=reflectance,
                        transmittance=transmittance,
                    )
                )
                case_index += 1

    return ThinFilmSweepResult(
        wavelength_nm=wavelengths,
        angle_deg=angles,
        layers=validated_layers,
        polarization=polarization,
        n_incident=validated_n_incident,
        n_substrate=validated_n_substrate,
        rows=tuple(rows),
    )
