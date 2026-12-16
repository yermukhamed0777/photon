"""Tests for bounded thin-film sweep orchestration."""

from __future__ import annotations

import itertools
import math

import pytest

import photon.optics.sweep as sweep_module
from photon.core.exceptions import OpticalValidationError
from photon.optics import MAX_LAYERS, MAX_ROWS, sweep_thinfilm, thinfilm_oblique

LAYERS = ((1.33, 70.0), (1.80, 110.0))


def _expected_axes(
    wavelengths: list[float],
    angles: list[float],
    polarization: str,
) -> list[tuple[float, float, str]]:
    channels = ("s", "p") if polarization == "both" else (polarization,)
    return [
        (wavelength, angle, channel)
        for wavelength in wavelengths
        for angle in angles
        for channel in channels
    ]


def test_acceptance_sweep_matches_api_and_regression_anchors() -> None:
    wavelengths = [450.0, 550.0, 650.0]
    angles = [0.0, 45.0, 60.0]
    result = sweep_thinfilm(
        wavelengths,
        angles,
        LAYERS,
        polarization="both",
        n_incident=1.0,
        n_substrate=1.5,
    )
    assert result.row_count == 18
    assert len(result.rows) == 18
    assert result.wavelength_nm == tuple(wavelengths)
    assert result.angle_deg == tuple(angles)
    assert result.layers == LAYERS
    assert [
        (row.wavelength_nm, row.angle_deg, row.polarization) for row in result.rows
    ] == _expected_axes(wavelengths, angles, "both")

    by_key: dict[tuple[float, float, str], float] = {}
    for row in result.rows:
        expected_r, expected_t = thinfilm_oblique(
            row.wavelength_nm,
            LAYERS,
            angle_deg=row.angle_deg,
            polarization=row.polarization,
            n_incident=1.0,
            n_substrate=1.5,
        )
        assert row.reflectance == pytest.approx(expected_r, rel=1e-12, abs=1e-15)
        assert row.transmittance == pytest.approx(expected_t, rel=1e-12, abs=1e-15)
        assert math.isfinite(row.reflectance)
        assert math.isfinite(row.transmittance)
        assert abs(row.reflectance + row.transmittance - 1.0) <= 1e-9
        by_key[(row.wavelength_nm, row.angle_deg, row.polarization)] = row.reflectance

    assert by_key[(550.0, 45.0, "s")] == pytest.approx(
        0.05951378331970633,
        abs=1e-12,
    )
    assert by_key[(550.0, 45.0, "p")] == pytest.approx(
        0.018271250674389658,
        abs=1e-12,
    )


def test_bare_interface_at_zero_degrees_both_channels() -> None:
    result = sweep_thinfilm(
        [550.0],
        [0.0],
        (),
        polarization="both",
        n_incident=1.0,
        n_substrate=1.5,
    )
    assert [row.polarization for row in result.rows] == ["s", "p"]
    for row in result.rows:
        assert row.reflectance == pytest.approx(0.04, abs=1e-12)
        assert row.transmittance == pytest.approx(0.96, abs=1e-12)


def test_preserves_order_duplicates_and_uses_oblique_for_every_row(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[float, tuple[tuple[float, float], ...], float, str]] = []
    real_solver = sweep_module.thinfilm_oblique

    def spy(
        wavelength_nm: float,
        layers: object,
        *,
        angle_deg: float,
        polarization: str,
        n_incident: float,
        n_substrate: float,
    ) -> tuple[float, float]:
        calls.append((wavelength_nm, tuple(layers), angle_deg, polarization))  # type: ignore[arg-type]
        return real_solver(
            wavelength_nm,
            layers,  # type: ignore[arg-type]
            angle_deg=angle_deg,
            polarization=polarization,
            n_incident=n_incident,
            n_substrate=n_substrate,
        )

    monkeypatch.setattr(sweep_module, "thinfilm_oblique", spy)
    wavelengths = [650.0, 450.0, 650.0]
    angles = [60.0, 0.0, 60.0]
    layers = ((1.33, 70.0), (1.80, 110.0), (1.33, 70.0))
    result = sweep_thinfilm(
        wavelengths,
        angles,
        layers,
        polarization="both",
        n_incident=1.0,
        n_substrate=1.5,
    )
    expected_axes = _expected_axes(wavelengths, angles, "both")
    assert [
        (row.wavelength_nm, row.angle_deg, row.polarization) for row in result.rows
    ] == expected_axes
    assert len(calls) == len(expected_axes)
    assert [(call[0], call[2], call[3]) for call in calls] == expected_axes
    assert all(call[1] == layers for call in calls)


