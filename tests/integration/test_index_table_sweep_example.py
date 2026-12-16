"""Integration checks for the synthetic index-table sweep example."""

from __future__ import annotations

import importlib.util
import math
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = PROJECT_ROOT / "examples" / "index_table_sweep.py"


def load_example() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "index_table_sweep_example",
        EXAMPLE,
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_importing_example_has_no_output_or_file_side_effects(
    work_tmp: Path,
) -> None:
    code = (
        "import importlib.util\n"
        "import sys\n"
        f"spec = importlib.util.spec_from_file_location("
        f"'index_table_sweep_example', {str(EXAMPLE)!r})\n"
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


def test_example_prints_20_synthetic_rows_and_writes_no_file(
    work_tmp: Path,
) -> None:
    result = subprocess.run(
        [sys.executable, str(EXAMPLE)],
        cwd=work_tmp,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    assert "Synthetic index-table sweep" in result.stdout
    assert "Synthetic inputs; not measured data" in result.stdout
    assert "delta R" in result.stdout
    assert "Rows: 20 (four at 550 nm)" in result.stdout
    assert "550 nm max |delta R|" in result.stdout
    assert "Off-center max |delta R|" in result.stdout
    assert "No file was written." in result.stdout
    assert list(work_tmp.iterdir()) == []


def test_example_rows_match_api_and_required_differences() -> None:
    example = load_example()
    rows = example.calculate_rows()
    assert len(rows) == 20
    expected_keys = [
        (wavelength, angle, polarization)
        for wavelength in (450.0, 500.0, 550.0, 600.0, 650.0)
        for angle in (0.0, 45.0)
        for polarization in ("s", "p")
    ]
    assert [(row.wavelength_nm, row.angle_deg, row.polarization) for row in rows] == expected_keys
    assert all(
        row.delta_reflectance
        == pytest.approx(
            row.table_reflectance - row.constant_reflectance,
            abs=1e-15,
        )
        for row in rows
    )
    at_550 = [row for row in rows if row.wavelength_nm == 550.0]
    off_center = [row for row in rows if row.wavelength_nm != 550.0]
    assert len(at_550) == 4
    assert all(abs(row.delta_reflectance) <= 1e-12 for row in at_550)
    assert any(abs(row.delta_reflectance) > 1e-6 for row in off_center)
    assert all(
        math.isfinite(row.table_reflectance) and math.isfinite(row.constant_reflectance)
        for row in rows
    )
