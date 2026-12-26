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
from photon.io.material_record import load_material_file
from photon.materials import OpticalMaterial
from photon.optics import sweep_thinfilm
from photon.ranking import (
    compare_grid_sampling,
    rank_scenario_candidates,
    rank_thickness_candidates,
    rank_thickness_grid,
    robust_screen_thickness_grid,
    screen_thickness_grid,
)
from photon.sensitivity import thickness_sensitivity

CLI_SCHEMA_VERSION = "1.0"
EXIT_OK = 0
EXIT_NO_QUALIFYING_DESIGN = 1
EXIT_INVALID_INPUT = 2


def _add_grid_screen_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "path",
        metavar="FILE",
        help="indexed-sweep JSON file",
    )
    parser.add_argument(
        "--layer-a",
        required=True,
        metavar="N",
        help="zero-based index of the first varied layer",
    )
    parser.add_argument(
        "--offset-a-nm",
        nargs="+",
        required=True,
        metavar="NM",
        help="ordered offsets in nanometres for the first layer",
    )
    parser.add_argument(
        "--layer-b",
        required=True,
        metavar="N",
        help="zero-based index of the second varied layer",
    )
    parser.add_argument(
        "--offset-b-nm",
        nargs="+",
        required=True,
        metavar="NM",
        help="ordered offsets in nanometres for the second layer",
    )
    parser.add_argument(
        "--objective",
        required=True,
        metavar="OBJECTIVE",
        help="qualifying selection objective: mean-r or max-r",
    )
    parser.add_argument(
        "--mean-r-limit",
        required=True,
        metavar="FRACTION",
        help="required user-defined mean reflectance ceiling in [0, 1]",
    )
    parser.add_argument(
        "--peak-r-limit",
        required=True,
        metavar="FRACTION",
        help="required user-defined peak reflectance ceiling in [0, 1]",
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="photon",
        description=(
            "Validate, simulate, and compare passive optical stacks, and run "
            "bounded thin-film, indexed-material, and sensitivity studies."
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
    sensitivity_parser = commands.add_parser(
        "sensitivity",
        help="compare one film thickness across an indexed sweep",
    )
    sensitivity_parser.add_argument(
        "path",
        metavar="FILE",
        help="indexed-sweep JSON file",
    )
    sensitivity_parser.add_argument(
        "--layer-index",
        required=True,
        metavar="N",
        help="zero-based layer index to vary",
    )
    sensitivity_parser.add_argument(
        "--offset-nm",
        nargs="+",
        required=True,
        metavar="NM",
        help="ordered thickness offsets in nanometres",
    )
    ranking_parser = commands.add_parser(
        "rank-thickness",
        help="score and rank explicitly supplied film-thickness offsets",
    )
    ranking_parser.add_argument(
        "path",
        metavar="FILE",
        help="indexed-sweep JSON file",
    )
    ranking_parser.add_argument(
        "--layer-index",
        required=True,
        metavar="N",
        help="zero-based layer index to vary",
    )
    ranking_parser.add_argument(
        "--offset-nm",
        nargs="+",
        required=True,
        metavar="NM",
        help="ordered thickness offsets in nanometres to score",
    )
    ranking_parser.add_argument(
        "--objective",
        required=True,
        metavar="OBJECTIVE",
        help="minimization objective: mean-r or max-r",
    )
    scenarios_parser = commands.add_parser(
        "rank-scenarios",
        help="rank film-thickness candidates across explicit deviations",
    )
    scenarios_parser.add_argument(
        "path",
        metavar="FILE",
        help="indexed-sweep JSON file",
    )
    scenarios_parser.add_argument(
        "--layer-index",
        required=True,
        metavar="N",
        help="zero-based layer index to vary",
    )
    scenarios_parser.add_argument(
        "--candidate-nm",
        nargs="+",
        required=True,
        metavar="NM",
        help=("ordered candidate thickness offsets in nanometres, relative to the input thickness"),
    )
    scenarios_parser.add_argument(
        "--deviation-nm",
        nargs="+",
        required=True,
        metavar="NM",
        help=(
            "ordered deviations in nanometres relative to each candidate; an "
            "explicit zero deviation is required"
        ),
    )
    grid_parser = commands.add_parser(
        "rank-grid",
        help="rank a joint two-film thickness grid",
    )
    grid_parser.add_argument(
        "path",
        metavar="FILE",
        help="indexed-sweep JSON file",
    )
    grid_parser.add_argument(
        "--layer-a",
        required=True,
        metavar="N",
        help="zero-based index of the first varied layer",
    )
    grid_parser.add_argument(
        "--offset-a-nm",
        nargs="+",
        required=True,
        metavar="NM",
        help="ordered offsets in nanometres for the first layer",
    )
    grid_parser.add_argument(
        "--layer-b",
        required=True,
        metavar="N",
        help="zero-based index of the second varied layer",
    )
    grid_parser.add_argument(
        "--offset-b-nm",
        nargs="+",
        required=True,
        metavar="NM",
        help="ordered offsets in nanometres for the second layer",
    )
    grid_parser.add_argument(
        "--objective",
        required=True,
        metavar="OBJECTIVE",
        help="minimization objective: mean-r or max-r",
    )
    screen_parser = commands.add_parser(
        "screen-grid",
        help="screen a joint two-film thickness grid against reflectance ceilings",
    )
    _add_grid_screen_args(screen_parser)
    robust_screen_parser = commands.add_parser(
        "robust-screen-grid",
        help="screen a joint grid against ceilings on upper-bound reflectance",
    )
    _add_grid_screen_args(robust_screen_parser)
    comparison_parser = commands.add_parser(
        "compare-sampling",
        help="compare screening on original and nested refined sampling grids",
    )
    comparison_parser.add_argument(
        "path",
        metavar="FILE",
        help="indexed-sweep JSON file",
    )
    comparison_parser.add_argument(
        "--layer-a",
        required=True,
        metavar="N",
        help="zero-based index of the first varied layer",
    )
    comparison_parser.add_argument(
        "--offset-a-nm",
        nargs="+",
        required=True,
        metavar="NM",
        help="ordered offsets in nanometres for the first layer",
    )
    comparison_parser.add_argument(
        "--layer-b",
        required=True,
        metavar="N",
        help="zero-based index of the second varied layer",
    )
    comparison_parser.add_argument(
        "--offset-b-nm",
        nargs="+",
        required=True,
        metavar="NM",
        help="ordered offsets in nanometres for the second layer",
    )
    comparison_parser.add_argument(
        "--objective",
        required=True,
        metavar="OBJECTIVE",
        help="qualifying selection objective: mean-r or max-r",
    )
    comparison_parser.add_argument(
        "--mean-r-limit",
        required=True,
        metavar="FRACTION",
        help="required user-defined mean reflectance ceiling in [0, 1]",
    )
    comparison_parser.add_argument(
        "--peak-r-limit",
        required=True,
        metavar="FRACTION",
        help="required user-defined peak reflectance ceiling in [0, 1]",
    )
    comparison_parser.add_argument(
        "--refined-wavelength-nm",
        nargs="+",
        required=True,
        metavar="NM",
        help="explicit refined wavelength axis retaining original endpoints",
    )
    comparison_parser.add_argument(
        "--refined-angle-deg",
        nargs="+",
        required=True,
        metavar="DEG",
        help="explicit refined angle axis retaining original endpoints",
    )
    material_inspect_parser = commands.add_parser(
        "material-inspect",
        help="inspect an optical-material JSON record",
    )
    material_inspect_parser.add_argument("path", metavar="FILE", help="optical-material JSON file")
    material_inspect_parser.add_argument(
        "--wavelength",
        metavar="VALUE",
        default=None,
        help="query wavelength in the record's declared unit (or --unit)",
    )
    material_inspect_parser.add_argument(
        "--unit",
        choices=("nm", "um"),
        default=None,
        help="explicit wavelength unit for the query",
    )
    material_validate_parser = commands.add_parser(
        "material-validate",
        help="validate an optical-material JSON record",
    )
    material_validate_parser.add_argument("path", metavar="FILE", help="optical-material JSON file")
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


def _material_summary(material: OpticalMaterial) -> dict[str, object]:
    lower, upper = material.valid_range
    return {
        "material_id": material.material_id,
        "version_id": material.version_id,
        "display_name": material.display_name,
        "wavelength_unit": material.wavelength_unit,
        "classification": material.classification.value,
        "sample_count": len(material.table.indices),
        "valid_range": [lower, upper],
        "source_ids": list(material.source_ids),
        "source_url": material.source_url,
        "doi": material.doi,
        "temperature_k": material.temperature_k,
        "conditions": dict(material.conditions),
        "uncertainty_metadata": dict(material.uncertainty_metadata),
    }


def _run_material_inspect(path: str, wavelength: str | None, unit: str | None) -> int:
    material = load_material_file(path)
    payload = _success("material-inspect")
    payload.update(_material_summary(material))
    if wavelength is not None:
        query = _parse_float_token(wavelength, "wavelength")
        selected = unit if unit is not None else material.wavelength_unit
        value = material.index_at(query, unit=selected)
        payload["query"] = {
            "wavelength": query,
            "unit": selected,
            "wavelength_nm": value.wavelength_nm,
            "refractive_index": float(value),
            "interpolated": value.is_interpolated,
        }
    _emit(payload)
    return EXIT_OK


def _run_material_validate(path: str) -> int:
    material = load_material_file(path)
    payload = _success("material-validate")
    payload.update({"valid": True, **_material_summary(material)})
    _emit(payload)
    return EXIT_OK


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


def _parse_layer_index_token(token: str) -> int:
    try:
        return int(token, 10)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("layer_index must be a zero-based integer.") from exc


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


def _run_sensitivity(
    path: str,
    layer_index_token: str,
    offset_tokens: Sequence[str],
) -> int:
    request = load_indexed_sweep_file(path)
    layer_index = _parse_layer_index_token(layer_index_token)
    offsets = _parse_float_tokens(offset_tokens, "offset_nm")
    result = thickness_sensitivity(
        request,
        layer_index=layer_index,
        offset_nm=offsets,
    )
    payload = _success("sensitivity")
    payload.update(result.to_dict())
    _emit(payload)
    return EXIT_OK


def _run_rank_thickness(
    path: str,
    layer_index_token: str,
    offset_tokens: Sequence[str],
    objective: str,
) -> int:
    request = load_indexed_sweep_file(path)
    layer_index = _parse_layer_index_token(layer_index_token)
    offsets = _parse_float_tokens(offset_tokens, "offset_nm")
    result = rank_thickness_candidates(
        request,
        layer_index=layer_index,
        offset_nm=offsets,
        objective=objective,  # type: ignore[arg-type]
    )
    payload = _success("rank-thickness")
    payload.update(result.to_dict())
    _emit(payload)
    return EXIT_OK


def _run_rank_scenarios(
    path: str,
    layer_index_token: str,
    candidate_tokens: Sequence[str],
    deviation_tokens: Sequence[str],
) -> int:
    request = load_indexed_sweep_file(path)
    layer_index = _parse_layer_index_token(layer_index_token)
    candidates = _parse_float_tokens(candidate_tokens, "candidate_nm")
    deviations = _parse_float_tokens(deviation_tokens, "deviation_nm")
    result = rank_scenario_candidates(
        request,
        layer_index=layer_index,
        candidate_nm=candidates,
        deviation_nm=deviations,
    )
    payload = _success("rank-scenarios")
    payload.update(result.to_dict())
    _emit(payload)
    return EXIT_OK


def _run_rank_grid(
    path: str,
    layer_a_token: str,
    offset_a_tokens: Sequence[str],
    layer_b_token: str,
    offset_b_tokens: Sequence[str],
    objective: str,
) -> int:
    request = load_indexed_sweep_file(path)
    layer_a = _parse_layer_index_token(layer_a_token)
    layer_b = _parse_layer_index_token(layer_b_token)
    offsets_a = _parse_float_tokens(offset_a_tokens, "offset_a_nm")
    offsets_b = _parse_float_tokens(offset_b_tokens, "offset_b_nm")
    result = rank_thickness_grid(
        request,
        layer_a=layer_a,
        layer_b=layer_b,
        offset_a_nm=offsets_a,
        offset_b_nm=offsets_b,
        objective=objective,
    )
    payload = _success("rank-grid")
    payload.update(result.to_dict())
    _emit(payload)
    return EXIT_OK


def _run_screen_grid(
    path: str,
    layer_a_token: str,
    offset_a_tokens: Sequence[str],
    layer_b_token: str,
    offset_b_tokens: Sequence[str],
    objective: str,
    mean_r_limit_token: str,
    peak_r_limit_token: str,
) -> int:
    request = load_indexed_sweep_file(path)
    layer_a = _parse_layer_index_token(layer_a_token)
    layer_b = _parse_layer_index_token(layer_b_token)
    offsets_a = _parse_float_tokens(offset_a_tokens, "offset_a_nm")
    offsets_b = _parse_float_tokens(offset_b_tokens, "offset_b_nm")
    mean_r_limit = _parse_float_token(mean_r_limit_token, "mean_r_limit")
    peak_r_limit = _parse_float_token(peak_r_limit_token, "peak_r_limit")
    result = screen_thickness_grid(
        request,
        layer_a=layer_a,
        layer_b=layer_b,
        offset_a_nm=offsets_a,
        offset_b_nm=offsets_b,
        objective=objective,
        mean_r_limit=mean_r_limit,
        peak_r_limit=peak_r_limit,
    )
    payload = _success("screen-grid")
    payload.update(result.to_dict())
    _emit(payload)
    return EXIT_OK if result.qualifying_count else EXIT_NO_QUALIFYING_DESIGN


def _run_robust_screen_grid(
    path: str,
    layer_a_token: str,
    offset_a_tokens: Sequence[str],
    layer_b_token: str,
    offset_b_tokens: Sequence[str],
    objective: str,
    mean_r_limit_token: str,
    peak_r_limit_token: str,
) -> int:
    request = load_indexed_sweep_file(path)
    layer_a = _parse_layer_index_token(layer_a_token)
    layer_b = _parse_layer_index_token(layer_b_token)
    offsets_a = _parse_float_tokens(offset_a_tokens, "offset_a_nm")
    offsets_b = _parse_float_tokens(offset_b_tokens, "offset_b_nm")
    mean_r_limit = _parse_float_token(mean_r_limit_token, "mean_r_limit")
    peak_r_limit = _parse_float_token(peak_r_limit_token, "peak_r_limit")
    result = robust_screen_thickness_grid(
        request,
        layer_a=layer_a,
        layer_b=layer_b,
        offset_a_nm=offsets_a,
        offset_b_nm=offsets_b,
        objective=objective,
        mean_r_limit=mean_r_limit,
        peak_r_limit=peak_r_limit,
    )
    payload = _success("robust-screen-grid")
    payload.update(result.to_dict())
    _emit(payload)
    return EXIT_OK if result.qualifying_ordinals else EXIT_NO_QUALIFYING_DESIGN


def _run_compare_sampling(
    path: str,
    layer_a_token: str,
    offset_a_tokens: Sequence[str],
    layer_b_token: str,
    offset_b_tokens: Sequence[str],
    objective: str,
    mean_r_limit_token: str,
    peak_r_limit_token: str,
    refined_wavelength_tokens: Sequence[str],
    refined_angle_tokens: Sequence[str],
) -> int:
    request = load_indexed_sweep_file(path)
    layer_a = _parse_layer_index_token(layer_a_token)
    layer_b = _parse_layer_index_token(layer_b_token)
    offsets_a = _parse_float_tokens(offset_a_tokens, "offset_a_nm")
    offsets_b = _parse_float_tokens(offset_b_tokens, "offset_b_nm")
    mean_r_limit = _parse_float_token(mean_r_limit_token, "mean_r_limit")
    peak_r_limit = _parse_float_token(peak_r_limit_token, "peak_r_limit")
    refined_wavelengths = _parse_float_tokens(
        refined_wavelength_tokens,
        "refined_wavelength_nm",
    )
    refined_angles = _parse_float_tokens(refined_angle_tokens, "refined_angle_deg")
    result = compare_grid_sampling(
        request,
        layer_a=layer_a,
        layer_b=layer_b,
        offset_a_nm=offsets_a,
        offset_b_nm=offsets_b,
        objective=objective,
        mean_r_limit=mean_r_limit,
        peak_r_limit=peak_r_limit,
        refined_wavelength_nm=refined_wavelengths,
        refined_angle_deg=refined_angles,
    )
    payload = _success("compare-sampling")
    payload.update(result.to_dict())
    _emit(payload)
    return EXIT_OK if result.refined.qualifying_count else EXIT_NO_QUALIFYING_DESIGN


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
        if args.command == "sensitivity":
            return _run_sensitivity(
                args.path,
                args.layer_index,
                args.offset_nm,
            )
        if args.command == "rank-scenarios":
            return _run_rank_scenarios(
                args.path,
                args.layer_index,
                args.candidate_nm,
                args.deviation_nm,
            )
        if args.command == "rank-grid":
            return _run_rank_grid(
                args.path,
                args.layer_a,
                args.offset_a_nm,
                args.layer_b,
                args.offset_b_nm,
                args.objective,
            )
        if args.command == "screen-grid":
            return _run_screen_grid(
                args.path,
                args.layer_a,
                args.offset_a_nm,
                args.layer_b,
                args.offset_b_nm,
                args.objective,
                args.mean_r_limit,
                args.peak_r_limit,
            )
        if args.command == "robust-screen-grid":
            return _run_robust_screen_grid(
                args.path,
                args.layer_a,
                args.offset_a_nm,
                args.layer_b,
                args.offset_b_nm,
                args.objective,
                args.mean_r_limit,
                args.peak_r_limit,
            )
        if args.command == "compare-sampling":
            return _run_compare_sampling(
                args.path,
                args.layer_a,
                args.offset_a_nm,
                args.layer_b,
                args.offset_b_nm,
                args.objective,
                args.mean_r_limit,
                args.peak_r_limit,
                args.refined_wavelength_nm,
                args.refined_angle_deg,
            )
        if args.command == "rank-thickness":
            return _run_rank_thickness(
                args.path,
                args.layer_index,
                args.offset_nm,
                args.objective,
            )
        if args.command == "material-inspect":
            return _run_material_inspect(args.path, args.wavelength, args.unit)
        if args.command == "material-validate":
            return _run_material_validate(args.path)
    except (PhotonError, OSError, UnicodeError, ValueError, OverflowError) as exc:
        _emit(_error(getattr(args, "command", None), exc), stream=sys.stderr)
        return EXIT_INVALID_INPUT
    raise AssertionError(f"Unexpected command: {args.command!r}")


if __name__ == "__main__":
    sys.exit(main())
