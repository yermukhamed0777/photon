"""Tests for propagating s/p oblique-incidence thin-film optics."""

from __future__ import annotations

import cmath
import math
import warnings

import pytest

from photon.core.exceptions import OpticalValidationError
from photon.optics import thinfilm_interference, thinfilm_oblique
from photon.optics.oblique import NEAR_CRITICAL_TOLERANCE
from photon.optics.thinfilm import ROUNDOFF_TOLERANCE

DESIGN_WAVELENGTH_NM = 550.0
N_AIR = 1.0
N_GLASS = 1.5
N_FILM = math.sqrt(N_GLASS)
QUARTER_WAVE_THICKNESS_NM = DESIGN_WAVELENGTH_NM / (4.0 * N_FILM)
LAYER_A = (1.33, 70.0)
LAYER_B = (1.80, 110.0)


def _admittance(n: float, c_j: float, polarization: str) -> float:
    return n * c_j if polarization == "s" else n / c_j


def _interface_coefficients(
    y_left: float,
    y_right: float,
) -> tuple[float, float]:
    return (
        (y_left - y_right) / (y_left + y_right),
        2.0 * y_left / (y_left + y_right),
    )


def _fresnel_recursion(
    layers: list[tuple[float, float]],
    *,
    angle_deg: float,
    polarization: str,
    wavelength_nm: float = DESIGN_WAVELENGTH_NM,
    n_incident: float = N_AIR,
    n_substrate: float = N_GLASS,
) -> tuple[float, float]:
    """Independent interface-recursion calculation for R and T.

    The recursion combines Fresnel reflection/transmission coefficients and
    layer phase factors from the substrate toward the incident medium. It does
    not call the production characteristic-matrix code.
    """
    q = n_incident * math.sin(math.radians(angle_deg))
    media = [n_incident, *(n for n, _ in layers), n_substrate]
    cosines = [math.sqrt(1.0 - (q / n) ** 2) for n in media]
    admittances = [_admittance(n, c_j, polarization) for n, c_j in zip(media, cosines, strict=True)]

    if not layers:
        r_interface, t_interface = _interface_coefficients(
            admittances[0],
            admittances[1],
        )
        return (
            abs(r_interface) ** 2,
            (admittances[-1] / admittances[0]) * abs(t_interface) ** 2,
        )

    right_interface = len(media) - 2
    r_sub, t_sub = _interface_coefficients(
        admittances[right_interface],
        admittances[right_interface + 1],
    )
    for index in range(len(layers), 0, -1):
        n_j, d_j = layers[index - 1]
        c_j = math.sqrt(1.0 - (q / n_j) ** 2)
        phase = 2.0 * math.pi * n_j * d_j * c_j / wavelength_nm
        round_trip = cmath.exp(2j * phase)
        one_way = cmath.exp(1j * phase)
        r_left, t_left = _interface_coefficients(
            admittances[index - 1],
            admittances[index],
        )
        denominator = 1.0 + r_left * r_sub * round_trip
        r_sub, t_sub = (
            (r_left + r_sub * round_trip) / denominator,
            t_left * t_sub * one_way / denominator,
        )
    return (
        abs(r_sub) ** 2,
        (admittances[-1] / admittances[0]) * abs(t_sub) ** 2,
    )


def _single_interface_fresnel(
    angle_deg: float,
) -> dict[str, tuple[float, float]]:
    theta0 = math.radians(angle_deg)
    theta1 = math.asin(N_AIR * math.sin(theta0) / N_GLASS)
    c0 = math.cos(theta0)
    c1 = math.cos(theta1)
    r_s = (N_AIR * c0 - N_GLASS * c1) / (N_AIR * c0 + N_GLASS * c1)
    t_s = 2.0 * N_AIR * c0 / (N_AIR * c0 + N_GLASS * c1)
    r_p = (N_GLASS * c0 - N_AIR * c1) / (N_GLASS * c0 + N_AIR * c1)
    t_p = 2.0 * N_AIR * c0 / (N_GLASS * c0 + N_AIR * c1)
    return {
        "s": (
            abs(r_s) ** 2,
            (N_GLASS * c1) / (N_AIR * c0) * abs(t_s) ** 2,
        ),
        "p": (
            abs(r_p) ** 2,
            (N_GLASS * c1) / (N_AIR * c0) * abs(t_p) ** 2,
        ),
    }


