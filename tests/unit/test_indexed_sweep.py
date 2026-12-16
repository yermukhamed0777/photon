"""Tests for sweeps with constant or wavelength-dependent film indices."""

from __future__ import annotations

import itertools
import math

import pytest

import photon.optics.indexed_sweep as indexed_module
from photon import Provenance, RefractiveIndexTable, ValueBasis
from photon.core.exceptions import OpticalValidationError, SpectralRangeError
from photon.optics import (
    MAX_LAYERS,
    MAX_ROWS,
    sweep_indexed_thinfilm,
    sweep_thinfilm,
    thinfilm_oblique,
)

PROVENANCE = Provenance(
    basis=ValueBasis.SYNTHETIC,
    source_ids=("synthetic:indexed-sweep-tests",),
    conditions={"definition": "locally defined linear index table for tests"},
    notes="Synthetic test input; not measured data.",
)


def make_table(
    wavelengths: tuple[float, ...] = (450.0, 550.0, 650.0),
    indices: tuple[float, ...] = (1.50, 1.46, 1.44),
) -> RefractiveIndexTable:
    return RefractiveIndexTable(wavelengths, indices, PROVENANCE)


def test_flat_table_matches_constant_sweep() -> None:
    flat = RefractiveIndexTable(
        (450.0, 550.0, 650.0),
        (1.46, 1.46, 1.46),
        PROVENANCE,
    )
    wavelengths = (450.0, 550.0, 650.0)
    angles = (0.0, 45.0)
    indexed = sweep_indexed_thinfilm(
        wavelengths,
        angles,
        [(flat, 100.0)],
        polarization="both",
        n_incident=1.0,
        n_substrate=1.5,
    )
    constant = sweep_thinfilm(
        wavelengths,
        angles,
        [(1.46, 100.0)],
        polarization="both",
        n_incident=1.0,
        n_substrate=1.5,
    )
    assert indexed.row_count == constant.row_count == 12
    assert [
        (
            row.wavelength_nm,
            row.angle_deg,
            row.polarization,
            row.reflectance,
            row.transmittance,
        )
        for row in indexed.rows
    ] == [
        (
            row.wavelength_nm,
            row.angle_deg,
            row.polarization,
            row.reflectance,
            row.transmittance,
        )
        for row in constant.rows
    ]
    assert all(
        not resolved.is_interpolated
        for wavelength_data in indexed.resolved_indices
        for resolved in wavelength_data.layers
    )
    payload = indexed.to_dict()
    assert payload["model"] != constant.to_dict()["model"]
    assert any("resolved" in item.lower() for item in payload["assumptions"])


def test_mixed_stack_matches_explicit_oblique_calls_at_knots_and_midpoints() -> None:
    table = make_table()
    wavelengths = (450.0, 500.0, 550.0, 600.0, 650.0)
    angles = (0.0, 45.0)
    layers = [(table, 70.0), (1.80, 110.0)]
    result = sweep_indexed_thinfilm(
        wavelengths,
        angles,
        layers,
        polarization="both",
        n_incident=1.0,
        n_substrate=1.5,
    )
    assert len(result.rows) == 20
    linear_indices = (table.value_at(wavelength) for wavelength in wavelengths)
    assert [resolved.is_interpolated for resolved in linear_indices] == [
        False,
        True,
        False,
        True,
        False,
    ]

    expected: list[tuple[float, float, str, float, float]] = []
    for wavelength in wavelengths:
        first_index = float(table.value_at(wavelength))
        explicit_layers = ((first_index, 70.0), (1.80, 110.0))
        for angle in angles:
            for polarization in ("s", "p"):
                reflectance, transmittance = thinfilm_oblique(
                    wavelength,
                    explicit_layers,
                    angle_deg=angle,
                    polarization=polarization,
                    n_incident=1.0,
                    n_substrate=1.5,
                )
                expected.append(
                    (
                        wavelength,
                        angle,
                        polarization,
                        reflectance,
                        transmittance,
                    )
                )
    assert len(result.rows) == len(expected)
    for row, expected_row in zip(result.rows, expected, strict=True):
        assert (
            row.wavelength_nm,
            row.angle_deg,
            row.polarization,
        ) == expected_row[:3]
        assert row.reflectance == pytest.approx(
            expected_row[3],
            rel=1e-14,
            abs=1e-15,
        )
        assert row.transmittance == pytest.approx(
            expected_row[4],
            rel=1e-14,
            abs=1e-15,
        )
    for row in result.rows:
        assert math.isfinite(row.reflectance)
        assert math.isfinite(row.transmittance)
        assert abs(row.reflectance + row.transmittance - 1.0) <= 1e-9

    reversed_result = sweep_indexed_thinfilm(
        wavelengths,
        angles,
        [(1.80, 110.0), (table, 70.0)],
        polarization="both",
        n_incident=1.0,
        n_substrate=1.5,
    )
    for row in reversed_result.rows:
        first_index = float(table.value_at(row.wavelength_nm))
        expected_r, expected_t = thinfilm_oblique(
            row.wavelength_nm,
            ((1.80, 110.0), (first_index, 70.0)),
            angle_deg=row.angle_deg,
            polarization=row.polarization,
            n_incident=1.0,
            n_substrate=1.5,
        )
        assert row.reflectance == pytest.approx(expected_r, rel=1e-14, abs=1e-15)
        assert row.transmittance == pytest.approx(expected_t, rel=1e-14, abs=1e-15)


