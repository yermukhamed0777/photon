# ADR 0017: External thin-film comparison against `tmm`

## Status

Accepted for the Phase 1 increment.

## Context

Photon’s lossless real-index thin-film solvers were previously checked with
independent Fresnel recursion, analytical limits, and a repository-only
boundary-condition reference. Those checks remain in place. An established
external library comparison was still missing: earlier increments recorded
that `tmm` was not installed and that no `tmm` comparison was claimed.

This decision adds that comparison as an optional test/benchmark extra. It
does not add ranking, screening, CLI commands, absorbing films, or published
`n/k` data. Runtime dependency remains NumPy only.

## Decision

Install Steven Byrnes’ `tmm` package (`tmm>=0.2.0`, MIT) only through the
optional extra `photon[benchmark]`. Do not add `tmm` to the runtime
dependency set or to the default `dev` extra.

`benchmarks/tmm_comparison.py` is a repository-only harness. Production values
come from `thinfilm_interference`, `thinfilm_oblique`, and `sweep_thinfilm`.
Reference values come from `tmm.coh_tmm`. The harness does not import
production internals beyond the public solver APIs, and it is not part of the
installed wheel.

`tmm` angles are radians; Photon angles are degrees from the surface normal.
Wavelength and thickness are both in nanometres. Semi-infinite bounding media
are passed to `tmm` with infinite thickness. At normal incidence, Photon uses
the unpolarized normal-incidence API; `tmm` is evaluated with polarization
`'s'`, which is equivalent for this lossless real-index domain.

`R` and `T` are compared independently with an absolute tolerance of `1e-12`.
`T` is never reconstructed as `1 - R`. A disagreement above that tolerance is
a failed case. Production solver equations and conservation tolerances are
unchanged.

### Fixed case matrix

All cases use synthetic real indices. Incident index `1.0`, substrate index
`1.5`. No published optical-constant table is used.

Normal incidence (`thinfilm_interference`), 9 cases:

- bare interface at 550 nm
- zero-thickness film `(1.46, 0 nm)` at 550 nm
- quarter-wave coating `n = sqrt(1.5)`, `d = 550 / (4 n)` nm at 450, 500,
  550, 600, and 650 nm
- two-layer stack `(1.33, 70 nm)` then `(1.80, 110 nm)` at 550 nm
- quarter-wave stack at 550 nm: two periods of
  `(1.80, 550/(4*1.80) nm)` then `(1.33, 550/(4*1.33) nm)`

Oblique s and p (`thinfilm_oblique`), 33 cases:

- the bare interface, quarter-wave coating, two-layer stack, and
  quarter-wave stack at 550 nm, angles `0, 30, 45, 60` degrees, both `s`
  and `p`
- bare-interface p polarization at the air/glass Brewster angle
  `atan(1.5)` degrees

Sweep (`sweep_thinfilm`), 18 rows already covered by the existing solver
tests:

- wavelengths `450, 550, 650` nm
- angles `0, 45, 60` degrees
- polarization `both`
- layers `(1.33, 70 nm)` then `(1.80, 110 nm)`

The matrix contains 60 power comparisons.

### Observed agreement

On CPython 3.12.3 with NumPy 2.5.5 and `tmm` 0.2.0, all 60 cases agreed
within `1e-12`. The largest absolute differences were:

- reflectance: `3.3306690738754696e-16` on
  `oblique:thinfilm_oblique:quarter-wave-stack:550:60:s`
- transmittance: `1.1102230246251565e-15` on
  `sweep:sweep_thinfilm:ab-two-layer:450:0:p`

No case disagreed above the recorded tolerance. These figures are binary64
cross-check residuals, not measurement uncertainties.

## Consequences

The comparison is a numerical cross-check against an established transfer-
matrix implementation. It is not experimental validation, not a materials
measurement, and not a reason to treat Photon as a production coating
design tool.

Default installation and default CI omit `tmm`. Comparison tests skip
cleanly when the extra is absent. Installing `photon[benchmark]` enables
the harness and the comparison tests. The independent repository-only
boundary-condition reference from ADR 0010 remains a separate numerical
check.

This decision does not cover absorption, complex indices, evanescent waves,
total internal reflection, published `n/k` tables, or Jones/Mueller
algebra. A later increment may add those models; they would need their own
domain, conservation rules, and comparison.
