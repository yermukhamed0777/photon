"""Command-line interface across the same API used by Python callers."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from typing import TextIO

from photon._version import __version__
from photon.core.exceptions import PhotonError
from photon.io.indexed_sweep import load_indexed_sweep_file
from photon.io.json_io import load_stack_file
from photon.optics import sweep_thinfilm

CLI_SCHEMA_VERSION = "1.0"
EXIT_OK = 0
EXIT_INVALID_INPUT = 2


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="photon",
        description=(
            "Validate, simulate, and compare passive optical stacks, and run "
            "bounded thin-film and indexed-material sweeps."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    validate_parser = commands.add_parser(
        "validate",
        help="validate an optical-stack JSON file",
    )
    validate_parser.add_argument("path", metavar="FILE", help="stack JSON file")

    simulate_parser = commands.add_parser(
        "simulate",
        help="calculate scalar transmission for a stack JSON file",
    )
    simulate_parser.add_argument("path", metavar="FILE", help="stack JSON file")

    compare_parser = commands.add_parser(
        "compare",
        help="compare a baseline and a modified stack JSON file",
    )
    compare_parser.add_argument("baseline", metavar="BASELINE", help="baseline stack")
    compare_parser.add_argument("modified", metavar="MODIFIED", help="modified stack")
    sweep_parser = commands.add_parser(
        "sweep",
        help="run a bounded thin-film wavelength and angle sweep",
    )
    sweep_parser.add_argument(
        "--wavelength-nm",
        nargs="+",
        required=True,
        metavar="NM",
        help="ordered wavelengths in nanometres",
    )
    sweep_parser.add_argument(
        "--angle-deg",
        nargs="+",
        required=True,
        metavar="DEG",
        help="ordered angles in degrees from the surface normal",
    )
    sweep_parser.add_argument(
        "--polarization",
        required=True,
        metavar="P",
        help="s, p, or both",
    )
    sweep_parser.add_argument(
        "--n-incident",
        required=True,
        metavar="N",
        help="incident medium refractive index",
    )
    sweep_parser.add_argument(
        "--n-substrate",
        required=True,
        metavar="N",
        help="substrate medium refractive index",
    )
    sweep_parser.add_argument(
        "--layer",
        dest="layers",
        action="append",
        nargs=2,
        metavar=("N", "D"),
        help="repeat an index and thickness in nanometres; omit for a bare interface",
    )
    indexed_sweep_parser = commands.add_parser(
        "sweep-indexed",
        help="run an indexed thin-film sweep from a versioned JSON file",
    )
    indexed_sweep_parser.add_argument(
        "path",
        metavar="FILE",
        help="indexed-sweep JSON file",
    )
    return parser


def _emit(payload: dict[str, object], *, stream: TextIO | None = None) -> None:
    target = sys.stdout if stream is None else stream
    print(
        json.dumps(payload, ensure_ascii=True, indent=2, allow_nan=False),
        file=target,
    )


def _success(command: str) -> dict[str, object]:
    return {
        "schema_version": CLI_SCHEMA_VERSION,
        "kind": "photon.cli_result",
        "command": command,
    }


def _error(command: str | None, exc: Exception) -> dict[str, object]:
    return {
        "schema_version": CLI_SCHEMA_VERSION,
        "kind": "photon.cli_error",
        "command": command,
        "error_type": type(exc).__name__,
        "message": str(exc),
    }


def _run_validate(path: str) -> int:
    stack = load_stack_file(path)
    payload = _success("validate")
    payload.update(
        {
            "valid": True,
            "stack_name": stack.name,
            "layer_count": len(stack),
        }
    )
    _emit(payload)
    return EXIT_OK


def _run_simulate(path: str) -> int:
    stack = load_stack_file(path)
    payload = _success("simulate")
    payload.update(
        {
            "stack_name": stack.name,
            "result": stack.calculate_transmission().to_dict(),
        }
    )
    _emit(payload)
    return EXIT_OK


def _run_compare(baseline_path: str, modified_path: str) -> int:
    baseline = load_stack_file(baseline_path)
    modified = load_stack_file(modified_path)
    payload = _success("compare")
    payload.update(
        {
            "baseline_name": baseline.name,
            "modified_name": modified.name,
            "comparison": baseline.compare(modified).to_dict(),
        }
    )
    _emit(payload)
    return EXIT_OK


def _parse_float_token(token: str, name: str) -> float:
    try:
        return float(token)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be a real number.") from exc


def _parse_float_tokens(tokens: Sequence[str], name: str) -> tuple[float, ...]:
    return tuple(
        _parse_float_token(token, f"{name}[{index}]") for index, token in enumerate(tokens)
    )


def _parse_layers(
    raw_layers: Sequence[Sequence[str]] | None,
) -> tuple[tuple[float, float], ...]:
    if raw_layers is None:
        return ()
    parsed: list[tuple[float, float]] = []
    for index, pair in enumerate(raw_layers):
        parsed.append(
            (
                _parse_float_token(pair[0], f"layers[{index}][0]"),
                _parse_float_token(pair[1], f"layers[{index}][1]"),
            )
        )
    return tuple(parsed)


def _run_sweep(
    wavelength_tokens: Sequence[str],
    angle_tokens: Sequence[str],
    polarization: str,
    n_incident_token: str,
    n_substrate_token: str,
    raw_layers: Sequence[Sequence[str]] | None,
) -> int:
    result = sweep_thinfilm(
        _parse_float_tokens(wavelength_tokens, "wavelength_nm"),
        _parse_float_tokens(angle_tokens, "angle_deg"),
        _parse_layers(raw_layers),
        polarization=polarization,
        n_incident=_parse_float_token(n_incident_token, "n_incident"),
        n_substrate=_parse_float_token(n_substrate_token, "n_substrate"),
    )
    payload = _success("sweep")
    payload.update(result.to_dict())
    _emit(payload)
    return EXIT_OK


def _run_sweep_indexed(path: str) -> int:
    record = load_indexed_sweep_file(path)
    result = record.run()
    payload = _success("sweep-indexed")
    payload.update(result.to_dict())
    _emit(payload)
    return EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return a process exit code."""
    args = _parser().parse_args(argv)
    try:
        if args.command == "validate":
            return _run_validate(args.path)
        if args.command == "simulate":
            return _run_simulate(args.path)
        if args.command == "compare":
            return _run_compare(args.baseline, args.modified)
        if args.command == "sweep":
            return _run_sweep(
                args.wavelength_nm,
                args.angle_deg,
                args.polarization,
                args.n_incident,
                args.n_substrate,
                args.layers,
            )
        if args.command == "sweep-indexed":
            return _run_sweep_indexed(args.path)
    except (PhotonError, OSError, UnicodeError, ValueError, OverflowError) as exc:
        _emit(_error(getattr(args, "command", None), exc), stream=sys.stderr)
        return EXIT_INVALID_INPUT
    raise AssertionError(f"Unexpected command: {args.command!r}")


if __name__ == "__main__":
    sys.exit(main())
