# ADR 0004 — Spectral Data and Out-of-Range Policy

- **Status:** Accepted for Phase 0
- **Date:** 2026-12-15

## Context

Wavelength-dependent transmittance is central to display and filter work.
Allowing a library to extrapolate outside measured data can produce plausible
but unsupported numbers. Duplicate or non-monotone grids make interpolation
ambiguous.

## Alternatives considered

1. Store spectra as a plain dictionary keyed by wavelength.
2. Allow any grid and let NumPy interpolate or clip silently.
3. Store validated immutable arrays with explicit out-of-range behavior.
4. Extrapolate linearly by default.

## Decision

Store one-dimensional immutable NumPy arrays for wavelengths in nanometres and
transmittance in `[0, 1]`. Require finite, positive, strictly increasing
wavelengths, matching lengths, and at least two samples.

`interpolate` raises `SpectralRangeError` by default for out-of-range queries.
The caller may explicitly request `out_of_range="nan"` to receive NaN outside
the dataset; no extrapolation occurs. Spectral multiplication uses the
overlap and the union of in-overlap breakpoints, with linear interpolation of
the product between points documented as a discretization.

## Reasoning

- Fail-closed behavior is appropriate for scientific data where no source
  values exist outside the measured range.
- NaN is a clear missing-value signal for callers that need to mask outside
  wavelengths.
- Strict grid validation prevents ambiguous duplicate samples and negative or
  non-physical wavelengths.
- NumPy is already a dependency and provides immutable array operations without
  the weight of a larger framework.

## Consequences

- Querying outside a measured range will raise until the caller explicitly
  chooses a missing-value policy or extends the data.
- Multiplying spectra with only a single-point overlap is rejected because a
  valid spectrum needs at least two samples.
- Spectral arrays are read-only; callers must construct a new spectrum to
  change data.
- Automatic biological weighting, photometric integrals, and uncertainty
  propagation are future work and would need separate documented standards.
