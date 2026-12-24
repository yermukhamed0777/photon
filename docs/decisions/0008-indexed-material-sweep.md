# ADR 0008 — Wavelength-Dependent Index Tables and Indexed Sweep

- **Status:** Accepted for the Phase 1 data increment
- **Date:** 2026-12-15
- **Scope:** an immutable refractive-index table and a separate typed sweep
  helper. Existing constant-index sweeps, stack/energy models, JSON formats, and
  CLI commands are unchanged.

## Refractive-index table

`photon.materials.refractive_index.RefractiveIndexTable` stores ordered
`wavelengths_nm` and dimensionless real `indices`, plus an existing
`Provenance` and optional per-sample absolute `uncertainties`. Inputs are copied
to tuples. The table requires at least two paired samples, finite positive
strictly increasing wavelengths, finite positive indices, and a non-unknown
basis with at least one source ID. Values above one are valid; booleans,
complex values, unordered containers, duplicate wavelengths, length mismatches,
and invalid uncertainties are rejected. `uncertainties=None` means no
uncertainties were supplied and remains distinct from zero. When supplied, each
entry is `None` or a finite non-negative uncertainty.

`range_nm` returns the inclusive knot range. `value_at(wavelength_nm)` validates
the query, returns an exact knot or piecewise-linear interpolation strictly
inside the range, and raises `SpectralRangeError` outside it. The returned
`RefractiveIndexValue` is a read-only float-compatible value exposing `value`,
`wavelength_nm`, and `is_interpolated`/`is_sample`. There is no endpoint
clipping, fitting, extrapolation, or uncertainty propagation.

The table lineage is synthetic in examples and tests, identified through
`Provenance(source_ids=...)`; no measured values, standards, or publications are
invented. The table is separate from `SpectralTransmission`, whose transmittance
range is [0, 1].

## Indexed sweep

`photon.optics.indexed_sweep.sweep_indexed_thinfilm` accepts an ordered iterable
of `(float | RefractiveIndexTable, thickness_nm)` layers, plus ordered
wavelengths and angles, polarization, and explicit positive incident/substrate
indices. Thickness remains fixed in nm. Indices are resolved for every requested
wavelength before any solver call; a table miss is reported with the failing
layer and wavelength and no partial result. Resolution is shared across all
angle rows.

The helper reuses `MAX_LAYERS = 256`, `MAX_ROWS = 4096`, ordered duplicate
handling, one-shot input handling, and the existing `thinfilm_oblique` solver.
Rows remain wavelength-outer, angle-next, then s/p. Solver failures carry a
one-based case index. The separate `IndexedThinFilmSweepResult` reports resolved
film indices, sample/interpolation indicators, table provenance, units, and
assumptions; it never describes variable-index inputs as a constant-index
result. It remains a lossless, nonmagnetic, real-index, propagating-wave
simulation. Supplying real `n` alone does not model absorption; extinction would
require a separate complex-index model. This increment added no CLI or JSON
schema. [ADR 0009](0009-indexed-sweep-input-and-cli.md) later added the
versioned `photon.indexed_sweep` input and the `photon sweep-indexed` command.

## Verification

Tests cover table validation, endpoint/interior/out-of-range behavior, caller
mutation, provenance, unknowns, interpolation flags, flat-table equivalence,
mixed stacks against explicit `thinfilm_oblique` calls at knots and midpoints,
both channels, reversed order, conservation, limits, one-shot inputs, and
preflight failure without solver calls. `examples/index_table_sweep.py`
compares the synthetic table with constant `n=1.46` for a 100 nm film between
`n=1.0` and `n=1.5` at 450, 500, 550, 600, and 650 nm, 0 and 45 degrees, both
channels, printing 20 paired R/delta-R rows and checking the 550 nm agreement
and off-center sensitivity.
