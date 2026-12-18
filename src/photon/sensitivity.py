"""Deterministic one-film thickness sensitivity over indexed-sweep inputs."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

from photon.core.exceptions import OpticalValidationError
from photon.io.indexed_sweep import IndexedSweepInput
from photon.optics.indexed_sweep import (
    IndexedThinFilmSweepResult,
    sweep_indexed_thinfilm,
)
from photon.optics.sweep import MAX_ROWS, _bounded_ordered_values
from photon.validation.checks import require_finite

MAX_SENSITIVITY_OFFSETS = 64


__all__ = [
    "MAX_SENSITIVITY_OFFSETS",
    "SensitivityRow",
    "SensitivityStudy",
    "thickness_sensitivity",
]


@dataclass(frozen=True)
class SensitivityRow:
    """One nominal/perturbed comparison for one sweep case."""

    offset_index: int
    offset_nm: float
    nominal_thickness_nm: float
    perturbed_thickness_nm: float
    wavelength_nm: float
    angle_deg: float
    polarization: str
    nominal_reflectance: float
    nominal_transmittance: float
    perturbed_reflectance: float
    perturbed_transmittance: float
    delta_reflectance: float
    delta_transmittance: float

    def to_dict(self) -> dict[str, object]:
        return {
            "offset_index": self.offset_index,
            "offset_nm": self.offset_nm,
            "nominal_thickness_nm": self.nominal_thickness_nm,
            "perturbed_thickness_nm": self.perturbed_thickness_nm,
            "wavelength_nm": self.wavelength_nm,
            "angle_deg": self.angle_deg,
            "polarization": self.polarization,
            "nominal_reflectance": self.nominal_reflectance,
            "nominal_transmittance": self.nominal_transmittance,
            "perturbed_reflectance": self.perturbed_reflectance,
            "perturbed_transmittance": self.perturbed_transmittance,
            "delta_reflectance": self.delta_reflectance,
            "delta_transmittance": self.delta_transmittance,
        }


@dataclass(frozen=True)
class SensitivityStudy:
    """Ordered one-film sensitivity study and its maximum-reflectance case."""

    layer_index: int
    nominal_thickness_nm: float
    offset_nm: tuple[float, ...]
    nominal_row_count: int
    rows: tuple[SensitivityRow, ...]
    max_abs_reflectance_change: float
    max_abs_reflectance_change_case: SensitivityRow

    @property
    def comparison_row_count(self) -> int:
        return len(self.rows)

    def to_dict(self) -> dict[str, object]:
        return {
            "layer_index": self.layer_index,
            "nominal_thickness_nm": self.nominal_thickness_nm,
            "offset_nm": list(self.offset_nm),
            "nominal_row_count": self.nominal_row_count,
            "comparison_row_count": self.comparison_row_count,
            "rows": [row.to_dict() for row in self.rows],
            "max_abs_reflectance_change": self.max_abs_reflectance_change,
            "max_abs_reflectance_change_case": self.max_abs_reflectance_change_case.to_dict(),
        }


def _run_request(request: IndexedSweepInput) -> IndexedThinFilmSweepResult:
    return sweep_indexed_thinfilm(
        request.wavelength_nm,
        request.angle_deg,
        request.to_sweep_layers(),
        polarization=request.polarization,
        n_incident=request.n_incident,
        n_substrate=request.n_substrate,
    )


def _validate_layer_index(request: IndexedSweepInput, layer_index: object) -> int:
    if isinstance(layer_index, bool) or not isinstance(layer_index, int):
        raise OpticalValidationError("layer_index must be a zero-based integer.")
    if not 0 <= layer_index < len(request.layers):
        raise OpticalValidationError(
            f"layer_index must be between 0 and {len(request.layers) - 1}."
        )
    return layer_index


def _validate_offsets(offset_nm: object) -> tuple[float, ...]:
    raw_values = _bounded_ordered_values(
        offset_nm,
        MAX_SENSITIVITY_OFFSETS,
        "offset_nm",
    )
    if not raw_values:
        raise OpticalValidationError("offset_nm must contain at least one value.")
    offsets: list[float] = []
    for index, raw_value in enumerate(raw_values):
        if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float)):
            raise OpticalValidationError(f"offset_nm[{index}] must be a finite real number.")
        offsets.append(require_finite(raw_value, f"offset_nm[{index}]"))
    return tuple(offsets)


def thickness_sensitivity(
    request: IndexedSweepInput,
    *,
    layer_index: int,
    offset_nm: object,
) -> SensitivityStudy:
    """Compare one film's thickness offsets with an indexed-sweep nominal."""
    if not isinstance(request, IndexedSweepInput):
        raise OpticalValidationError("request must be an IndexedSweepInput instance.")
    validated_layer_index = _validate_layer_index(request, layer_index)
    offsets = _validate_offsets(offset_nm)
    nominal_thickness = request.layers[validated_layer_index].thickness_nm

    perturbed_thicknesses: list[float] = []
    for index, offset in enumerate(offsets):
        perturbed = nominal_thickness + offset
        if not math.isfinite(perturbed):
            raise OpticalValidationError(
                f"offset_nm[{index}] produces a nonfinite perturbed thickness."
            )
        if perturbed < 0.0:
            raise OpticalValidationError(
                f"offset_nm[{index}] produces a negative perturbed thickness."
            )
        perturbed_thicknesses.append(perturbed)

    total_rows = request.row_count * (1 + len(offsets))
    if total_rows > MAX_ROWS:
        raise OpticalValidationError(
            f"the sensitivity study would evaluate {total_rows} rows; the limit is {MAX_ROWS}."
        )

    perturbed_requests: list[IndexedSweepInput] = []
    for perturbed in perturbed_thicknesses:
        altered_layer = replace(
            request.layers[validated_layer_index],
            thickness_nm=perturbed,
        )
        altered_layers = (
            request.layers[:validated_layer_index]
            + (altered_layer,)
            + request.layers[validated_layer_index + 1 :]
        )
        perturbed_requests.append(replace(request, layers=altered_layers))

    nominal_result = _run_request(request)
    rows: list[SensitivityRow] = []
    max_abs_reflectance_change = -1.0
    max_case: SensitivityRow | None = None
    for offset_index, (offset, perturbed, perturbed_request) in enumerate(
        zip(offsets, perturbed_thicknesses, perturbed_requests, strict=True)
    ):
        perturbed_result = _run_request(perturbed_request)
        if len(perturbed_result.rows) != len(nominal_result.rows):
            raise OpticalValidationError(
                "the nominal and perturbed sweeps produced different row counts."
            )
        for nominal_row, perturbed_row in zip(
            nominal_result.rows,
            perturbed_result.rows,
            strict=True,
        ):
            delta_reflectance = perturbed_row.reflectance - nominal_row.reflectance
            delta_transmittance = perturbed_row.transmittance - nominal_row.transmittance
            if not (math.isfinite(delta_reflectance) and math.isfinite(delta_transmittance)):
                raise OpticalValidationError(
                    "the sensitivity study produced a nonfinite signed difference."
                )
            row = SensitivityRow(
                offset_index=offset_index,
                offset_nm=offset,
                nominal_thickness_nm=nominal_thickness,
                perturbed_thickness_nm=perturbed,
                wavelength_nm=nominal_row.wavelength_nm,
                angle_deg=nominal_row.angle_deg,
                polarization=nominal_row.polarization,
                nominal_reflectance=nominal_row.reflectance,
                nominal_transmittance=nominal_row.transmittance,
                perturbed_reflectance=perturbed_row.reflectance,
                perturbed_transmittance=perturbed_row.transmittance,
                delta_reflectance=delta_reflectance,
                delta_transmittance=delta_transmittance,
            )
            rows.append(row)
            absolute_change = abs(delta_reflectance)
            if absolute_change > max_abs_reflectance_change:
                max_abs_reflectance_change = absolute_change
                max_case = row

    if max_case is None:
        raise OpticalValidationError("the sensitivity study produced no comparison rows.")
    return SensitivityStudy(
        layer_index=validated_layer_index,
        nominal_thickness_nm=nominal_thickness,
        offset_nm=offsets,
        nominal_row_count=nominal_result.row_count,
        rows=tuple(rows),
        max_abs_reflectance_change=max_abs_reflectance_change,
        max_abs_reflectance_change_case=max_case,
    )
