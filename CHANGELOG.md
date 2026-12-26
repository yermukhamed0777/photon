# Changelog

All notable changes are recorded here. This project follows a
human-curated changelog rather than a generated commit list.

## [Unreleased] — Phase 1 increment (in progress)

This increment is not a complete Phase 1 roadmap phase.

### Added

- Narrow normal-incidence, lossless coherent thin-film model using the existing
  `(R, T)` tuple API and NumPy characteristic matrices.
- Separate `thinfilm_oblique` model for propagating s/p scalar channels at
  angles from the surface normal, with critical/nonpropagating rejection,
  independent Fresnel-recursion checks, and unchanged normal-incidence API.
- Independent Fresnel-recursion regression checks and a runnable
  anti-reflection demonstration with explicit CSV output.
- A runnable angular reflectance comparison example for a bare interface and a
  fixed quarter-wave coating at 0, 30, 45, Brewster, and 60 degrees.
- A typed bounded `sweep_thinfilm` helper and additive `photon sweep` CLI
  command with ordered inputs, duplicate preservation, explicit limit checks,
  solver case indexing, and JSON result/error envelopes.
- An immutable wavelength-dependent `RefractiveIndexTable` with strict
  validation, existing provenance, optional per-sample absolute uncertainties,
  exact knots, linear interior interpolation, and explicit sample/interpolation
  status.
- A separate `sweep_indexed_thinfilm` helper and synthetic comparison example
  that resolve constant or tabulated film indices per wavelength, preflight
  tables, reuse the propagating s/p solver, and report resolved indices and
  provenance without changing constant-index results.
- A versioned `photon.indexed_sweep` input record, strict bounded loader,
  deterministic serializer preserving original table samples/uncertainties, and
  the additive `photon sweep-indexed` CLI experiment.
- A repository-only independent boundary-condition reference and a deterministic
  480-case thin-film agreement report with separate analytical and
  normal-incidence controls, explicit failures, and a `1e-9` tolerance.
- A typed one-film thickness-sensitivity study over indexed-sweep inputs and the
  additive `photon sensitivity` CLI, with preflight bounds, immutable perturbed
  requests, signed R/T differences, and first-occurrence maximum-case selection.
- A typed ranking helper over the sensitivity rows and the additive
  `photon rank-thickness` CLI for explicitly supplied offsets: equal-weight
  mean/max reflectance scores, separate nominal scores, repeated-offset
  identity, a single global `1e-12` tie comparison with earliest-ordinal
  selection, and exact unrounded JSON scores.
- A typed candidate/deviation scenario ranking helper and additive
  `photon rank-scenarios` CLI that evaluate one flattened mean-r ranking call,
  require an explicit zero deviation, report every scenario mean and realized
  thickness, and separately select nominal and worst-case winners.
- A typed joint two-film grid ranking helper and additive `photon rank-grid`
  CLI that modify both selected layers on the same stack, preserve repeat
  axis ordinals, score every pair against the separately reported nominal,
  and select mean-r/max-r winners with the existing global tie policy.
- A typed reflectance-limit screening helper and additive `photon screen-grid`
  CLI that reuse the joint grid once, report exact limit headroom and failed
  criteria, and select only from qualifying candidates without admitting
  over-limit designs through a tie tolerance.
- A typed two-grid sampling comparison and additive `photon compare-sampling`
  CLI that reuse two standalone screens, preserve candidate ordinals and exact
  limits, report signed mean/peak deltas plus newly qualifying/disqualified
  lists, and preflight nested axes, table domains, pair and combined work bounds.
- An optional `[benchmark]` extra and repository-only `tmm` comparison of a
  fixed lossless real-index matrix: normal incidence, oblique s and p, a
  quarter-wave coating and quarter-wave stack, and the existing 18-row sweep
  case. Reflectance and transmittance are compared independently at `1e-12`
  absolute. Tests skip when the extra is absent. This is a numerical
  cross-check, not experimental validation, and it does not add a CLI command
  or a runtime dependency.
- A separate `thinfilm_absorbing` model for normal-incidence films with
  explicit `n+ik` or `(n, k)`. The function returns `(R, T, A)`, checks
  `R + T + A = 1` at `1e-9`, recovers the lossless solver at `k = 0`, and
  rejects real-index tables rather than upgrading them to absorption. No CLI
  command, ranking command, or published `n/k` dataset is added. This is not
  experimental validation.

### Fixed

- Public documentation now matches the live repository: the GitHub repo is
  public, PyPI has an unrelated `photon` package, this project has no PyPI
  release, GitHub Actions on `main` has passed for Python 3.10–3.14, and
  `sweep-indexed` / `photon.indexed_sweep` exist.
- Reflectance ceilings that cannot be represented as binary64 now raise
  `OpticalValidationError` before any grid solve, including huge positive or
  negative integers, instead of leaking a raw `OverflowError`; production
  eligibility remains an exact `<=` comparison with no added tolerance.
- Thin-film layer containers and pairs are explicitly validated; empty lists and
  empty generators both reduce to the bare interface.
- Unordered `set` and `frozenset` outer layer containers, including empty ones,
  now raise `OpticalValidationError`; ordered containers and duplicate layers
  retain their iteration order.
- Phase, matrix, boundary-field, and amplitude arithmetic now raise
  `OpticalValidationError` instead of leaking raw errors, NaN fractions, or
  warnings for unsupported numerical ranges.
- Reflected and transmitted powers are computed from amplitudes, checked for
  bounds and conservation, and only then clipped for tiny binary64 roundoff.
- The anti-reflection demo no longer executes on import, writes no file by
  default, and refuses to overwrite an existing output path.

## [0.1.0.dev0] — 2026-12-15

Initial Phase 0 development foundation.

### Added

- Immutable `OpticalLayer` with validated scalar transmittance, optional
  reflectance and absorptance, classification, thickness units, spectral data,
  material reference, provenance, and assumptions.
- Ordered `OpticalStack` with add, remove, replace, cumulative transmission,
  total transmission, and configuration comparison.
- Single-pass scalar model with explicit model identifier and assumptions.
- Illustrative LCD reference stack and external-filter comparison.
- Simplified equal-luminance optical drive-power relationship.
- Validated spectral transmittance data, interpolation, explicit out-of-range
  behavior, and spectral multiplication.
- Material property provenance schema and in-memory registry.
- Versioned JSON format, strict parser, file helpers, and CLI with `validate`,
  `simulate`, and `compare`.
- Examples, benchmark script, tests, coverage configuration, Ruff and mypy
  configuration, CI workflow, and Phase 0 documentation.

### Limitations

- Not experimentally validated.
- No coherent thin-film, multiple-reflection, polarization, scattering, or
  photometric model.
- No web interface or visualization.
- The GitHub repository is public. PyPI already has an unrelated `photon`
  package. This project has no PyPI release. Trademark availability has not
  been independently verified.

### Fixed

- Large JSON integers, integer literals beyond Python's configured digit limit,
  and overflow float literals now produce structured serialization errors
  instead of escaping the CLI as tracebacks.
- Spectral transmittance normalizes negative zero so value equality and hashing
  agree.
- The equal-luminance ratio now states its positive-transmittance domain
  explicitly instead of claiming that all zero-transmittance cases are
  physically unattainable at finite power.
