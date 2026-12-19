# ADR 0015: Screen joint film designs against reflectance ceilings

## Status

Accepted for PHO-015W/X.

## Context

Users need to screen the existing joint two-film thickness grid against two
explicit user ceilings: mean reflectance and peak reflectance. The ceilings are
unitless fractions in `[0, 1]`; they apply only to the sampled optical grid and
are not a physical certification, continuous-band guarantee, or power claim.

## Decision

Add `photon.ranking.screen_thickness_grid(request, *, layer_a, layer_b,
offset_a_nm, offset_b_nm, objective, mean_r_limit, peak_r_limit)` over
`rank_thickness_grid`, and the additive `screen-grid` CLI. Both limits are
required keyword-only inputs and are validated before any solver call:
booleans, non-finite numbers, missing values, and values outside `[0, 1]` are
rejected. The grid helper is called exactly once; screening does not solve
again or add independent one-film deltas.

All candidate ordinals, duplicate offsets, ordering, preflight bounds, scores,
and worst-sample information are retained. Each candidate reports mean R, max
R, mean headroom (`mean_r_limit - mean`), peak headroom (`peak_r_limit - max`),
the failed criteria (`mean-r` and/or `peak-r`), and its qualification flag.
A candidate qualifies only when both unrounded scores are less than or equal
to their limits; no ranking tolerance is applied to limit boundaries.

The objective score (`mean-r` or `max-r`) selects among qualifying candidates
only. One global minimum among qualifying scores is used, all qualifying
candidates within absolute `1e-12` of it are reported as tied, and the earliest
qualifying ordinal is selected. With no qualifying candidate, the qualifying
list is empty, there are no ties, and selection/minimum score are null; a
failing design is never substituted.

## Consequences

The result is a deterministic comparison over the supplied grid and sampled
wavelength/angle/channel rows under the existing lossless, real-index,
propagating-wave assumptions. It does not establish measured performance,
manufacturing yield, continuous optimum, certification, or electrical savings.
