# ADR 0007 — Additive Bounded Thin-Film Sweep Command

- **Status:** Accepted for the Phase 1 CLI increment
- **Date:** 2026-12-15
- **Scope:** an additive library sweep helper and `photon sweep` command over
  the existing propagating s/p model. No new solver, scalar-stack/energy
  integration, JSON schema for stacks, or CLI replacement is introduced.

## Context

The oblique thin-film API is available from Python but has no terminal workflow.
The new command must make a bounded wavelength/angle comparison usable without
changing existing `validate`, `simulate`, or `compare` behavior, their JSON
formats, or their exit codes.

## Library interface

```python
sweep_thinfilm(
    wavelength_nm: Iterable[float],
    angle_deg: Iterable[float],
    layers: Iterable[tuple[float, float]] = (),
    *,
    polarization: str,
    n_incident: float,
    n_substrate: float,
) -> ThinFilmSweepResult
```

The helper is in `photon.optics.sweep` and is separate from the scalar
`OpticalStack` JSON and energy models. It calls `thinfilm_oblique` for every
row, including zero degrees. The result is immutable and exposes:

- `wavelength_nm` and `angle_deg` in input order, including duplicates;
- the ordered `(n, thickness_nm)` layer list, including duplicates;
- polarization (`"s"`, `"p"`, or `"both"`), and the two required boundary
  indices;
- typed rows with `wavelength_nm`, `angle_deg`, `polarization`, `reflectance`,
  and `transmittance`;
- `to_dict()` serialization for the CLI result.

`MAX_LAYERS = 256` and `MAX_ROWS = 4096` are checked before solver calls.
One-shot inputs are materialized once under these limits: axes use bounded
`islice` consumption and layers are bounded before validation. Unordered layer
containers remain rejected. Wavelengths must be finite and positive; angles
must be finite in `[0, 90)`. Axes must be nonempty ordered iterables. The helper
does not infer, sort, average, or drop duplicates.

Rows are ordered wavelength outermost, angle next, then `"s"` and `"p"` when
`both` is requested. A solver error is wrapped with a one-based case index and
the corresponding wavelength, angle, and polarization. The helper returns no
partial result. All values remain finite and obey the existing `1e-9`
bounds/conservation checks.

## CLI contract

```powershell
python -m photon sweep --wavelength-nm 450 550 650 --angle-deg 0 45 60 --polarization both --n-incident 1 --n-substrate 1.5 --layer 1.33 70 --layer 1.80 110
```

The command requires `--wavelength-nm`, `--angle-deg`, `--polarization`,
`--n-incident`, and `--n-substrate`. Each repeated `--layer N D` supplies one
index and thickness in nanometres; no `--layer` means a bare interface. Option
parsing remains argparse-based, so help and missing-argument behavior are
unchanged. Value conversion and domain validation use the existing
`photon.cli_error` envelope on stderr with exit code 2 and empty stdout,
including NaN, infinity, huge tokens, invalid polarization, unsupported angles,
and solver failures. No partial table is emitted.

On success the command reuses the existing envelope and adds only these fields:

```json
{
  "schema_version": "1.0",
  "kind": "photon.cli_result",
  "command": "sweep",
  "model": "photon.optics.thinfilm_oblique",
  "result_basis": "simulation",
  "units": {
    "wavelength_nm": "nm",
    "thickness_nm": "nm",
    "angle_deg": "deg",
    "reflectance": "1",
    "transmittance": "1"
  },
  "assumptions": [
    "Refractive indices and layer thicknesses are constant across the sweep.",
    "Layers are lossless, nonmagnetic, real-index, propagating-wave structures.",
    "Results are simulation outputs only; no photometric, electrical, or experimental claims."
  ],
  "inputs": {
    "wavelength_nm": [450.0, 550.0, 650.0],
    "angle_deg": [0.0, 45.0, 60.0],
    "polarization": "both",
    "n_incident": 1.0,
    "n_substrate": 1.5,
    "layers": [{"n": 1.33, "thickness_nm": 70.0}]
  },
  "row_count": 18,
  "rows": [
    {
      "wavelength_nm": 450.0,
      "angle_deg": 0.0,
      "polarization": "s",
      "reflectance": 0.0,
      "transmittance": 1.0
    }
  ]
}
```

The listed row is illustrative; actual values come from `thinfilm_oblique`.
The command writes no files and performs no scalar-stack, energy, photometric,
or electrical calculations.

## Verification

Focused tests cover the library helper, bounds, ordering, duplicates, one-shot
inputs, solver-failure case indexing, envelope/error behavior, and actual
module CLI subprocesses. The 18-row acceptance command is compared with the
single-call API, with regression anchors at 550 nm and 45 degrees
(`R_s=0.05951378331970633` and `R_p=0.018271250674389658`, absolute tolerance
`1e-12`). Bare 1-to-1.5 zero-degree checks and all existing Brewster, layer
ordering, explicit-angle, example, and CSV checks remain in place.