def test_materializes_one_shot_inputs_once() -> None:
    wavelengths = (value for value in [650.0, 450.0, 650.0])
    angles = (value for value in [60.0, 0.0])
    layers = (pair for pair in LAYERS)
    result = sweep_thinfilm(
        wavelengths,
        angles,
        layers,
        polarization="s",
        n_incident=1.0,
        n_substrate=1.5,
    )
    assert result.wavelength_nm == (650.0, 450.0, 650.0)
    assert result.angle_deg == (60.0, 0.0)
    assert result.layers == LAYERS
    assert result.row_count == 6
    assert list(wavelengths) == []
    assert list(angles) == []
    assert list(layers) == []


def test_result_metadata_and_ordered_inputs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        sweep_module,
        "thinfilm_oblique",
        lambda *args, **kwargs: (0.25, 0.75),
    )
    result = sweep_thinfilm(
        [650.0, 450.0],
        [0.0, 45.0],
        LAYERS,
        polarization="both",
        n_incident=1.0,
        n_substrate=1.5,
    )
    payload = result.to_dict()
    assert payload["model"] == "photon.optics.thinfilm_oblique"
    assert payload["result_basis"] == "simulation"
    assert payload["units"] == {
        "wavelength_nm": "nm",
        "thickness_nm": "nm",
        "angle_deg": "deg",
        "reflectance": "1",
        "transmittance": "1",
    }
    assumptions = payload["assumptions"]
    assert any("constant" in item.lower() for item in assumptions)
    assert any("lossless" in item.lower() for item in assumptions)
    assert any("simulation" in item.lower() for item in assumptions)
    assert payload["inputs"] == {
        "wavelength_nm": [650.0, 450.0],
        "angle_deg": [0.0, 45.0],
        "polarization": "both",
        "n_incident": 1.0,
        "n_substrate": 1.5,
        "layers": [
            {"n": 1.33, "thickness_nm": 70.0},
            {"n": 1.80, "thickness_nm": 110.0},
        ],
    }
    assert payload["row_count"] == 8
    assert len(payload["rows"]) == 8


