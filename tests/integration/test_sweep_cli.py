"""Subprocess tests for the bounded `photon sweep` command."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from photon.optics import thinfilm_oblique

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LAYERS = ((1.33, 70.0), (1.80, 110.0))


def run_cli(
    *args: str,
    cwd: Path = PROJECT_ROOT,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "photon", *args],
        cwd=cwd,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def sweep_args(
    *,
    wavelengths: tuple[str, ...] = ("450", "550"),
    angles: tuple[str, ...] = ("0", "45"),
    polarization: str = "both",
    n_incident: str = "1",
    n_substrate: str = "1.5",
    layers: tuple[tuple[str, str], ...] = (),
) -> tuple[str, ...]:
    args = [
        "sweep",
        "--wavelength-nm",
        *wavelengths,
        "--angle-deg",
        *angles,
        "--polarization",
        polarization,
        "--n-incident",
        n_incident,
        "--n-substrate",
        n_substrate,
    ]
    for pair in layers:
        args.extend(("--layer", *pair))
    return tuple(args)


def error_payload(result: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    assert result.returncode == 2
    assert result.stdout == ""
    assert "Traceback" not in result.stdout + result.stderr
    payload = json.loads(result.stderr)
    assert payload["kind"] == "photon.cli_error"
    assert payload["command"] == "sweep"
    return payload


def test_sweep_help_is_listed_and_documented() -> None:
    top_level = run_cli("--help")
    assert top_level.returncode == 0
    for command in ("validate", "simulate", "compare", "sweep"):
        assert command in top_level.stdout
    help_result = run_cli("sweep", "--help")
    assert help_result.returncode == 0
    for option in (
        "--wavelength-nm",
        "--angle-deg",
        "--polarization",
        "--n-incident",
        "--n-substrate",
        "--layer",
    ):
        assert option in help_result.stdout


def test_acceptance_command_matches_api_and_regression_anchors(work_tmp: Path) -> None:
    result = run_cli(
        *sweep_args(
            wavelengths=("450", "550", "650"),
            angles=("0", "45", "60"),
            layers=(("1.33", "70"), ("1.80", "110")),
        ),
        cwd=work_tmp,
    )
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    assert list(work_tmp.iterdir()) == []
    payload = json.loads(result.stdout)
    assert set(payload) == {
        "schema_version",
        "kind",
        "command",
        "model",
        "result_basis",
        "units",
        "assumptions",
        "inputs",
        "row_count",
        "rows",
    }
    assert payload["kind"] == "photon.cli_result"
    assert payload["command"] == "sweep"
    assert payload["model"] == "photon.optics.thinfilm_oblique"
    assert payload["result_basis"] == "simulation"
    assert payload["row_count"] == 18
    assert len(payload["rows"]) == 18
    assert payload["inputs"] == {
        "wavelength_nm": [450.0, 550.0, 650.0],
        "angle_deg": [0.0, 45.0, 60.0],
        "polarization": "both",
        "n_incident": 1.0,
        "n_substrate": 1.5,
        "layers": [
            {"n": 1.33, "thickness_nm": 70.0},
            {"n": 1.80, "thickness_nm": 110.0},
        ],
    }
    expected_order = [
        (wavelength, angle, channel)
        for wavelength in (450.0, 550.0, 650.0)
        for angle in (0.0, 45.0, 60.0)
        for channel in ("s", "p")
    ]
    assert [
        (row["wavelength_nm"], row["angle_deg"], row["polarization"]) for row in payload["rows"]
    ] == expected_order
    assert all(
        set(row)
        == {
            "wavelength_nm",
            "angle_deg",
            "polarization",
            "reflectance",
            "transmittance",
        }
        for row in payload["rows"]
    )

    anchors: dict[tuple[float, float, str], float] = {}
    for row in payload["rows"]:
        expected_r, expected_t = thinfilm_oblique(
            row["wavelength_nm"],
            LAYERS,
            angle_deg=row["angle_deg"],
            polarization=row["polarization"],
            n_incident=1.0,
            n_substrate=1.5,
        )
        assert row["reflectance"] == pytest.approx(
            expected_r,
            rel=1e-12,
            abs=1e-15,
        )
        assert row["transmittance"] == pytest.approx(
            expected_t,
            rel=1e-12,
            abs=1e-15,
        )
        assert math.isfinite(row["reflectance"])
        assert math.isfinite(row["transmittance"])
        assert abs(row["reflectance"] + row["transmittance"] - 1.0) <= 1e-9
        anchors[(row["wavelength_nm"], row["angle_deg"], row["polarization"])] = row["reflectance"]
    assert anchors[(550.0, 45.0, "s")] == pytest.approx(
        0.05951378331970633,
        abs=1e-12,
    )
    assert anchors[(550.0, 45.0, "p")] == pytest.approx(
        0.018271250674389658,
        abs=1e-12,
    )


def test_sweep_preserves_unsorted_repeated_inputs_and_layers() -> None:
    result = run_cli(
        *sweep_args(
            wavelengths=("650", "450", "650"),
            angles=("60", "0", "60"),
            polarization="s",
            layers=(("1.33", "70"), ("1.80", "110"), ("1.33", "70")),
        )
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["inputs"]["wavelength_nm"] == [650.0, 450.0, 650.0]
    assert payload["inputs"]["angle_deg"] == [60.0, 0.0, 60.0]
    assert payload["inputs"]["layers"] == [
        {"n": 1.33, "thickness_nm": 70.0},
        {"n": 1.80, "thickness_nm": 110.0},
        {"n": 1.33, "thickness_nm": 70.0},
    ]
    assert [(row["wavelength_nm"], row["angle_deg"]) for row in payload["rows"]] == [
        (650.0, 60.0),
        (650.0, 0.0),
        (650.0, 60.0),
        (450.0, 60.0),
        (450.0, 0.0),
        (450.0, 60.0),
        (650.0, 60.0),
        (650.0, 0.0),
        (650.0, 60.0),
    ]


def test_sweep_bare_interface_zero_degrees_both_channels() -> None:
    result = run_cli(
        *sweep_args(
            wavelengths=("550",),
            angles=("0",),
            polarization="both",
            n_incident="1",
            n_substrate="1.5",
        )
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["inputs"]["layers"] == []
    assert [row["polarization"] for row in payload["rows"]] == ["s", "p"]
    for row in payload["rows"]:
        assert row["reflectance"] == pytest.approx(0.04, abs=1e-12)
        assert row["transmittance"] == pytest.approx(0.96, abs=1e-12)


@pytest.mark.parametrize(
    "overrides",
    [
        {"wavelengths": ("nan",)},
        {"wavelengths": ("inf",)},
        {"wavelengths": ("1e100000",)},
        {"wavelengths": ("9" * 5000,)},
        {"wavelengths": ("not-a-number",)},
        {"angles": ("-1",)},
        {"angles": ("90",)},
        {"angles": ("inf",)},
        {"polarization": "S"},
        {"n_incident": "nan"},
        {"layers": (("nan", "70"),)},
    ],
    ids=[
        "nan-wavelength",
        "inf-wavelength",
        "huge-exponent-wavelength",
        "huge-integer-wavelength",
        "nonnumeric-wavelength",
        "negative-angle",
        "right-angle",
        "inf-angle",
        "invalid-polarization",
        "nan-incident-index",
        "nan-layer-index",
    ],
)
def test_invalid_sweep_data_produces_structured_errors(overrides: dict[str, object]) -> None:
    result = run_cli(*sweep_args(**overrides))  # type: ignore[arg-type]
    payload = error_payload(result)
    assert payload["error_type"] in {"OpticalValidationError", "ValueError"}
    assert payload["message"]


def test_glass_to_air_failure_on_last_row_produces_no_partial_table() -> None:
    result = run_cli(
        *sweep_args(
            wavelengths=("550",),
            angles=("0", "60"),
            polarization="s",
            n_incident="1.5",
            n_substrate="1",
        )
    )
    payload = error_payload(result)
    assert payload["error_type"] == "OpticalValidationError"
    message = payload["message"]
    assert "Sweep case 2" in message
    assert "angle_deg=60" in message
