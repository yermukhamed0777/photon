# ADR 0002 — Scalar Transmission Model

- **Status:** Accepted for Phase 0
- **Date:** 2026-12-15

## Context

The first useful Photon result must be simple enough to verify by hand and
explicit enough that users do not mistake it for a complete optical solver.
Real displays involve interference, polarization, scattering, and
wavelength-dependent emitters.

## Alternatives considered

1. Implement a thin-film transfer-matrix solver immediately.
2. Use a single opaque "efficiency" score.
3. Implement the documented single-pass product for passive layers and label
   its assumptions.
4. Integrate spectral data automatically into the scalar result.

## Decision

Implement `T_total = product(T_i)` for Phase 0, returning a typed result with a
model identifier, per-layer cumulative values, and explicit assumptions.
Conservation validation is performed when an optical layer supplies all three
fractions. Missing terms are not inferred and inconsistent complete triples
are rejected, not silently normalized.

Spectral data is a separate validated data type in this phase. It is not
silently averaged into the scalar product.

## Reasoning

- The product is deterministic, interpretable, and sufficient for the initial
  regression benchmark.
- Explicitly naming omitted physics is more valuable than a broad but unlabeled
  approximation.
- Automatic spectral integration would hide choices about the emitter spectrum
  and weighting function.
- Silent normalization would conceal inconsistent data and violate provenance.

## Consequences

- Scalar results for real displays may be significantly wrong when the omitted
  physics matters.
- A future coherent or polarization model needs its own result type or explicit
  model branch and must not silently replace this result's meaning.
- Tests can pin the model, but experimental validation remains separate.
