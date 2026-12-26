"""Integration and negative tests for the material-record CLI commands."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from photon.cli import main
from photon.io.material_record import save_material_file
from photon.materials import OpticalMaterial

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def make_material() -> OpticalMaterial:
    return OpticalMaterial(
        material_id="synthetic-cli-film",
        version_id="v1",
        wavelengths=[400.0, 500.0, 700.0],
        indices=[1.5, 1.52, 1.55],
        classification="synthetic",
        source_ids=["synthetic-fixture-cli"],
        wavelength_unit="nm",
        table_uncertainties=[0.001, None, 0.002],
        temperature_k=293.15,
        conditions={"environment": "air"},
    )


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "photon", *args],
        cwd=PROJECT_ROOT,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def _material_file(tmp_path: Path) -> Path:
    path = tmp_path / "material.json"
    save_material_file(make_material(), path)
    return path


def test_material_inspect_returns_stable_summary(tmp_path: Path) -> None:
    path = _material_file(tmp_path)
    result = run_cli("material-inspect", str(path))
    assert result.returncode == 0
    assert result.stderr == ""
    payload = json.loads(result.stdout)
    assert payload["kind"] == "photon.cli_result"
    assert payload["command"] == "material-inspect"
    assert payload["material_id"] == "synthetic-cli-film"
    assert payload["wavelength_unit"] == "nm"
    assert payload["classification"] == "synthetic"
    assert payload["sample_count"] == 3
    assert payload["valid_range"] == [400.0, 700.0]
    assert payload["temperature_k"] == 293.15


def test_material_inspect_query_is_deterministic(tmp_path: Path) -> None:
    path = _material_file(tmp_path)
    result = run_cli("material-inspect", str(path), "--wavelength", "450")
    payload = json.loads(result.stdout)
    assert result.returncode == 0
    assert payload["query"] == {
        "wavelength": 450.0,
        "unit": "nm",
        "wavelength_nm": 450.0,
        "refractive_index": pytest.approx(1.51),
        "interpolated": True,
    }
    second = run_cli("material-inspect", str(path), "--wavelength", "450")
    assert second.stdout == result.stdout


def test_material_validate_success(tmp_path: Path) -> None:
    path = _material_file(tmp_path)
    result = run_cli("material-validate", str(path))
    assert result.returncode == 0
    payload = json.loads(result.stdout)
    assert payload["command"] == "material-validate"
    assert payload["valid"] is True
    assert payload["version_id"] == "v1"


def test_material_commands_reject_bad_inputs_without_stdout(tmp_path: Path) -> None:
    missing = tmp_path / "missing.json"
    for command in ("material-inspect", "material-validate"):
        result = run_cli(command, str(missing))
        assert result.returncode == 2
        assert result.stdout == ""
        assert json.loads(result.stderr)["kind"] == "photon.cli_error"

    path = _material_file(tmp_path)
    out_of_range = run_cli("material-inspect", str(path), "--wavelength", "701")
    assert out_of_range.returncode == 2
    assert out_of_range.stdout == ""
    assert json.loads(out_of_range.stderr)["error_type"] == "SpectralRangeError"

    bad_unit = run_cli("material-inspect", str(path), "--wavelength", "500", "--unit", "cm")
    assert bad_unit.returncode == 2
    assert bad_unit.stdout == ""

    malformed = tmp_path / "malformed.json"
    malformed.write_text('{"schema_version": "1.0"}', encoding="utf-8")
    invalid = run_cli("material-validate", str(malformed))
    assert invalid.returncode == 2
    assert invalid.stdout == ""


def test_help_lists_new_commands_without_removing_prior_commands() -> None:
    result = run_cli("--help")
    assert result.returncode == 0
    for command in (
        "validate",
        "simulate",
        "compare",
        "sweep",
        "sweep-indexed",
        "screen-grid",
        "compare-sampling",
        "material-inspect",
        "material-validate",
    ):
        assert command in result.stdout


def test_existing_stack_validate_command_still_works() -> None:
    path = PROJECT_ROOT / "data" / "examples" / "lcd_reference.json"
    assert path.is_file()
    result = run_cli("validate", str(path))
    assert result.returncode == 0
    assert json.loads(result.stdout)["command"] == "validate"


def test_in_process_main_returns_exit_codes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = _material_file(tmp_path)
    assert main(["material-validate", str(path)]) == 0
    assert json.loads(capsys.readouterr().out)["valid"] is True
    assert main(["material-inspect", str(tmp_path / "missing.json")]) == 2
    error = json.loads(capsys.readouterr().err)
    assert error["kind"] == "photon.cli_error"
