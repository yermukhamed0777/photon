"""Always-on checks for the optional ``tmm`` comparison extra."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from benchmarks import tmm_comparison

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_benchmark_extra_declares_tmm_and_runtime_stays_numpy_only() -> None:
    text = (PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'dependencies = ["numpy>=1.23"]' in text
    assert "benchmark = [" in text
    assert "tmm>=" in text
    runtime_block = text.split("[project.optional-dependencies]", maxsplit=1)[0]
    assert "tmm" not in runtime_block


def test_comparison_module_imports_without_requiring_tmm() -> None:
    cases = tmm_comparison.comparison_cases()
    assert cases
    families = {case.family for case in cases}
    assert families == {"normal", "oblique"}
    assert any(case.solver == "thinfilm_interference" for case in cases)
    assert any(case.polarization == "s" for case in cases)
    assert any(case.polarization == "p" for case in cases)
    assert any("quarter-wave-stack" in case.case_id for case in cases)


def test_missing_tmm_is_reported_without_importing_the_solver(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(tmm_comparison, "tmm_available", lambda: False)
    with pytest.raises(tmm_comparison.TmmUnavailableError, match="photon\\[benchmark\\]"):
        tmm_comparison.run_comparison()
    exit_code = tmm_comparison.main()
    captured = capsys.readouterr()
    report = json.loads(captured.out)
    assert exit_code == 0
    assert report["skipped"] is True
    assert report["passed"] is False
