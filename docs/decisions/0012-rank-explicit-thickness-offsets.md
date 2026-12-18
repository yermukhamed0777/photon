# ADR 0012: Score and rank explicitly supplied thickness offsets

## Status

Accepted for PHO-015Q/R.

## Context

Users who already have a one-film sensitivity study want to compare a finite
list of thickness offsets they specify without editing the indexed-sweep
request, hand-computing means, or re-running the solver. The comparison must
reuse the existing sensitivity bounds, preflight, immutable input, and computed
rows, and must not present a sampled candidate list as a continuous optimum,
manufacturing yield, measured benefit, or electrical savings.

## Decision

Add `photon.ranking.rank_thickness_candidates(request, *, layer_index,
offset_nm, objective)`. It validates the objective (`mean-r` or `max-r`) before
any solve, then calls `photon.sensitivity.thickness_sensitivity` exactly once to
obtain the nominal and perturbed rows. Candidates are grouped by
`offset_index`, so repeated offsets keep their own input ordinal and identity.
No additional solver call is made to rank candidates.

Every requested wavelength/angle/channel row has equal weight, including
repeated samples. This is a sampled grid: there is no spectral weighting and no
assumed illumination distribution. Each candidate reports its input ordinal,
offset, absolute thickness, sample count, arithmetic mean reflectance using
`math.fsum`, maximum reflectance, the first sample attaining that maximum
(wavelength, angle, polarization, local sample index), and changes in both
scores relative to the nominal scores. Nominal mean/max scores are reported
separately.

For the selected objective, the global minimum is computed once. All candidates
whose score is within `1e-12` absolute of that single global minimum are
returned as tied in input order, and the earliest tied ordinal is selected. This
avoids order-dependent chains of pairwise comparisons. Exact unrounded binary64
scores are serialized in JSON; no rounding is applied.

The additive CLI command is:

```powershell
python -m photon rank-thickness examples/fixtures/indexed_sweep.json --layer-index 0 --offset-nm -10 -5 0 5 10 --objective mean-r
```

On the synthetic fixture, the five 20-sample candidates have means (input order)
`0.0372748506989135`, `0.0370268941782299`, `0.0368619408795022`,
`0.0367826163918785`, `0.0367895423632782`, so `mean-r` uniquely selects
ordinal 3 (105 nm). With `max-r`, all five candidates share the maximum
reflectance within `1e-12` of `0.0920133630455244` and are reported as tied,
selecting ordinal 0 (90 nm). In this synthetic fixture the 450 nm film index
equals the substrate index (1.5), so that wavelength's worst-case reflection is
independent of film thickness; 90 nm is therefore not uniquely superior.

The CLI uses the existing success/error envelopes and exit codes (0 on success,
2 with empty stdout on invalid data). The study retains the existing lossless,
real-index, propagating-wave assumptions and makes no continuous-optimum,
yield, device-power, or experimental claim.
