# ADR 0020 — Deterministic one-at-a-time index-uncertainty propagation

**Status:** accepted for PHO-020
**Date:** 2026-12-22

## Context

PHO-015H and PHO-023 introduced immutable wavelength-dependent refractive-index
tables and `OpticalMaterial` records carrying optional per-sample absolute index
uncertainties. Until now those uncertainties were inert metadata:
`RefractiveIndexValue` exposed no uncertainty, `index_at` discarded it, and the
ranking/screening pipeline selected designs on point estimates of reflectance
only. A design that passes a user-defined reflectance ceiling on nominal `n(λ)`
may fail that ceiling once real material-index variability is considered. The
gap is recorded as PHO-020 in `dev/TASKS.md` and in the Phase 1 handoff.

## Decision

1. **Per-index uncertainty (`RefractiveIndexValue.uncertainty`).** At a sample
   knot, the returned `RefractiveIndexValue` carries that knot's absolute
   uncertainty. For a linear interpolation between two knots with uncertainties
   `u_left` and `u_right`, the returned uncertainty is the deterministic linear
   bracket combination `u_left + (u_right - u_left) * fraction`. If either
   bracket uncertainty is `None` (or `uncertainties` is `None`), the returned
   uncertainty is `None`. Missing uncertainty is never fabricated or inferred,
   and the float value, immutability, and equality/hash semantics of
   `RefractiveIndexValue` are unchanged.

2. **Bounded one-at-a-time (OAT) propagation
   (`sweep_indexed_thinfilm_uncertainty`).** A new, opt-in function returns
   nominal `(R, T)` plus `reflectance_delta` and `transmittance_delta`. For each
   layer `j` and wavelength where a resolved positive absolute uncertainty `u_j`
   exists, the solver is evaluated again at `n_j + u_j` and `n_j - u_j` with all
   other layers held at nominal. `ΔR` (respectively `ΔT`) is the maximum
   absolute deviation from the nominal power over all such perturbations and
   over all requested angles and polarizations. Intervals are reported as
   `[max(0, R - ΔR), min(1, R + ΔR)]` and `[max(0, T - ΔT), min(1, T + ΔT)]`.
   Preflight rejects any `n_j - u_j <= 0`, non-finite perturbed index, table
   domain failure, or perturbation work above `MAX_UNCERTAINTY_CASES = 4096`
   before any solve, returning no partial result. The result is explicitly
   labeled with `propagation_method = "bounded-one-at-a-time-index-perturbation"`
   and `assumptions`.

3. **Robust screening (`robust_screen_thickness_grid` and
   `robust-screen-grid` CLI).** Uses the same OAT propagation. For every
   candidate, `mean_upper_reflectance` is the equal-weight mean of
   `min(1, R + ΔR)` over the sampled grid and `peak_upper_reflectance` is its
   maximum. User-defined mean and peak ceilings are enforced with exact `<=`
   eligibility on these upper bounds, reporting nominal scores, upper-bound
   scores, signed headroom (margin to spec), `failed_criteria`, `qualifies`,
   and the first worst-upper-case sample. Qualifying-only selection uses the
   existing `1e-12` global tie tolerance. Total perturbation work is preflighted
   against `MAX_ROBUST_UNCERTAINTY_CASES = 16384`.

## Boundaries

- This is a **deterministic sensitivity bound**, not a statistical confidence
  interval, probability of failure, manufacturing yield, or experimental
  validation. Layer perturbations are evaluated one at a time, not jointly, and
  index uncertainty is not treated as a probability distribution.
- The existing `sweep_indexed_thinfilm`, `screen_thickness_grid`, ranking
  functions, and their JSON outputs are unchanged; when no uncertainty is
  supplied, robust results equal nominal results exactly.
- Sampling remains equal-weight over user-supplied wavelength/angle/channel
  grids with no spectral weighting or illumination distribution.
- Uncertainty sources must be supplied by the caller with explicit provenance;
  no uncertainty is invented, and measured constants are not added.
- No runtime dependency beyond NumPy; no hosted service or provider key.

## Consequences

- Existing fixtures and the 480-case numerical benchmark remain valid without
  modification (480/480, max R/T differences `1.166e-15` / `2.109e-15`).
- Designers can now see whether a candidate's margin to a reflectance ceiling
  survives the supplied material-index uncertainty and can compare candidates
  on robust margin rather than nominal point estimates.
- A future statistical or joint worst-case propagation would require a separate
  ADR and explicitly labeled result variant; it must not silently alter this
  deterministic bound.