@pytest.mark.parametrize(
    "layers",
    [
        [],
        [(N_FILM, QUARTER_WAVE_THICKNESS_NM)],
        [LAYER_A, LAYER_B],
    ],
    ids=["bare-interface", "quarter-wave", "two-film"],
)
@pytest.mark.parametrize("polarization", ["s", "p"])
def test_zero_degrees_reproduces_normal_solver(
    layers: list[tuple[float, float]],
    polarization: str,
) -> None:
    expected = thinfilm_interference(
        DESIGN_WAVELENGTH_NM,
        layers,
        n_incident=N_AIR,
        n_substrate=N_GLASS,
    )
    actual = thinfilm_oblique(
        DESIGN_WAVELENGTH_NM,
        layers,
        angle_deg=0.0,
        polarization=polarization,
        n_incident=N_AIR,
        n_substrate=N_GLASS,
    )
    assert actual == pytest.approx(expected, rel=1e-12, abs=1e-12)


@pytest.mark.parametrize("angle_deg", [0.0, 30.0, 60.0, 80.0])
@pytest.mark.parametrize("polarization", ["s", "p"])
def test_equal_index_media_are_transparent_at_multiple_angles(
    angle_deg: float,
    polarization: str,
) -> None:
    reflectance, transmittance = thinfilm_oblique(
        DESIGN_WAVELENGTH_NM,
        [],
        angle_deg=angle_deg,
        polarization=polarization,
        n_incident=1.5,
        n_substrate=1.5,
    )
    assert reflectance == pytest.approx(0.0, abs=1e-12)
    assert transmittance == pytest.approx(1.0, abs=1e-12)


def test_brewster_angle_suppresses_p_reflectance() -> None:
    angle_deg = math.degrees(math.atan(N_GLASS / N_AIR))
    p_reflectance, p_transmittance = thinfilm_oblique(
        DESIGN_WAVELENGTH_NM,
        [],
        angle_deg=angle_deg,
        polarization="p",
        n_incident=N_AIR,
        n_substrate=N_GLASS,
    )
    s_reflectance, s_transmittance = thinfilm_oblique(
        DESIGN_WAVELENGTH_NM,
        [],
        angle_deg=angle_deg,
        polarization="s",
        n_incident=N_AIR,
        n_substrate=N_GLASS,
    )
    assert p_reflectance < 1e-12
    assert p_transmittance == pytest.approx(1.0, abs=1e-12)
    assert s_reflectance == pytest.approx((5.0 / 13.0) ** 2, abs=1e-12)
    assert s_transmittance == pytest.approx(1.0 - (5.0 / 13.0) ** 2, abs=1e-12)


@pytest.mark.parametrize("polarization", ["s", "p"])
def test_single_interface_at_45_matches_fresnel_equations(
    polarization: str,
) -> None:
    expected_r, expected_t = _single_interface_fresnel(45.0)[polarization]
    actual_r, actual_t = thinfilm_oblique(
        DESIGN_WAVELENGTH_NM,
        [],
        angle_deg=45.0,
        polarization=polarization,
        n_incident=N_AIR,
        n_substrate=N_GLASS,
    )
    assert actual_r == pytest.approx(expected_r, rel=1e-12, abs=1e-12)
    assert actual_t == pytest.approx(expected_t, rel=1e-12, abs=1e-12)


@pytest.mark.parametrize("angle_deg", [30.0, 60.0])
@pytest.mark.parametrize("polarization", ["s", "p"])
@pytest.mark.parametrize("layers", [[LAYER_A, LAYER_B], [LAYER_B, LAYER_A]])
def test_two_layer_stack_matches_independent_fresnel_recursion(
    angle_deg: float,
    polarization: str,
    layers: list[tuple[float, float]],
) -> None:
    expected_r, expected_t = _fresnel_recursion(
        layers,
        angle_deg=angle_deg,
        polarization=polarization,
    )
    actual_r, actual_t = thinfilm_oblique(
        DESIGN_WAVELENGTH_NM,
        layers,
        angle_deg=angle_deg,
        polarization=polarization,
        n_incident=N_AIR,
        n_substrate=N_GLASS,
    )
    assert actual_r == pytest.approx(expected_r, rel=1e-10, abs=1e-12)
    assert actual_t == pytest.approx(expected_t, rel=1e-10, abs=1e-12)
    assert abs(actual_r + actual_t - 1.0) <= ROUNDOFF_TOLERANCE


