# ADR 0011: One-film thickness sensitivity study

## Status

Accepted for PHO-015O/P.

## Context

Users with a versioned indexed-sweep request need a deterministic way to compare
one film's thickness against its nominal value without editing the original
request or changing any other input. This is a bounded study of the existing
model, not manufacturing yield, statistical tolerance, or experimental
validation.

## Decision

Add `photon.sensitivity.thickness_sensitivity(request, *, layer_index,
offset_nm)`. It accepts an existing `IndexedSweepInput`, a zero-based integer
layer index, and an ordered collection of finite thickness offsets in nm.
Booleans, unordered containers, mappings/strings, empty offsets, invalid layer
indices, nonfinite arithmetic, and negative resulting thickness are rejected.
The caller's record is never modified; each perturbed request is a new record
with only the selected layer thickness changed. All wavelength-dependent index
tables and every other axis remain unchanged.

At most 64 offsets are consumed plus one lookahead. The total evaluated row
count, including one nominal sweep and all requested perturbed sweeps, must be
at most 4096. Offsets are fully validated and the nominal/perturbed rows are
preflighted before any solver call. Sweeps reuse `sweep_indexed_thinfilm`.

Results are ordered by first requested offset and then by the existing nominal
row order. Every row reports the offset index and value, nominal and perturbed
thickness, wavelength, angle, polarization, nominal/perturbed R and T, and
signed differences (perturbed minus nominal). The maximum absolute reflectance
change identifies its full case; ties are resolved by the first requested
occurrence.

The additive CLI command is:

```powershell
python -m photon sensitivity examples/fixtures/indexed_sweep.json --layer-index 0 --offset-nm -5 0 5
```

It uses the existing CLI success/error envelopes and exit codes (0 success, 2
invalid input with empty stdout). The study retains the existing lossless,
real-index, propagating-wave assumptions and makes no manufacturing, device-power,
or experimental claim.
