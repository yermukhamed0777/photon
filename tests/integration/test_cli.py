"""Integration tests for the working Photon CLI."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from photon import OpticalLayer, OpticalStack
from photon.cli import main

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "photon", *args],
        cwd=PROJECT_ROOT,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def test_help_lists_working_commands() -> None:
    result = run_cli("--help")
    assert result.returncode == 0
    for command in ("validate", "simulate", "compare"):
        assert command in result.stdout


def test_version_flag() -> None:
    result = run_cli("--version")
    assert result.returncode == 0
    assert "0.1.0.dev0" in result.stdout


def test_validate_example_returns_json_summary() -> None:
    result = run_cli("validate", "data/examples/lcd_reference.json")
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    payload = json.loads(result.stdout)
    assert payload["kind"] == "photon.cli_result"
    assert payload["command"] == "validate"
    assert payload["valid"] is True
    assert payload["layer_count"] == 9
    assert payload["stack_name"] == "Illustrative LCD reference stack"


def test_simulate_example_returns_scalar_result() -> None:
    result = run_cli("simulate", "data/examples/lcd_reference.json")
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    simulation = payload["result"]
    assert simulation["model"] == "single_pass_scalar"
    assert simulation["total_transmittance"] == pytest.approx(0.071491437864)
    assert simulation["layer_count"] == 9
    assert len(simulation["stages"]) == 9
    assert any("Coherent interference" in item for item in simulation["assumptions"])


def test_compare_example_shows_external_filter_effect() -> None:
    result = run_cli(
        "compare",
        "data/examples/lcd_reference.json",
        "data/examples/lcd_external_filter.json",
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    comparison = payload["comparison"]
    assert comparison["baseline_total_transmittance"] == pytest.approx(0.071491437864)
    assert comparison["modified_total_transmittance"] == pytest.approx(0.0571931502912)
    assert comparison["relative_change"] == pytest.approx(-0.2)
    assert comparison["added_layer_ids"] == ["external-filter"]
    assert comparison["removed_layer_ids"] == []


def test_missing_file_exits_two_with_json_error() -> None:
    result = run_cli("validate", "data/examples/does-not-exist.json")
    assert result.returncode == 2
    assert result.stdout == ""
    payload = json.loads(result.stderr)
    assert payload["kind"] == "photon.cli_error"
    assert payload["command"] == "validate"
    assert payload["error_type"] == "FileNotFoundError"


def test_invalid_schema_exits_two_with_json_error(work_tmp: Path) -> None:
    path = work_tmp / "invalid.json"
    payload = {
        "schema_version": "2.0",
        "kind": "photon.optical_stack",
        "units": {
            "wavelength": "nm",
            "transmittance": "1",
            "reflectance": "1",
            "absorptance": "1",
            "thickness": "explicit per layer",
        },
        "stack": {"layers": []},
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    result = run_cli("validate", str(path))
    assert result.returncode == 2
    payload = json.loads(result.stderr)
    assert payload["error_type"] == "SerializationError"
    assert "unsupported schema version" in payload["message"]


def test_malformed_json_exits_two(work_tmp: Path) -> None:
    path = work_tmp / "malformed.json"
    path.write_text("{not valid json", encoding="utf-8")
    result = run_cli("simulate", str(path))
    assert result.returncode == 2
    payload = json.loads(result.stderr)
    assert payload["command"] == "simulate"
    assert "Invalid JSON" in payload["message"]


def test_validate_accepts_bom_prefixed_file(work_tmp: Path) -> None:
    source = (PROJECT_ROOT / "data" / "examples" / "lcd_reference.json").read_text(encoding="utf-8")
    path = work_tmp / "bom.json"
    path.write_text(source, encoding="utf-8-sig")
    result = run_cli("validate", str(path))
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["valid"] is True


def test_unknown_command_is_argparse_error() -> None:
    result = run_cli("not-a-command")
    assert result.returncode == 2
    assert "invalid choice" in result.stderr


def test_missing_required_argument_is_argparse_error() -> None:
    result = run_cli("validate")
    assert result.returncode == 2
    assert "required" in result.stderr


def test_main_entry_point_dispatches_to_library_api(capsys: pytest.CaptureFixture[str]) -> None:
    baseline = str(PROJECT_ROOT / "data" / "examples" / "lcd_reference.json")
    modified = str(PROJECT_ROOT / "data" / "examples" / "lcd_external_filter.json")

    assert main(["validate", baseline]) == 0
    assert json.loads(capsys.readouterr().out)["valid"] is True

    assert main(["simulate", baseline]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["layer_count"] == 9

    assert main(["compare", baseline, modified]) == 0
    assert json.loads(capsys.readouterr().out)["comparison"]["added_layer_ids"] == [
        "external-filter"
    ]

    missing = str(PROJECT_ROOT / "data" / "examples" / "missing.json")
    assert main(["validate", missing]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert json.loads(captured.err)["error_type"] == "FileNotFoundError"


@pytest.mark.parametrize(
    ("label", "literal"),
    [
        ("huge-int", str(10**400)),
        ("digit-limit-int", "9" * 5000),
        ("overflow-float", "1e999"),
    ],
)
def test_large_or_nonfinite_json_numbers_exit_two(
    work_tmp: Path,
    label: str,
    literal: str,
) -> None:
    base = OpticalStack([OpticalLayer(id="a", name="A", transmittance=0.5)]).to_json()
    text = base.replace('"transmittance": 0.5', f'"transmittance": {literal}')
    assert literal in text
    path = work_tmp / f"{label}.json"
    path.write_text(text, encoding="utf-8")
    result = run_cli("simulate", str(path))
    assert result.returncode == 2
    assert result.stdout == ""
    payload = json.loads(result.stderr)
    assert payload["kind"] == "photon.cli_error"
    assert payload["error_type"] in {"SerializationError", "ValueError"}
    assert "finite" in payload["message"].lower() or "invalid json" in payload["message"].lower()