def test_table_preflight_rejects_disjoint_domains_before_solver(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[object] = []

    def stub(*args: object, **kwargs: object) -> tuple[float, float]:
        calls.append(args)
        return (0.5, 0.5)

    monkeypatch.setattr(indexed_module, "thinfilm_oblique", stub)
    first = make_table((450.0, 550.0), (1.50, 1.46))
    second = make_table((600.0, 650.0), (1.80, 1.70))
    with pytest.raises(SpectralRangeError, match=r"Layer 1.*450"):
        sweep_indexed_thinfilm(
            (450.0, 550.0, 650.0),
            (0.0,),
            [(first, 70.0), (second, 110.0)],
            polarization="s",
            n_incident=1.0,
            n_substrate=1.5,
        )
    assert calls == []


def test_one_shot_duplicate_inputs_preserve_order_and_resolution() -> None:
    table = make_table()
    wavelengths = (value for value in (650.0, 450.0, 650.0))
    angles = (value for value in (45.0, 0.0, 45.0))
    layers = (value for value in [(table, 70.0), (table, 70.0)])
    result = sweep_indexed_thinfilm(
        wavelengths,
        angles,
        layers,
        polarization="both",
        n_incident=1.0,
        n_substrate=1.5,
    )
    assert result.wavelength_nm == (650.0, 450.0, 650.0)
    assert result.angle_deg == (45.0, 0.0, 45.0)
    assert len(result.layers) == 2
    assert result.layers[0].refractive_index is table
    assert result.layers[1].refractive_index is table
    assert len(result.resolved_indices) == 3
    assert len(result.rows) == 18
    assert [
        (resolved.wavelength_nm, resolved.layers[0].is_interpolated)
        for resolved in result.resolved_indices
    ] == [(650.0, False), (450.0, False), (650.0, False)]
    assert list(wavelengths) == []
    assert list(angles) == []
    assert list(layers) == []


def test_layer_and_row_bounds_before_solver(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0

    def stub(*args: object, **kwargs: object) -> tuple[float, float]:
        nonlocal calls
        calls += 1
        return (0.5, 0.5)

    monkeypatch.setattr(indexed_module, "thinfilm_oblique", stub)
    allowed_layers = tuple((1.5, 0.0) for _ in range(MAX_LAYERS))
    result = sweep_indexed_thinfilm(
        (550.0,),
        (0.0,),
        allowed_layers,
        polarization="s",
        n_incident=1.0,
        n_substrate=1.5,
    )
    assert len(result.layers) == MAX_LAYERS
    assert calls == 1

    calls = 0
    with pytest.raises(OpticalValidationError, match="limit of 256"):
        sweep_indexed_thinfilm(
            (550.0,),
            (0.0,),
            itertools.repeat((1.5, 0.0)),
            polarization="s",
            n_incident=1.0,
            n_substrate=1.5,
        )
    assert calls == 0

    calls = 0
    result = sweep_indexed_thinfilm(
        (550.0,) * MAX_ROWS,
        (0.0,),
        (),
        polarization="s",
        n_incident=1.0,
        n_substrate=1.5,
    )
    assert result.row_count == MAX_ROWS
    assert calls == MAX_ROWS

    calls = 0
    with pytest.raises(OpticalValidationError, match="exceeds"):
        sweep_indexed_thinfilm(
            (550.0,) * (MAX_ROWS + 1),
            (0.0,),
            (),
            polarization="s",
            n_incident=1.0,
            n_substrate=1.5,
        )
    assert calls == 0

    calls = 0
    with pytest.raises(OpticalValidationError, match="exceeds"):
        sweep_indexed_thinfilm(
            (550.0,) * (MAX_ROWS // 2 + 1),
            (0.0,),
            (),
            polarization="both",
            n_incident=1.0,
            n_substrate=1.5,
        )
    assert calls == 0


def test_solver_failure_on_last_row_identifies_case() -> None:
    with pytest.raises(OpticalValidationError, match=r"Sweep case 2.*angle_deg=60"):
        sweep_indexed_thinfilm(
            (550.0,),
            (0.0, 60.0),
            (),
            polarization="s",
            n_incident=1.5,
            n_substrate=1.0,
        )


@pytest.mark.parametrize(
    "layers",
    [
        {1.5},
        frozenset(),
        [(1.5,)],
        [(0.0, 100.0)],
        [(-1.0, 100.0)],
        [(True, 100.0)],
        [(1.5 + 1j, 100.0)],
        [(1.5, -1.0)],
        [(1.5, True)],
        [{"n": 1.5}],
    ],
    ids=[
        "set",
        "frozenset",
        "short-pair",
        "zero-index",
        "negative-index",
        "bool-index",
        "complex-index",
        "negative-thickness",
        "bool-thickness",
        "mapping-pair",
    ],
)
def test_invalid_layers_are_rejected(layers: object) -> None:
    with pytest.raises(OpticalValidationError):
        sweep_indexed_thinfilm(
            (550.0,),
            (0.0,),
            layers,  # type: ignore[arg-type]
            polarization="s",
            n_incident=1.0,
            n_substrate=1.5,
        )


def test_result_metadata_provenance_units_and_assumptions() -> None:
    table = make_table()
    result = sweep_indexed_thinfilm(
        (450.0, 500.0),
        (0.0,),
        [(table, 70.0), (1.80, 110.0)],
        polarization="s",
        n_incident=1.0,
        n_substrate=1.5,
    )
    payload = result.to_dict()
    assert payload["model"] == "photon.optics.indexed_thinfilm_oblique"
    assert payload["result_basis"] == "simulation"
    assert payload["units"]["refractive_index"] == "1"
    assumptions = payload["assumptions"]
    assert any("resolved" in item.lower() for item in assumptions)
    assert any("absorption" in item.lower() for item in assumptions)
    assert any("uncertainty" in item.lower() for item in assumptions)
    assert not any(
        "refractive indices and layer thicknesses are constant across the sweep" in item.lower()
        for item in assumptions
    )
    layers = payload["inputs"]["layers"]
    assert layers[0]["index_source"] == "table"
    assert layers[0]["provenance"] == table.provenance.to_dict()
    assert layers[1]["index_source"] == "constant"
    assert payload["resolved_indices"] == [
        {
            "wavelength_nm": 450.0,
            "layers": [
                {
                    "layer_index": 0,
                    "refractive_index": 1.50,
                    "is_interpolated": False,
                },
                {
                    "layer_index": 1,
                    "refractive_index": 1.80,
                    "is_interpolated": False,
                },
            ],
        },
        {
            "wavelength_nm": 500.0,
            "layers": [
                {
                    "layer_index": 0,
                    "refractive_index": 1.48,
                    "is_interpolated": True,
                },
                {
                    "layer_index": 1,
                    "refractive_index": 1.80,
                    "is_interpolated": False,
                },
            ],
        },
    ]
    assert payload["row_count"] == 2
    assert result.model == payload["model"]
    assert result.units["wavelength_nm"] == "nm"
    assert result.assumptions == tuple(assumptions)