@pytest.mark.parametrize("polarization", ["s", "p"])
def test_zero_thickness_film_is_identity_after_input_validation(
    polarization: str,
) -> None:
    bare = thinfilm_oblique(
        DESIGN_WAVELENGTH_NM,
        [],
        angle_deg=30.0,
        polarization=polarization,
        n_incident=N_AIR,
        n_substrate=N_GLASS,
    )
    with_zero_thickness = thinfilm_oblique(
        DESIGN_WAVELENGTH_NM,
        [(0.25, 0.0)],
        angle_deg=30.0,
        polarization=polarization,
        n_incident=N_AIR,
        n_substrate=N_GLASS,
    )
    assert with_zero_thickness == pytest.approx(bare, abs=1e-12)


@pytest.mark.parametrize("polarization", ["s", "p"])
def test_duplicate_films_and_one_shot_generators_are_preserved(
    polarization: str,
) -> None:
    layers = [LAYER_A, LAYER_B, LAYER_A, LAYER_B]
    expected = _fresnel_recursion(
        layers,
        angle_deg=60.0,
        polarization=polarization,
    )
    generator = (pair for pair in layers)
    for candidate in (layers, tuple(layers), generator):
        actual = thinfilm_oblique(
            DESIGN_WAVELENGTH_NM,
            candidate,
            angle_deg=60.0,
            polarization=polarization,
            n_incident=N_AIR,
            n_substrate=N_GLASS,
        )
        assert actual == pytest.approx(expected, rel=1e-10, abs=1e-12)
    assert list(generator) == []
    reduced = thinfilm_oblique(
        DESIGN_WAVELENGTH_NM,
        [LAYER_A, LAYER_B],
        angle_deg=60.0,
        polarization=polarization,
        n_incident=N_AIR,
        n_substrate=N_GLASS,
    )
    assert actual[0] != pytest.approx(reduced[0], abs=1e-6)


@pytest.mark.parametrize(
    "angle_deg",
    [-1.0, 90.0, 91.0, math.nan, math.inf, -math.inf, True, "45", None],
)
def test_rejects_invalid_angles(angle_deg: object) -> None:
    with pytest.raises(OpticalValidationError):
        thinfilm_oblique(
            DESIGN_WAVELENGTH_NM,
            [],
            angle_deg=angle_deg,  # type: ignore[arg-type]
            polarization="s",
        )


@pytest.mark.parametrize(
    "polarization",
    ["", "S", "P", "x", "ss", None, True, 1, ["s"]],
)
def test_rejects_invalid_polarization(polarization: object) -> None:
    with pytest.raises(OpticalValidationError):
        thinfilm_oblique(
            DESIGN_WAVELENGTH_NM,
            [],
            angle_deg=30.0,
            polarization=polarization,  # type: ignore[arg-type]
        )


@pytest.mark.parametrize(
    "layers",
    [
        set(),
        frozenset(),
        {LAYER_A, LAYER_B},
        frozenset({LAYER_A, LAYER_B}),
    ],
    ids=["empty-set", "empty-frozenset", "set", "frozenset"],
)
def test_rejects_unordered_layer_containers(layers: object) -> None:
    with pytest.raises(OpticalValidationError):
        thinfilm_oblique(
            DESIGN_WAVELENGTH_NM,
            layers,  # type: ignore[arg-type]
            angle_deg=30.0,
            polarization="p",
        )


@pytest.mark.parametrize(
    "layers",
    [
        None,
        0,
        "not layers",
        {"n": 1.5, "d": 100.0},
        [(1.5,)],
        [1.5],
    ],
)
def test_rejects_malformed_layers_oblique(layers: object) -> None:
    with pytest.raises(OpticalValidationError):
        thinfilm_oblique(
            DESIGN_WAVELENGTH_NM,
            layers,  # type: ignore[arg-type]
            angle_deg=30.0,
            polarization="s",
        )


