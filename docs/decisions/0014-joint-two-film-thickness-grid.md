# ADR 0014: Joint two-film thickness grid comparison

## Status

Accepted for PHO-015U/V.

## Context

Changing two films independently and adding their one-film reflectance changes
is not the reflectance of the jointly modified stack. Users need a bounded
comparison over explicitly supplied offsets for two distinct films, using the
existing numerical solver and ranking conventions without claiming a continuous
optimum, manufacturing yield, photometric result, or electrical savings.

## Decision

Add `photon.ranking.rank_thickness_grid(request, *, layer_a, layer_b,
offset_a_nm, offset_b_nm, objective)` and the additive `rank-grid` CLI. Both
selected layers are changed on the same immutable `IndexedSweepInput` before
each `sweep_indexed_thinfilm` solve. All other layers and optical inputs remain
fixed, including constant-index and tabulated third films.

The two ordered offset axes are preflighted with bounded iteration and finite,
non-boolean numeric validation. Empty/unordered inputs, invalid or equal layer
indices, negative/nonfinite realized thicknesses, more than 64 pairs, and
`(pairs + 1) * original_row_count > 4096` are rejected before any solver call.
The original request is never mutated and no partial result is returned.

The Cartesian product is first-axis-major with the second axis varying
fastest. Flat ordinals and original axis ordinals are preserved, including
repeats. Every candidate reports both offsets, both absolute thicknesses,
sample count, `math.fsum` equal-weight mean R, max R, the first worst sample,
and signed mean/max differences from the separately computed original stack.
When both offsets are zero, that nominal result is reused for the candidate;
the nominal is not added as a candidate unless explicitly supplied.

`mean-r` and `max-r` use one global minimum and the existing absolute `1e-12`
tie policy; all tied ordinals are returned and the earliest supplied ordinal is
selected. The study is a comparison over the supplied grid on the sampled
wavelength/angle/channel rows only under the existing lossless, real-index,
propagating-wave assumptions.