def test_layer_limit_boundary_and_unbounded_layer_iterators(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[object] = []

    def stub(*args: object, **kwargs: object) -> tuple[float, float]:
        calls.append(args)
        return (0.5, 0.5)

    monkeypatch.setattr(sweep_module, "thinfilm_oblique", stub)
    allowed = tuple((1.5, 0.0) for _ in range(MAX_LAYERS))
    result = sweep_thinfilm(
        [550.0],
        [0.0],
        allowed,
        polarization="s",
        n_incident=1.0,
        n_substrate=1.5,
    )
    assert result.row_count == 1
    assert len(calls) == 1

    calls.clear()
    with pytest.raises(OpticalValidationError, match="at most 256"):
        sweep_thinfilm(
            [550.0],
            [0.0],
            itertools.repeat((1.5, 0.0)),
            polarization="s",
            n_incident=1.0,
            n_substrate=1.5,
        )
    assert calls == []


def test_row_limit_boundary_and_unbounded_axis_iterators(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0

    def stub(*args: object, **kwargs: object) -> tuple[float, float]:
        nonlocal calls
        calls += 1
        return (0.5, 0.5)

    monkeypatch.setattr(sweep_module, "thinfilm_oblique", stub)
    result = sweep_thinfilm(
        [550.0] * MAX_ROWS,
        [0.0],
        (),
        polarization="s",
        n_incident=1.0,
        n_substrate=1.5,
    )
    assert result.row_count == MAX_ROWS
    assert calls == MAX_ROWS

    calls = 0
    with pytest.raises(OpticalValidationError, match="exceeds"):
        sweep_thinfilm(
            [550.0] * (MAX_ROWS + 1),
            [0.0],
            (),
            polarization="s",
            n_incident=1.0,
            n_substrate=1.5,
        )
    assert calls == 0

    calls = 0
    with pytest.raises(OpticalValidationError, match="exceeds"):
        sweep_thinfilm(
            itertools.repeat(550.0),
            [0.0],
            (),
            polarization="s",
            n_incident=1.0,
            n_substrate=1.5,
        )
    assert calls == 0


@pytest.mark.parametrize(
    ("wavelengths", "angles"),
    [
        ([], [0.0]),
        ([550.0], []),
        ((value for value in []), [0.0]),
        ([550.0], (value for value in [])),
    ],
    ids=[
        "empty-wavelengths",
        "empty-angles",
        "empty-wavelength-generator",
        "empty-angle-generator",
    ],
)
def test_rejects_empty_axes(
    wavelengths: object,
    angles: object,
) -> None:
    with pytest.raises(OpticalValidationError):
        sweep_thinfilm(
            wavelengths,  # type: ignore[arg-type]
            angles,  # type: ignore[arg-type]
            (),
            polarization="s",
            n_incident=1.0,
            n_substrate=1.5,
        )


@pytest.mark.parametrize(
    "wavelengths",
    [
        [math.nan],
        [math.inf],
        [-math.inf],
        [0.0],
        [-1.0],
        [True],
    ],
)
def test_rejects_invalid_wavelength_values(wavelengths: list[object]) -> None:
    with pytest.raises(OpticalValidationError):
        sweep_thinfilm(
            wavelengths,  # type: ignore[arg-type]
            [0.0],
            (),
            polarization="s",
            n_incident=1.0,
            n_substrate=1.5,
        )


@pytest.mark.parametrize(
    "angles",
    [
        [math.nan],
        [math.inf],
        [-math.inf],
        [-1.0],
        [90.0],
        [91.0],
        [True],
    ],
)
def test_rejects_invalid_angle_values(angles: list[object]) -> None:
    with pytest.raises(OpticalValidationError):
        sweep_thinfilm(
            [550.0],
            angles,  # type: ignore[arg-type]
            (),
            polarization="s",
            n_incident=1.0,
            n_substrate=1.5,
        )


@pytest.mark.parametrize("polarization", ["", "S", "both?", None, True, 1, ["s"]])
def test_rejects_invalid_polarization(polarization: object) -> None:
    with pytest.raises(OpticalValidationError):
        sweep_thinfilm(
            [550.0],
            [0.0],
            (),
            polarization=polarization,  # type: ignore[arg-type]
            n_incident=1.0,
            n_substrate=1.5,
        )


@pytest.mark.parametrize("layers", [set(), {LAYERS[0]}, frozenset()])
def test_retains_unordered_layer_rejection(layers: object) -> None:
    with pytest.raises(OpticalValidationError):
        sweep_thinfilm(
            [550.0],
            [0.0],
            layers,  # type: ignore[arg-type]
            polarization="s",
            n_incident=1.0,
            n_substrate=1.5,
        )


def test_solver_failure_reports_case_index_and_no_partial_result() -> None:
    with pytest.raises(OpticalValidationError) as excinfo:
        sweep_thinfilm(
            [550.0],
            [0.0, 60.0],
            (),
            polarization="s",
            n_incident=1.5,
            n_substrate=1.0,
        )
    message = str(excinfo.value)
    assert "Sweep case 2" in message
    assert "angle_deg=60" in message
