"""Analytical and contract tests for the absorbing complex-index model."""

from __future__ import annotations

import cmath
import math
from collections.abc import Iterable
from typing import get_args, get_origin, get_type_hints

import pytest

from photon import Provenance, RefractiveIndexTable, ValueBasis
from photon.core.exceptions import OpticalValidationError
from photon.optics import thinfilm_absorbing, thinfilm_interference
from photon.optics.absorbing import ROUNDOFF_TOLERANCE

DESIGN_WAVELENGTH_NM = 550.0

# Synthetic documented references. These are analytical model values, not
# published material constants and not experimental measurements.
INTERFACE_N = 1.5
INTERFACE_K = 0.1
INTERFACE_R = ((INTERFACE_N - 1.0) ** 2 + INTERFACE_K**2) / (
    (INTERFACE_N + 1.0) ** 2 + INTERFACE_K**2
)
INTERFACE_T = 1.0 - INTERFACE_R

SLAB_R = 0.041389788963461606
SLAB_T = 0.7685174553764285
SLAB_A = 0.19009275566010997


def _make_real_table() -> RefractiveIndexTable:
    provenance = Provenance(
        basis=ValueBasis.SYNTHETIC,
        source_ids=("synthetic:absorbing-rejection-table",),
        conditions={"definition": "synthetic real-index table used only as a rejection fixture"},
        notes="Not measured data or a published n/k record.",
    )
    return RefractiveIndexTable((450.0, 650.0), (1.50, 1.46), provenance)


def _complex_reflection_coefficient(
    layers: list[tuple[complex, float]],
    *,
    wavelength_nm: float,
    n_incident: complex,
    n_substrate: complex,
) -> complex:
    """Independent Fresnel recursion for complex-index layers.

    Interfaces are combined from the substrate toward the incident medium.
    The round-trip factor uses ``exp(+4 pi i N d / lambda)``, matching the
    ``N = n + i k`` convention. This is not a call into the solver.
    """
    reflection = 0j
    n_right = n_substrate
    d_right = 0.0
    for n_left, d_left in reversed(layers):
        interface = (n_left - n_right) / (n_left + n_right)
        propagation = reflection * cmath.exp(4j * math.pi * n_right * d_right / wavelength_nm)
        reflection = (interface + propagation) / (1.0 + interface * propagation)
        n_right = n_left
        d_right = d_left

    interface = (n_incident - n_right) / (n_incident + n_right)
    propagation = reflection * cmath.exp(4j * math.pi * n_right * d_right / wavelength_nm)
    return (interface + propagation) / (1.0 + interface * propagation)


def test_k_zero_recovers_lossless_normal_incidence() -> None:
    layers_lossless = [(1.38, 100.0), (1.82, 70.0)]
    layers_absorbing = [(1.38, 0.0, 100.0), (1.82, 0.0, 70.0)]
    reflectance_l, transmittance_l = thinfilm_interference(
        DESIGN_WAVELENGTH_NM,
        layers_lossless,
        n_incident=1.0,
        n_substrate=1.5,
    )
    reflectance, transmittance, absorptance = thinfilm_absorbing(
        DESIGN_WAVELENGTH_NM,
        layers_absorbing,
        n_incident=1.0,
        n_substrate=1.5,
    )
    assert reflectance == pytest.approx(reflectance_l, abs=1e-12)
    assert transmittance == pytest.approx(transmittance_l, abs=1e-12)
    assert absorptance == pytest.approx(0.0, abs=1e-12)
    assert abs(reflectance + transmittance + absorptance - 1.0) <= ROUNDOFF_TOLERANCE


def test_k_zero_complex_pair_recovers_lossless_result() -> None:
    reflectance_l, transmittance_l = thinfilm_interference(
        500.0,
        [(math.sqrt(1.5), 500.0 / (4.0 * math.sqrt(1.5)))],
        n_incident=1.0,
        n_substrate=1.5,
    )
    reflectance, transmittance, absorptance = thinfilm_absorbing(
        500.0,
        [(complex(math.sqrt(1.5), 0.0), 500.0 / (4.0 * math.sqrt(1.5)))],
        n_incident=1.0,
        n_substrate=1.5,
    )
    assert reflectance == pytest.approx(reflectance_l, abs=1e-12)
    assert transmittance == pytest.approx(transmittance_l, abs=1e-12)
    assert absorptance == pytest.approx(0.0, abs=1e-12)


