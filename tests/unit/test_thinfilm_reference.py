"""Tests for the repository-only independent thin-film reference."""

from __future__ import annotations

import ast
import math
from pathlib import Path

import pytest

from benchmarks.thinfilm_reference import ReferenceSolveError, solve_reference

REFERENCE_PATH = Path(__file__).resolve().parents[2] / "benchmarks" / "thinfilm_reference.py"


def test_reference_has_no_production_or_test_helper_imports() -> None:
    tree = ast.parse(REFERENCE_PATH.read_text(encoding="utf-8"))
    imported: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.append(node.module or "")
    assert not any(name == "photon" or name.startswith("photon.") for name in imported)
    assert not any(name == "tests" or name.startswith("tests.") for name in imported)


def test_bare_interface_normal_incidence() -> None:
    result = solve_reference(
        550.0,
        (),
        angle_deg=0.0,
        polarization="s",
        n_incident=1.0,
        n_substrate=1.5,
    )
    assert result.reflectance == pytest.approx(0.04, abs=1e-12)
    assert result.transmittance == pytest.approx(0.96, abs=1e-12)
    assert result.unknown_count == 2
    assert result.conservation_residual <= 1e-12


def test_matched_media_are_transparent() -> None:
    result = solve_reference(
        550.0,
        (),
        angle_deg=0.0,
        polarization="s",
        n_incident=1.5,
        n_substrate=1.5,
    )
    assert result.reflectance == pytest.approx(0.0, abs=1e-12)
    assert result.transmittance == pytest.approx(1.0, abs=1e-12)


def test_zero_thickness_layer_is_identity() -> None:
    bare = solve_reference(
        550.0,
        (),
        angle_deg=0.0,
        polarization="s",
        n_incident=1.0,
        n_substrate=1.5,
    )
    zero = solve_reference(
        550.0,
        ((2.0, 0.0),),
        angle_deg=0.0,
        polarization="s",
        n_incident=1.0,
        n_substrate=1.5,
    )
    assert zero.reflectance == pytest.approx(bare.reflectance, abs=1e-12)
    assert zero.transmittance == pytest.approx(bare.transmittance, abs=1e-12)
    assert zero.unknown_count == 4


def test_quarter_wave_film_cancels_normal_reflection() -> None:
    n_film = math.sqrt(1.5)
    thickness = 550.0 / (4.0 * n_film)
    result = solve_reference(
        550.0,
        ((n_film, thickness),),
        angle_deg=0.0,
        polarization="s",
        n_incident=1.0,
        n_substrate=1.5,
    )
    assert result.reflectance == pytest.approx(0.0, abs=1e-12)
    assert result.transmittance == pytest.approx(1.0, abs=1e-12)


def test_bare_brewster_p_minimum() -> None:
    result = solve_reference(
        550.0,
        (),
        angle_deg=math.degrees(math.atan(1.5)),
        polarization="p",
        n_incident=1.0,
        n_substrate=1.5,
    )
    assert result.reflectance < 1e-12
    assert result.transmittance == pytest.approx(1.0, abs=1e-12)


def test_nonpropagating_input_is_rejected() -> None:
    with pytest.raises(ReferenceSolveError):
        solve_reference(
            550.0,
            (),
            angle_deg=60.0,
            polarization="s",
            n_incident=1.5,
            n_substrate=1.0,
        )
