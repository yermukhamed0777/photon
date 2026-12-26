import cmath
import math
import warnings
from collections.abc import Iterable
from typing import get_args, get_origin, get_type_hints

import pytest

from photon.core.exceptions import OpticalValidationError
from photon.optics import thinfilm_interference
from photon.optics.thinfilm import MAX_OPTICAL_PHASE_RAD, ROUNDOFF_TOLERANCE

DESIGN_WAVELENGTH_NM = 550.0
N_FILM = math.sqrt(1.5)
QUARTER_WAVE_THICKNESS_NM = DESIGN_WAVELENGTH_NM / (4.0 * N_FILM)


def _reflection_coefficient(
    layers: list[tuple[float, float]],
    *,
    wavelength_nm: float = DESIGN_WAVELENGTH_NM,
    n_incident: float = 1.0,
    n_substrate: float = 1.5,
) -> complex:
    """Independent Fresnel reflection recursion for lossless layers.

    Starting with zero reflection beyond the substrate, interfaces are combined
    from the substrate side toward the incident medium. The round-trip phase
    through the medium on the right of each interface uses twice its optical
    thickness. The substrate is treated as having zero thickness. This is an
    independent amplitude calculation, not a call into the transfer-matrix
    implementation under test.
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


def _reflection_power(
    layers: list[tuple[float, float]],
    *,
    wavelength_nm: float = DESIGN_WAVELENGTH_NM,
    n_incident: float = 1.0,
    n_substrate: float = 1.5,
) -> float:
    """Return the squared magnitude of the independent reflection recursion."""
    return (
        abs(
            _reflection_coefficient(
                layers,
                wavelength_nm=wavelength_nm,
                n_incident=n_incident,
                n_substrate=n_substrate,
            )
        )
        ** 2
    )


@pytest.mark.parametrize(
    ("n_incident", "n_substrate", "expected_r", "expected_t"),
    [
        (1.0, 1.5, 0.04, 0.96),
        (1.5, 1.0, 0.04, 0.96),
    ],
)
def test_empty_stack(
    n_incident: float,
    n_substrate: float,
    expected_r: float,
    expected_t: float,
) -> None:
    reflectance, transmittance = thinfilm_interference(
        DESIGN_WAVELENGTH_NM,
        [],
        n_incident=n_incident,
        n_substrate=n_substrate,
    )
    assert reflectance == pytest.approx(expected_r, rel=1e-12)
    assert transmittance == pytest.approx(expected_t, rel=1e-12)
    assert abs(reflectance + transmittance - 1.0) <= ROUNDOFF_TOLERANCE


def test_empty_generator_agrees_with_empty_list() -> None:
    empty_layers = (pair for pair in [])
    from_list = thinfilm_interference(DESIGN_WAVELENGTH_NM, [])
    from_generator = thinfilm_interference(DESIGN_WAVELENGTH_NM, empty_layers)
    assert from_generator == from_list


def test_quarter_wave_reflection_at_design_wavelength() -> None:
    reflectance, transmittance = thinfilm_interference(
        DESIGN_WAVELENGTH_NM,
        [(N_FILM, QUARTER_WAVE_THICKNESS_NM)],
        n_incident=1.0,
        n_substrate=1.5,
    )
    assert reflectance < 1e-12
    assert transmittance == pytest.approx(1.0, abs=1e-12)
    assert abs(reflectance + transmittance - 1.0) <= ROUNDOFF_TOLERANCE


def test_quarter_wave_reflection_is_not_assumed_broadband() -> None:
    wavelength = DESIGN_WAVELENGTH_NM * 1.1
    reflectance, transmittance = thinfilm_interference(
        wavelength,
        [(N_FILM, QUARTER_WAVE_THICKNESS_NM)],
        n_incident=1.0,
        n_substrate=1.5,
    )
    reference_reflectance = _reflection_power(
        [(N_FILM, QUARTER_WAVE_THICKNESS_NM)],
        wavelength_nm=wavelength,
    )
    assert reflectance == pytest.approx(reference_reflectance, rel=1e-10, abs=1e-12)
    assert transmittance == pytest.approx(1.0 - reference_reflectance, abs=1e-10)
    assert reflectance > 1e-4


def test_layer_ordering() -> None:
    """Verify incident-to-substrate ordering against independent Fresnel recursion.

    The two-layer reference values were reproduced with the recursion helper
    above from the review work order; they are not derived by calling the
    transfer-matrix function.
    """
    n_a, d_a = 1.33, 70.0
    n_b, d_b = 1.80, 110.0
    wavelength = 550.0

    expected_ab = _reflection_power(
        [(n_a, d_a), (n_b, d_b)],
        wavelength_nm=wavelength,
    )
    expected_ba = _reflection_power(
        [(n_b, d_b), (n_a, d_a)],
        wavelength_nm=wavelength,
    )
    assert expected_ab == pytest.approx(0.010257435486574693, rel=0, abs=1e-12)
    assert expected_ba == pytest.approx(0.1563009074600758, rel=0, abs=1e-12)

    reflectance_ab, transmittance_ab = thinfilm_interference(
        wavelength,
        [(n_a, d_a), (n_b, d_b)],
        n_incident=1.0,
        n_substrate=1.5,
    )
    reflectance_ba, transmittance_ba = thinfilm_interference(
        wavelength,
        [(n_b, d_b), (n_a, d_a)],
        n_incident=1.0,
        n_substrate=1.5,
    )

    assert reflectance_ab == pytest.approx(expected_ab, rel=1e-10, abs=1e-10)
    assert transmittance_ab == pytest.approx(1.0 - expected_ab, rel=1e-10, abs=1e-10)
    assert reflectance_ba == pytest.approx(expected_ba, rel=1e-10, abs=1e-10)
    assert transmittance_ba == pytest.approx(1.0 - expected_ba, rel=1e-10, abs=1e-10)

    # Preserve the inherited review reference values as explicit regressions.
    assert reflectance_ab == pytest.approx(0.0102574354865747, rel=1e-10, abs=1e-10)
    assert transmittance_ab == pytest.approx(0.9897425645134253, rel=1e-10, abs=1e-10)
    assert reflectance_ba == pytest.approx(0.1563009074600757, rel=1e-10, abs=1e-10)
    assert transmittance_ba == pytest.approx(0.8436990925399243, rel=1e-10, abs=1e-10)


def test_quarter_wave_complex_conjugate_stack_is_symmetric() -> None:
    layers = [(N_FILM, QUARTER_WAVE_THICKNESS_NM)]
    reflectance, transmittance = thinfilm_interference(
        DESIGN_WAVELENGTH_NM,
        layers,
        n_incident=1.0,
        n_substrate=1.5,
    )
    rounds = (
        (reflectance, transmittance),
        thinfilm_interference(
            DESIGN_WAVELENGTH_NM,
            layers,
            n_incident=1.5,
            n_substrate=1.0,
        ),
    )
    assert rounds[0][0] == pytest.approx(rounds[1][0], abs=1e-12)
    assert rounds[0][1] == pytest.approx(rounds[1][1], abs=1e-12)


def test_half_wave_film_matches_bare_interface() -> None:
    n_film = math.sqrt(1.5)
    half_wave_thickness = DESIGN_WAVELENGTH_NM / (2.0 * n_film)
    reflectance, transmittance = thinfilm_interference(
        DESIGN_WAVELENGTH_NM,
        [(n_film, half_wave_thickness)],
        n_incident=1.0,
        n_substrate=1.5,
    )
    bare_reflectance = ((1.0 - 1.5) / (1.0 + 1.5)) ** 2
    bare_transmittance = 4.0 * 1.0 * 1.5 / (1.0 + 1.5) ** 2
    assert reflectance == pytest.approx(bare_reflectance, abs=1e-12)
    assert transmittance == pytest.approx(bare_transmittance, abs=1e-12)


@pytest.mark.parametrize("wavelength", [440.0, 605.0, 660.0])
def test_off_design_wavelengths_match_independent_fresnel_recursion(
    wavelength: float,
) -> None:
    layers = [(N_FILM, QUARTER_WAVE_THICKNESS_NM)]
    reflectance, transmittance = thinfilm_interference(
        wavelength,
        layers,
        n_incident=1.0,
        n_substrate=1.5,
    )
    reference_reflectance = _reflection_power(layers, wavelength_nm=wavelength)
    assert reflectance == pytest.approx(reference_reflectance, abs=1e-12)
    assert transmittance == pytest.approx(1.0 - reference_reflectance, abs=1e-10)
    assert abs(reflectance + transmittance - 1.0) <= ROUNDOFF_TOLERANCE


def test_zero_thickness_film_matches_bare_interface() -> None:
    reflectance_film, transmittance_film = thinfilm_interference(
        DESIGN_WAVELENGTH_NM,
        [(N_FILM, 0.0)],
        n_incident=1.0,
        n_substrate=1.5,
    )
    reflectance_bare, transmittance_bare = thinfilm_interference(
        DESIGN_WAVELENGTH_NM,
        [],
        n_incident=1.0,
        n_substrate=1.5,
    )
    assert reflectance_film == pytest.approx(reflectance_bare, abs=1e-12)
    assert transmittance_film == pytest.approx(transmittance_bare, abs=1e-12)


def test_one_shot_layer_generator_is_consumed_once() -> None:
    pairs = [(1.33, 70.0), (1.80, 110.0)]
    generator = (pair for pair in pairs)
    reflectance, transmittance = thinfilm_interference(
        DESIGN_WAVELENGTH_NM,
        generator,
        n_incident=1.0,
        n_substrate=1.5,
    )
    reference = thinfilm_interference(
        DESIGN_WAVELENGTH_NM,
        pairs,
        n_incident=1.0,
        n_substrate=1.5,
    )
    assert (reflectance, transmittance) == reference
    assert list(generator) == []


def test_duplicate_layers_are_preserved_in_iteration_order() -> None:
    layers = [
        (1.33, 70.0),
        (1.80, 110.0),
        (1.33, 70.0),
        (1.80, 110.0),
    ]
    wavelength = 450.0
    expected_reflectance = _reflection_power(
        layers,
        wavelength_nm=wavelength,
    )
    generator = (pair for pair in layers)
    for candidate in (layers, tuple(layers), generator):
        reflectance, transmittance = thinfilm_interference(
            wavelength,
            candidate,
            n_incident=1.0,
            n_substrate=1.5,
        )
        assert reflectance == pytest.approx(
            expected_reflectance,
            rel=1e-10,
            abs=1e-12,
        )
        assert transmittance == pytest.approx(
            1.0 - expected_reflectance,
            rel=1e-10,
            abs=1e-12,
        )
    assert list(generator) == []

    unique_reflectance, _ = thinfilm_interference(
        wavelength,
        [(1.33, 70.0), (1.80, 110.0)],
        n_incident=1.0,
        n_substrate=1.5,
    )
    assert reflectance != pytest.approx(unique_reflectance, abs=1e-6)


def test_type_hints_resolve() -> None:
    hints = get_type_hints(thinfilm_interference)
    assert hints["wavelength_nm"] is float
    assert get_origin(hints["layers"]) is Iterable
    assert get_args(hints["layers"]) == (tuple[float, float],)
    assert hints["return"] == tuple[float, float]


@pytest.mark.parametrize(
    "wavelength",
    [-10.0, 0.0, math.nan, math.inf, -math.inf, True, 1.0 + 0j, "550"],
)
def test_rejects_invalid_wavelength(wavelength: object) -> None:
    with pytest.raises(OpticalValidationError):
        thinfilm_interference(wavelength, [])  # type: ignore[arg-type]


@pytest.mark.parametrize("argument", ["n_incident", "n_substrate"])
@pytest.mark.parametrize(
    "value",
    [-1.0, 0.0, math.nan, math.inf, True, 1.0 + 0j, "1.5"],
)
def test_rejects_invalid_media_indices(argument: str, value: object) -> None:
    kwargs = {argument: value}
    with pytest.raises(OpticalValidationError):
        thinfilm_interference(
            DESIGN_WAVELENGTH_NM,
            [],
            **kwargs,  # type: ignore[arg-type]
        )


@pytest.mark.parametrize(
    "layers",
    [
        [(1.5,)],
        [(1.5, 100.0, 1.0)],
        [(1.5, 100.0), 2.0],
        [1.5],
        ["ab"],
        [(1.5, {"d": 100.0})],
        [{"n": 1.5, "d": 100.0}],
    ],
)
def test_rejects_malformed_layer_pairs(layers: object) -> None:
    with pytest.raises(OpticalValidationError):
        thinfilm_interference(
            DESIGN_WAVELENGTH_NM,
            layers,  # type: ignore[arg-type]
        )


@pytest.mark.parametrize(
    "layers",
    [
        None,
        0,
        1.5,
        True,
        "",
        "not layers",
        b"not layers",
        {"n": 1.5, "d": 100.0},
        object(),
    ],
)
def test_rejects_invalid_layer_containers(layers: object) -> None:
    with pytest.raises(OpticalValidationError):
        thinfilm_interference(
            DESIGN_WAVELENGTH_NM,
            layers,  # type: ignore[arg-type]
        )


@pytest.mark.parametrize(
    "layers",
    [
        set(),
        frozenset(),
        {(1.33, 70.0), (1.80, 110.0)},
        frozenset({(1.33, 70.0), (1.80, 110.0)}),
    ],
    ids=["empty-set", "empty-frozenset", "set", "frozenset"],
)
def test_rejects_unordered_layer_containers(layers: object) -> None:
    with pytest.raises(OpticalValidationError):
        thinfilm_interference(
            DESIGN_WAVELENGTH_NM,
            layers,  # type: ignore[arg-type]
            n_incident=1.0,
            n_substrate=1.5,
        )


@pytest.mark.parametrize(
    "pair",
    [
        (-1.0, 100.0),
        (0.0, 100.0),
        (math.nan, 100.0),
        (math.inf, 100.0),
        (True, 100.0),
        (1.0 + 0j, 100.0),
        (1.5, -1.0),
        (1.5, math.nan),
        (1.5, math.inf),
        (1.5, True),
        (1.5, 1.0 + 0j),
    ],
)
def test_rejects_invalid_layer_values(pair: tuple[object, object]) -> None:
    with pytest.raises(OpticalValidationError):
        thinfilm_interference(
            DESIGN_WAVELENGTH_NM,
            [pair],  # type: ignore[list-item]
        )


@pytest.mark.parametrize(
    "layers",
    [
        [(1.5, 1e308)],
        [(1e308, 1.0)],
        [(1e150, 1e-148), (1.0, 100.0)] * 4,
    ],
)
def test_unsupported_arithmetic_ranges_raise_without_warnings(
    layers: list[tuple[float, float]],
) -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with pytest.raises(OpticalValidationError):
            thinfilm_interference(DESIGN_WAVELENGTH_NM, layers)


MAX_SUPPORTED_THICKNESS_NM = 0.99 * float(2**33) * DESIGN_WAVELENGTH_NM / (2.0 * math.pi * 1.5)


def test_phase_bound_is_two_to_the_thirty_third_radians() -> None:
    assert float(2**33) == MAX_OPTICAL_PHASE_RAD


@pytest.mark.parametrize(
    "layers",
    [
        [(1.5, 1e12)],
        [(1.5, 1e15)],
        [(1.5, 1e20)],
        [(4.0, 1e14)],
    ],
)
def test_rejects_optical_phase_beyond_binary64_resolution(
    layers: list[tuple[float, float]],
) -> None:
    with pytest.raises(OpticalValidationError, match="exceeds the supported bound"):
        thinfilm_interference(DESIGN_WAVELENGTH_NM, layers)


def test_rejects_collapsed_phase_at_short_wavelength() -> None:
    with pytest.raises(OpticalValidationError, match="exceeds the supported bound"):
        thinfilm_interference(1.0e-6, [(1.5, 1.0e3)])


def test_accepts_phase_just_inside_the_bound() -> None:
    reflectance, transmittance = thinfilm_interference(
        DESIGN_WAVELENGTH_NM,
        [(1.5, MAX_SUPPORTED_THICKNESS_NM)],
    )
    assert abs(reflectance + transmittance - 1.0) <= ROUNDOFF_TOLERANCE