def test_absorbing_single_interface_matches_fresnel_reference() -> None:
    reflectance, transmittance, absorptance = thinfilm_absorbing(
        DESIGN_WAVELENGTH_NM,
        [],
        n_incident=1.0,
        n_substrate=complex(INTERFACE_N, INTERFACE_K),
    )
    assert reflectance == pytest.approx(INTERFACE_R, abs=1e-12)
    assert transmittance == pytest.approx(INTERFACE_T, abs=1e-12)
    assert absorptance == pytest.approx(0.0, abs=1e-12)
    assert abs(reflectance + transmittance + absorptance - 1.0) <= ROUNDOFF_TOLERANCE


def test_absorbing_slab_matches_documented_reference() -> None:
    reflectance, transmittance, absorptance = thinfilm_absorbing(
        DESIGN_WAVELENGTH_NM,
        [(1.5, 0.1, 100.0)],
        n_incident=1.0,
        n_substrate=1.5,
    )
    recursion_r = (
        abs(
            _complex_reflection_coefficient(
                [(1.5 + 0.1j, 100.0)],
                wavelength_nm=DESIGN_WAVELENGTH_NM,
                n_incident=1.0,
                n_substrate=1.5,
            )
        )
        ** 2
    )
    assert reflectance == pytest.approx(SLAB_R, abs=1e-12)
    assert transmittance == pytest.approx(SLAB_T, abs=1e-12)
    assert absorptance == pytest.approx(SLAB_A, abs=1e-12)
    assert reflectance == pytest.approx(recursion_r, abs=1e-12)
    assert absorptance > 0.0
    assert transmittance != pytest.approx(1.0 - reflectance, abs=1e-6)
    assert abs(reflectance + transmittance + absorptance - 1.0) <= ROUNDOFF_TOLERANCE


def test_nk_triple_and_complex_pair_agree() -> None:
    from_triple = thinfilm_absorbing(
        DESIGN_WAVELENGTH_NM,
        [(1.5, 0.1, 100.0)],
        n_incident=1.0,
        n_substrate=1.5,
    )
    from_complex = thinfilm_absorbing(
        DESIGN_WAVELENGTH_NM,
        [(1.5 + 0.1j, 100.0)],
        n_incident=1.0,
        n_substrate=1.5,
    )
    assert from_triple == pytest.approx(from_complex, abs=1e-15)


def test_two_absorbing_layers_match_independent_recursion() -> None:
    layers_complex = [(1.8 + 0.2j, 80.0), (1.4 + 0.05j, 60.0)]
    layers_nk = [(1.8, 0.2, 80.0), (1.4, 0.05, 60.0)]
    reflectance, transmittance, absorptance = thinfilm_absorbing(
        DESIGN_WAVELENGTH_NM,
        layers_nk,
        n_incident=1.0,
        n_substrate=1.5,
    )
    recursion_r = (
        abs(
            _complex_reflection_coefficient(
                layers_complex,
                wavelength_nm=DESIGN_WAVELENGTH_NM,
                n_incident=1.0,
                n_substrate=1.5,
            )
        )
        ** 2
    )
    assert reflectance == pytest.approx(recursion_r, abs=1e-12)
    assert absorptance > 0.0
    assert abs(reflectance + transmittance + absorptance - 1.0) <= ROUNDOFF_TOLERANCE


def test_zero_thickness_absorbing_film_matches_bare_interface() -> None:
    film = thinfilm_absorbing(
        DESIGN_WAVELENGTH_NM,
        [(2.0, 1.0, 0.0)],
        n_incident=1.0,
        n_substrate=1.5,
    )
    bare = thinfilm_absorbing(
        DESIGN_WAVELENGTH_NM,
        [],
        n_incident=1.0,
        n_substrate=1.5,
    )
    assert film == pytest.approx(bare, abs=1e-12)


def test_lossless_solver_still_rejects_complex_index() -> None:
    with pytest.raises(OpticalValidationError):
        thinfilm_interference(
            DESIGN_WAVELENGTH_NM,
            [(1.5 + 0.1j, 100.0)],  # type: ignore[list-item]
        )


def test_type_hints_resolve() -> None:
    hints = get_type_hints(thinfilm_absorbing)
    assert hints["wavelength_nm"] is float
    assert get_origin(hints["layers"]) is Iterable
    assert hints["return"] == tuple[float, float, float]
    layer_args = get_args(hints["layers"])
    assert layer_args == (tuple[float, float, float] | tuple[complex, float],)


