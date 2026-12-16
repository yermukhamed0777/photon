"""Integration checks for the anti-reflection demo."""

from __future__ import annotations

import csv
import math
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

from photon.optics import thinfilm_interference

PROJECT_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = PROJECT_ROOT / "examples" / "anti_reflection.py"
N_FILM = math.sqrt(1.5)
FILM_THICKNESS_NM = 550.0 / (4.0 * N_FILM)


def run_example(
    cwd: Path,
    *args: str,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(EXAMPLE), *args],
        cwd=cwd,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def test_importing_example_has_no_file_side_effects(work_tmp: Path) -> None:
    code = (
        "import importlib.util\n"
        "import sys\n"
        f"spec = importlib.util.spec_from_file_location("
        f"'anti_reflection_example', {str(EXAMPLE)!r})\n"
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


def test_demo_writes_no_file_by_default(work_tmp: Path) -> None:
    result = run_example(work_tmp)
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    assert "550.0" in result.stdout
    assert "650.0" in result.stdout
    assert "No file was written" in result.stdout
    assert list(work_tmp.iterdir()) == []


def test_demo_csv_matches_api_values(work_tmp: Path) -> None:
    output = work_tmp / "anti_reflection.csv"
    result = run_example(work_tmp, "--output", str(output))
    assert result.returncode == 0, result.stderr
    assert output.exists()
    rows = list(
        csv.DictReader(
            output.read_text(encoding="utf-8").splitlines(),
        )
    )
    assert len(rows) == 10
    assert set(row["Description"] for row in rows) == {
        "Bare interface",
        "Quarter-wave AR coating",
    }
    wavelengths = {float(row["Wavelength (nm)"]) for row in rows}
    assert wavelengths == {450.0, 500.0, 550.0, 600.0, 650.0}
    assert 550.0 in wavelengths
    assert any(wavelength != 550.0 for wavelength in wavelengths)

    for row in rows:
        wavelength = float(row["Wavelength (nm)"])
        description = row["Description"]
        layers: Sequence[tuple[float, float]] = (
            [] if description == "Bare interface" else [(N_FILM, FILM_THICKNESS_NM)]
        )
        expected_r, expected_t = thinfilm_interference(
            wavelength,
            layers,
            n_incident=1.0,
            n_substrate=1.5,
        )
        assert float(row["R"]) == pytest.approx(expected_r, rel=1e-12, abs=1e-15)
        assert float(row["T"]) == pytest.approx(expected_t, rel=1e-12, abs=1e-15)


def test_demo_refuses_to_overwrite_existing_output(work_tmp: Path) -> None:
    output = work_tmp / "existing.csv"
    first = run_example(work_tmp, "--output", str(output))
    assert first.returncode == 0, first.stderr
    original = output.read_bytes()

    second = run_example(work_tmp, "--output", str(output))
    assert second.returncode == 1
    assert "refusing to overwrite existing file" in second.stderr
    assert output.read_bytes() == original
