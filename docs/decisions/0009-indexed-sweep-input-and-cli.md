# ADR 0009 — Versioned Indexed-Sweep Input and CLI Experiment

- **Status:** Accepted for the Phase 1 files increment
- **Date:** 2026-12-16
- **Scope:** one self-contained `photon.indexed_sweep` JSON input, a typed
  record with strict loader/serializer, and a `photon sweep-indexed` command.
  The existing scalar-stack JSON, constant-index `sweep` command, result
  `to_dict()`, solver, and physical bounds are unchanged.

## Input contract

Each file is one UTF-8 JSON object, capped at 16 MiB before unbounded reading:

```json
{
  "schema_version": "1.0",
  "kind": "photon.indexed_sweep",
  "wavelength_nm": [450.0, 500.0],
  "angle_deg": [0.0, 45.0],
  "polarization": "both",
  "n_incident": 1.0,
  "n_substrate": 1.5,
  "layers": [
    {"thickness_nm": 100.0, "n": 1.46},
    {
      "thickness_nm": 70.0,
      "index_table": {
        "wavelengths_nm": [450.0, 550.0, 650.0],
        "indices": [1.50, 1.46, 1.44],
        "uncertainties": [null, 0.01, 0.0],
        "provenance": {
          "basis": "synthetic",
          "source_ids": ["synthetic:local-definition"],
          "conditions": {"definition": "local synthetic table"},
          "notes": "Not measured data."
        }
      }
    }
  ]
}
```

Top-level and layer objects reject unknown or missing fields. Each layer has
`thickness_nm` and exactly one of `n` or `index_table`. Tables require
`wavelengths_nm`, `indices`, and full provenance (`basis`, `source_ids`,
`conditions`, `notes`); `uncertainties` is optional. A missing or `null`
`uncertainties` field means no uncertainty vector; an array preserves explicit
zeros and per-sample `null`. No path references, directory scanning, URL
loading, or implicit output files exist.

The loader reuses the existing strict JSON behavior: duplicate keys at any
depth, non-finite numbers, oversized integers, invalid types, unsupported
versions/kinds, malformed UTF-8, excessive nesting, and schema violations raise
`SerializationError` (or a package error wrapping the underlying validator).
The existing 256-layer and 4096-row limits, table validation, provenance
requirements, and non-extrapolation remain in force. Loading does not search or
solve. The Python `max_bytes` override is validated before opening a path:
it must be a positive non-boolean integer whose extra byte fits the platform,
invalid values raise `SerializationError` without I/O, and large valid overrides
use bounded incremental reads. At the indexed-request boundary, table
provenance notes, source IDs, condition keys, and condition values must be
UTF-8-encodable; unpaired surrogates are rejected for parsed and directly
constructed requests, and serialization verifies finite UTF-8 output.

`IndexedSweepInput` preserves ordered waveforms, angles, duplicate layers,
table sample order, uncertainties, and provenance. Its serializer emits the
original request deterministically, including every table knot even when a
requested wavelength never uses it. The result `to_dict()` continues to report
resolved indices and summarized provenance rather than original samples.

## CLI contract

```powershell
python -m photon sweep-indexed examples/fixtures/indexed_sweep.json
```

The command loads the input, calls `sweep_indexed_thinfilm`, and emits the
existing `photon.cli_result` envelope with command `sweep-indexed` plus the
existing indexed result `to_dict()` fields. Invalid files or data emit one
`photon.cli_error` object on stderr with exit code 2 and empty stdout. Solver or
table-range failure returns no partial rows. Normal help and argparse behavior
are preserved. The synthetic fixture uses the three example knots, one 100 nm
film, five wavelengths, two angles, and both channels.

## Verification

Focused tests cover semantic load-serialize-reload equality, mixed and duplicate
layers, unused knots, all uncertainty representations, invalid provenance,
conflicting/missing index sources, strict malformed input, file-size limits,
256-layer/4096-row boundaries, and range errors. The CLI acceptance test
reproduces 20 rows matching the Python API, 1.48/1.45 at 500/600 nm marked
interpolated, zero 550 nm table-versus-constant R difference, the 45-degree
anchors, and no stdout table when a final wavelength is out of range.