@pytest.mark.parametrize(
    "wavelength",
    [-10.0, 0.0, math.nan, math.inf, -math.inf, True, 1.0 + 0j, "550"],
)
def test_rejects_invalid_wavelength(wavelength: object) -> None:
    with pytest.raises(OpticalValidationError):
        thinfilm_absorbing(wavelength, [])  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "entry",
    [
        (0.0, 0.1, 100.0),
        (-1.5, 0.1, 100.0),
        (math.nan, 0.1, 100.0),
        (1.5, -0.1, 100.0),
        (1.5, math.nan, 100.0),
        (1.5, math.inf, 100.0),
        (1.5, 0.1, -1.0),
        (1.5, 0.1, math.nan),
        (True, 0.1, 100.0),
        (1.5, True, 100.0),
        (1.5, 0.1, True),
        (1.5 + 0.1j, 0.0, 100.0),
    ],
)
def test_rejects_invalid_nk_thickness_triples(entry: tuple[object, object, object]) -> None:
    with pytest.raises(OpticalValidationError):
        thinfilm_absorbing(
            DESIGN_WAVELENGTH_NM,
            [entry],  # type: ignore[list-item]
        )


@pytest.mark.parametrize(
    "entry",
    [
        (1.5, 100.0),
        (1.5 + 0.1j, -5.0),
        (1.5 - 0.1j, 100.0),
        (0.0 + 0.1j, 100.0),
        (complex(math.nan, 0.1), 100.0),
        (1.5 + 0.1j, math.inf),
    ],
)
def test_rejects_invalid_complex_pairs(entry: tuple[object, object]) -> None:
    with pytest.raises(OpticalValidationError):
        thinfilm_absorbing(
            DESIGN_WAVELENGTH_NM,
            [entry],  # type: ignore[list-item]
        )


@pytest.mark.parametrize(
    "n_substrate",
    [-1.5, 0.0, math.nan, True, 1.5 - 0.1j, 0.0 + 0.1j, "1.5"],
)
def test_rejects_invalid_substrate(n_substrate: object) -> None:
    with pytest.raises(OpticalValidationError):
        thinfilm_absorbing(
            DESIGN_WAVELENGTH_NM,
            [],
            n_substrate=n_substrate,  # type: ignore[arg-type]
        )


@pytest.mark.parametrize("n_incident", [-1.0, 0.0, 1.0 + 0.1j, True, math.inf])
def test_rejects_invalid_or_complex_incident_index(n_incident: object) -> None:
    with pytest.raises(OpticalValidationError):
        thinfilm_absorbing(
            DESIGN_WAVELENGTH_NM,
            [],
            n_incident=n_incident,  # type: ignore[arg-type]
        )


def test_rejects_real_index_table_instead_of_upgrading_it() -> None:
    table = _make_real_table()
    with pytest.raises(OpticalValidationError, match="real-index table"):
        thinfilm_absorbing(
            DESIGN_WAVELENGTH_NM,
            table,  # type: ignore[arg-type]
        )
    with pytest.raises(OpticalValidationError, match="real-index table"):
        thinfilm_absorbing(
            DESIGN_WAVELENGTH_NM,
            [table],  # type: ignore[list-item]
        )
    with pytest.raises(OpticalValidationError, match="real-index table"):
        thinfilm_absorbing(
            DESIGN_WAVELENGTH_NM,
            [],
            n_substrate=table,  # type: ignore[arg-type]
        )


@pytest.mark.parametrize(
    "layers",
    [
        set(),
        frozenset(),
        {(1.5, 0.1, 100.0)},
    ],
)
def test_rejects_unordered_layer_containers(layers: object) -> None:
    with pytest.raises(OpticalValidationError):
        thinfilm_absorbing(
            DESIGN_WAVELENGTH_NM,
            layers,  # type: ignore[arg-type]
        )


@pytest.mark.parametrize(
    "layers",
    [
        None,
        1.5,
        [(1.5, 0.1)],
        [(1.5, 0.1, 100.0, 1.0)],
        [1.5],
        ["nkd"],
    ],
)
def test_rejects_malformed_layer_container(layers: object) -> None:
    with pytest.raises(OpticalValidationError):
        thinfilm_absorbing(
            DESIGN_WAVELENGTH_NM,
            layers,  # type: ignore[arg-type]
        )


def test_unsupported_absorbing_phase_raises_without_warnings() -> None:
    with pytest.raises(OpticalValidationError):
        thinfilm_absorbing(
            DESIGN_WAVELENGTH_NM,
            [(1.5, 1.0e6, 1.0e6)],
        )
