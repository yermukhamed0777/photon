"""Integration checks for the angular-reflectance demo."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

from photon.optics import thinfilm_oblique

PROJECT_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = PROJECT_ROOT / "examples" / "angular_reflectance.py"


def load_example() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "angular_reflectance_example",
        EXAMPLE,
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def run_example(cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(EXAMPLE)],
        cwd=cwd,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def test_importing_example_has_no_output_or_file_side_effects(
    work_tmp: Path,
) -> None:
    code = (
        "import importlib.util\n"
        "import sys\n"
        f"spec = importlib.util.spec_from_file_location("
        f"'angular_reflectance_example', {str(EXAMPLE)!r})\n"
        "module = importlib.util.module_from_spec(spec)\n"
        "assert spec.loader is not None\n"
        "sys.modules[spec.name] = module\n"
        "spec.loader.exec_module(module)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=work_tmp,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == ""
    assert list(work_tmp.iterdir()) == []


def test_demo_prints_table_and_writes_no_file_by_default(work_tmp: Path) -> None:
    result = run_example(work_tmp)
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    assert "Synthetic" in result.stdout
    assert "Synthetic inputs; not measured data." in result.stdout
    assert "Bare interface" in result.stdout
    assert "Quarter-wave coating" in result.stdout
    assert "Brewster" in result.stdout
    assert "coated - bare p R" in result.stdout
    assert "No file was written." in result.stdout
    assert list(work_tmp.iterdir()) == []


def test_demo_rows_agree_with_oblique_api() -> None:
    example = load_example()
    rows = example.calculate_rows()
    assert len(rows) == 20
    expected_angles = {
        0.0,
        30.0,
        45.0,
        example.BARE_BREWSTER_ANGLE_DEG,
        60.0,
    }
    assert {row.angle_deg for row in rows} == expected_angles
    assert {row.case for row in rows} == {
        example.BARE_CASE,
        example.COATED_CASE,
    }
    assert {row.polarization for row in rows} == {"s", "p"}

    layers_by_case = {
        example.BARE_CASE: [],
        example.COATED_CASE: [(example.N_FILM, example.QUARTER_WAVE_THICKNESS_NM)],
    }
    for row in rows:
        expected_r, expected_t = thinfilm_oblique(
            example.DESIGN_WAVELENGTH_NM,
            layers_by_case[row.case],
            angle_deg=row.angle_deg,
            polarization=row.polarization,
            n_incident=example.N_AIR,
            n_substrate=example.N_GLASS,
        )
        assert row.reflectance == pytest.approx(
            expected_r,
            rel=1e-12,
            abs=1e-15,
        )
        assert row.transmittance == pytest.approx(
            expected_t,
            rel=1e-12,
            abs=1e-15,
        )

    brewster_rows = [row for row in rows if row.angle_deg == example.BARE_BREWSTER_ANGLE_DEG]
    assert len(brewster_rows) == 4
    bare_p = next(
        row for row in brewster_rows if row.case == example.BARE_CASE and row.polarization == "p"
    )
    coated_p = next(
        row for row in brewster_rows if row.case == example.COATED_CASE and row.polarization == "p"
    )
    assert bare_p.reflectance < 1e-12
    assert coated_p.reflectance != pytest.approx(
        bare_p.reflectance,
        abs=1e-12,
    )
