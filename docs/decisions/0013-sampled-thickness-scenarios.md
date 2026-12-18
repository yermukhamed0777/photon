# ADR 0013: Rank candidates across explicit sampled thickness deviations

## Status

Accepted for PHO-015S/T.

## Context

Users need to compare nominal film candidates across a specified set of
thickness deviations without extra optical solves or confusion between a
single-wavelength maximum and a scenario mean. Only the supplied candidates,
deviations, and sampled optical grid are covered; no error distribution,
manufacturing yield, continuous optimum, measured performance, or electrical
savings is inferred.

## Decision

Add `photon.ranking.rank_scenario_candidates(request, *, layer_index,
candidate_nm, deviation_nm)` over `rank_thickness_candidates`. Candidate
offsets are relative to the input film thickness; deviations are relative to
each candidate; the realized thickness is `input + (candidate + deviation)`.
All other layers and optical inputs remain fixed.

Both inputs are ordered, bounded, finite, non-boolean values; empty or unordered
inputs are rejected. An explicit zero deviation is required. The candidate x
deviation product is limited to 64 pairs, counting duplicates, and total
evaluated rows including the baseline are limited to 4096. The Cartesian size
and every realized thickness are preflighted before materialization/solving;
negative or nonfinite realized thickness is rejected with no partial result.

The scenarios are flattened in candidate-major, then deviation input order and
passed to one `rank_thickness_candidates(..., objective="mean-r")` call. No
extra optical solve is added. Each candidate is scored by the largest of its
scenario means, never by the largest individual optical sample. Each scenario
reports its candidate/deviation ordinals, values, realized thickness, sample
count, and equal-weight mean. Each candidate reports its zero-deviation score
(the first zero-deviation occurrence when repeated), worst scenario mean, and
the first deviation attaining that worst mean.

The nominal winner is selected from zero-deviation scores and the worst-case
winner from candidate worst-scenario means. Each selection computes one global
minimum, returns all candidates within `1e-12` absolute as tied, and selects the
earliest supplied ordinal. Exact unrounded scores are serialized.

The additive CLI is:

```powershell
python -m photon rank-scenarios examples/fixtures/indexed_sweep.json --layer-index 0 --candidate-nm 0 5 10 --deviation-nm 0 5 10
```

For the fixture, the three candidate worst-case means are approximately
`0.0368619408795022`, `0.0368813469095581`, and `0.037054727505380455`.
Nominal selection is ordinal 1 at 105 nm; worst-case selection is ordinal 0 at
100 nm. The study retains the existing lossless, real-index, propagating-wave
assumptions and makes no yield, distribution, continuous-optimum, measured, or
electrical-savings claim.