@pytest.mark.parametrize("polarization", ["s", "p"])
def test_critical_incidence_from_glass_to_air_is_rejected(
    polarization: str,
) -> None:
    critical_angle = math.degrees(math.asin(N_AIR / N_GLASS))
    with pytest.raises(OpticalValidationError, match="critical"):
        thinfilm_oblique(
            DESIGN_WAVELENGTH_NM,
            [],
            angle_deg=critical_angle,
            polarization=polarization,
            n_incident=N_GLASS,
            n_substrate=N_AIR,
        )


@pytest.mark.parametrize("polarization", ["s", "p"])
def test_near_critical_guard_rejects_substrate(
    polarization: str,
) -> None:
    q_target = math.sqrt(1.0 - 0.5 * NEAR_CRITICAL_TOLERANCE)
    angle_deg = math.degrees(math.asin(q_target / N_GLASS))
    with pytest.raises(OpticalValidationError, match="critical"):
        thinfilm_oblique(
            DESIGN_WAVELENGTH_NM,
            [],
            angle_deg=angle_deg,
            polarization=polarization,
            n_incident=N_GLASS,
            n_substrate=N_AIR,
        )


@pytest.mark.parametrize("polarization", ["s", "p"])
def test_nonpropagating_buried_film_is_rejected(polarization: str) -> None:
    with pytest.raises(OpticalValidationError, match="layers\\[0\\]"):
        thinfilm_oblique(
            DESIGN_WAVELENGTH_NM,
            [(1.0, 50.0)],
            angle_deg=45.0,
            polarization=polarization,
            n_incident=N_GLASS,
            n_substrate=N_GLASS,
        )


@pytest.mark.parametrize(
    "layers",
    [
        [(1.5, 1e308)],
        [(1e308, 1.0)],
        [(1e150, 1e-148), (1.0, 100.0)] * 4,
    ],
)
@pytest.mark.parametrize("polarization", ["s", "p"])
def test_unsupported_arithmetic_ranges_raise_without_warnings(
    layers: list[tuple[float, float]],
    polarization: str,
) -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with pytest.raises(OpticalValidationError):
            thinfilm_oblique(
                DESIGN_WAVELENGTH_NM,
                layers,
                angle_deg=30.0,
                polarization=polarization,
            )


@pytest.mark.parametrize(
    "wavelength",
    [-10.0, 0.0, math.nan, math.inf, -math.inf, True, 1.0 + 0j, "550"],
)
def test_rejects_invalid_wavelength_oblique(wavelength: object) -> None:
    with pytest.raises(OpticalValidationError):
        thinfilm_oblique(
            wavelength,  # type: ignore[arg-type]
            [],
            angle_deg=30.0,
            polarization="s",
        )


@pytest.mark.parametrize("argument", ["n_incident", "n_substrate"])
@pytest.mark.parametrize(
    "value",
    [-1.0, 0.0, math.nan, math.inf, True, 1.0 + 0j, "1.5"],
)
def test_rejects_invalid_medium_indices_oblique(
    argument: str,
    value: object,
) -> None:
    kwargs = {argument: value}
    with pytest.raises(OpticalValidationError):
        thinfilm_oblique(
            DESIGN_WAVELENGTH_NM,
            [],
            angle_deg=30.0,
            polarization="s",
            **kwargs,  # type: ignore[arg-type]
        )


@pytest.mark.parametrize("polarization", ["s", "p"])
@pytest.mark.parametrize("angle_deg", [0.0, 30.0, 75.0])
def test_rejects_optical_phase_beyond_binary64_resolution_oblique(
    polarization: str,
    angle_deg: float,
) -> None:
    with pytest.raises(OpticalValidationError, match="exceeds the supported bound"):
        thinfilm_oblique(
            DESIGN_WAVELENGTH_NM,
            [(N_FILM, 1.0e20)],
            angle_deg=angle_deg,
            polarization=polarization,
        )


def test_accepts_phase_just_inside_the_bound_oblique() -> None:
    inside_nm = 0.99 * float(2**33) * DESIGN_WAVELENGTH_NM / (2.0 * math.pi * N_FILM)
    reflectance, transmittance = thinfilm_oblique(
        DESIGN_WAVELENGTH_NM,
        [(N_FILM, inside_nm)],
        angle_deg=0.0,
        polarization="s",
    )
    assert abs(reflectance + transmittance - 1.0) <= ROUNDOFF_TOLERANCE
