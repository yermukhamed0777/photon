# ADR 0016: Compare screening on two explicit sampling grids

## Status

Accepted for PHO-015Y/Z.

## Context

A screened design can look different under a denser wavelength/angle grid.
Users need an explicit comparison without changing layers, offsets, indices,
objective, polarization, sample weights, or reflectance limits. Denser
equal-weight sampling can change the mean by adding points to the contributing
set. A nested refined grid's sampled maximum cannot decrease beyond numerical
roundoff; this comparison still cannot prove convergence, continuous-band
performance, or certification.

## Decision

Add `photon.ranking.compare_grid_sampling(request, *, ...)` and the additive
`compare-sampling` CLI. The function takes the existing `screen-grid` arguments
plus explicitly supplied refined wavelength and angle axes. The refined
request is derived by replacing only those axes on the original
`IndexedSweepInput`; all other inputs stay fixed. `screen_thickness_grid` is
called exactly once for each grid.

Both original and refined axes must be finite, strictly increasing, and
duplicate-free for this comparison. Every original point and both endpoints
must remain in the refined axis, and at least one new sample must be added
across the two axes. Singleton axes may remain unchanged. Existing ranking and
screening APIs keep their prior permissive axis behavior.

Refined axes are consumed under bounded iteration before materialization.
The existing 64 candidate-pair limit applies. Combined work is limited to
`(pairs + 1) * (original rows per design + refined rows per design) <= 4096`,
counting channels. Both index-table domains and all grid arguments are
preflighted before either screen call. Invalid input/domain/work raises with
no partial output.

Results include both grids' sample counts, qualifying/tied ordinals, winners,
and per-candidate mean/peak reflectance, signed refined-minus-original
differences, and failed criteria. Newly qualifying and newly disqualified
ordinals are separate lists. Null winners remain null. Ceiling eligibility
remains exact `<=`; the absolute `1e-12` tie rule is only for ranking
qualifying candidates.
