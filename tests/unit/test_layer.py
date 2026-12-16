"""Tests for the optical layer model."""

from __future__ import annotations

import math

import numpy as np
import pytest

from photon import LayerKind, OpticalLayer, Provenance, SpectralTransmission, Thickness
from photon.core.exceptions import LayerValidationError, OpticalValidationError


def test_layer_defaults_are_honest_about_unknown_provenance() -> None:
    layer = OpticalLayer(name="Example", transmittance=0.5)
    assert layer.id.startswith("layer-")
    assert layer.kind is LayerKind.UNSPECIFIED
    assert layer.reflectance is None
    assert layer.absorptance is None
    assert layer.thickness is None
    assert layer.thickness_nm is None
    assert layer.spectral_transmittance is None
    assert layer.material_ref is None
    assert layer.provenance == Provenance()
    assert layer.provenance.basis.value == "unknown"
    assert layer.assumptions == ()


def test_generated_layer_ids_are_unique() -> None:
    first = OpticalLayer(name="A", transmittance=0.5)
    second = OpticalLayer(name="B", transmittance=0.5)
    assert first.id != second.id


def test_layer_accepts_explicit_id_and_string_kind() -> None:
    layer = OpticalLayer(
        id="rear-polarizer",
        name="Rear polarizer",
        kind="polarizer",  # type: ignore[arg-type]
        transmittance=0.42,
    )
    assert layer.id == "rear-polarizer"
    assert layer.kind is LayerKind.POLARIZER


def test_layer_does_not_infer_missing_reflectance_or_absorptance() -> None:
    layer = OpticalLayer(name="Only T", transmittance=0.62)
    assert layer.reflectance is None
    assert layer.absorptance is None


def test_layer_accepts_complete_conservation() -> None:
    layer = OpticalLayer(
        name="Passive coating",
        transmittance=0.5,
        reflectance=0.3,
        absorptance=0.2,
    )
    assert layer.transmittance + layer.reflectance + layer.absorptance == pytest.approx(1.0)


def test_layer_accepts_partial_known_fractions_at_most_one() -> None:
    layer = OpticalLayer(
        name="Partial optical data",
        transmittance=0.6,
        reflectance=0.2,
    )
    assert layer.absorptance is None


def test_layer_rejects_conservation_violation_without_normalizing() -> None:
    with pytest.raises(OpticalValidationError, match="not normalized"):
        OpticalLayer(
            name="Inconsistent",
            transmittance=0.5,
            reflectance=0.3,
            absorptance=0.3,
        )


def test_layer_rejects_partial_sum_above_one() -> None:
    with pytest.raises(OpticalValidationError, match="exceeds 1"):
        OpticalLayer(name="Too reflective", transmittance=0.7, reflectance=0.4)


@pytest.mark.parametrize(
    "value",
    [-0.1, 1.1, math.nan, math.inf, -math.inf, True, "0.5", None],
)
def test_layer_rejects_invalid_transmittance(value: object) -> None:
    with pytest.raises(OpticalValidationError):
        OpticalLayer(name="Bad", transmittance=value)  # type: ignore[arg-type]


@pytest.mark.parametrize("value", [-0.1, 1.1, math.nan, "0.2", False])
def test_layer_rejects_invalid_reflectance_and_absorptance(value: object) -> None:
    with pytest.raises(OpticalValidationError):
        OpticalLayer(name="Bad R", transmittance=0.5, reflectance=value)  # type: ignore[arg-type]
    with pytest.raises(OpticalValidationError):
        OpticalLayer(name="Bad A", transmittance=0.5, absorptance=value)  # type: ignore[arg-type]


@pytest.mark.parametrize("name", ["", "   ", None, 9])
def test_layer_rejects_invalid_name(name: object) -> None:
    with pytest.raises(OpticalValidationError):
        OpticalLayer(name=name, transmittance=0.5)  # type: ignore[arg-type]


@pytest.mark.parametrize("layer_id", ["", "   ", 7])
def test_layer_rejects_invalid_id(layer_id: object) -> None:
    with pytest.raises(OpticalValidationError):
        OpticalLayer(name="A", transmittance=0.5, id=layer_id)  # type: ignore[arg-type]


def test_layer_rejects_unknown_kind() -> None:
    with pytest.raises(LayerValidationError, match="kind must be one of"):
        OpticalLayer(
            name="A",
            transmittance=0.5,
            kind="not_a_kind",  # type: ignore[arg-type]
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("thickness", "10 nm"),
        ("spectral_transmittance", [400, 500]),
        ("provenance", "synthetic"),
        ("material_ref", ""),
        ("assumptions", "not a list"),
    ],
)
def test_layer_rejects_wrong_optional_types(field: str, value: object) -> None:
    kwargs = {field: value}
    with pytest.raises(OpticalValidationError):
        OpticalLayer(name="A", transmittance=0.5, **kwargs)  # type: ignore[arg-type]


def test_layer_stores_thickness_spectrum_reference_and_metadata() -> None:
    spectrum = SpectralTransmission([400, 500, 600], [0.1, 0.5, 0.9])
    provenance = Provenance(
        basis="synthetic",  # type: ignore[arg-type]
        source_ids=("fixture-1",),
        conditions={"temperature": "298 K"},
        notes="Demo only.",
    )
    layer = OpticalLayer(
        name="Measured-looking demo",
        transmittance=0.7,
        reflectance=0.2,
        absorptance=0.1,
        thickness=Thickness(12.5, "um"),
        spectral_transmittance=spectrum,
        material_ref="material-1",
        provenance=provenance,
        assumptions=("Illustrative.",),
    )
    assert layer.thickness_nm == 12500.0
    assert layer.spectral_transmittance is spectrum
    assert layer.material_ref == "material-1"
    assert layer.provenance.source_ids == ("fixture-1",)
    assert layer.assumptions == ("Illustrative.",)


def test_layer_accepts_zero_and_one_transmittance() -> None:
    assert OpticalLayer(name="Zero", transmittance=0.0).transmittance == 0.0
    assert OpticalLayer(name="One", transmittance=1).transmittance == 1.0


def test_layer_does_not_mutate_spectral_arrays() -> None:
    wavelengths = np.array([400.0, 500.0])
    values = np.array([0.5, 0.5])
    spectrum = SpectralTransmission(wavelengths, values)
    layer = OpticalLayer(name="A", transmittance=0.5, spectral_transmittance=spectrum)
    assert layer.spectral_transmittance is not None
    with pytest.raises(ValueError):
        layer.spectral_transmittance.transmittance[0] = 0.1
