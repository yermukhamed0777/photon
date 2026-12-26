# Roadmap

Version 0.1.0.dev0 completes Phase 0, the architectural foundation. The phases
below are planned boundaries, not commitments that all items will be built.

## Phase 0 — Foundation (complete for `0.1.0.dev0`)

- Passive layer and stack data models.
- Single-pass scalar transmission, cumulative stages, and comparison.
- Illustrative LCD and external-filter benchmarks.
- Simplified equal-luminance drive-power relationship.
- Spectral data validation, interpolation, and products.
- Material-property provenance schema and in-memory registry.
- Versioned JSON, CLI, examples, tests, and documentation.

## Phase 1 — Established thin-film and polarization optics

**Current increment (in progress, not a complete phase):** narrow
normal-incidence and propagating scalar s/p thin-film models with explicit
numerical guards, independent Fresnel checks, and a synthetic angular
comparison example, a bounded terminal sweep, immutable wavelength-dependent
real-index tables, an indexed material sweep, a versioned JSON-driven
indexed-sweep CLI experiment, and a separate normal-incidence absorbing
model that requires explicit `n+ik` or `(n, k)`. Real-index tables are not
upgraded into absorption. The full scope below remains open.

- An optional `[benchmark]` extra now records a lossless real-index numerical
  cross-check against `tmm` (ADR 0017). That comparison is not experimental
  validation and does not add `tmm` as a runtime dependency. Broader solver
  extensions still need their own domain and comparison decisions.
- A separate absorbing-film model now accepts explicit complex indices at
  normal incidence (ADR 0018). It is not experimental validation, not a
  published `n/k` dataset, and not an extension of the lossless solvers.
- Extend angle/polarization coverage beyond the current propagating real-index
  scalar s/p solver, with explicit wavelength, angle, and polarization inputs.
- Introduce Jones/Mueller matrix models where physically appropriate.
- Design optical-constant data records with wavelength ranges, conditions,
  sources, and uncertainty.
- Keep new models identifiable in result objects and document their assumptions.

## Phase 2 — Display and photometric infrastructure

- More display architecture presets with sourced or synthetic provenance.
- Spectral photometry with documented weighting functions and standards.
- Luminance, ambient-light contrast, and color models.
- Spectral exposure metrics only with accepted weighting functions and careful
  claims; no medical diagnosis.
- Research notebooks and comparison against experimental data.
- Uncertainty propagation.

## Phase 3 — Interactive visualization

- TypeScript/JavaScript visualization of versioned optical stacks.
- Browser-based experiments that consume exported JSON.
- No mandatory server or authentication layer in the Python package.
- Clear indication of model assumptions and data provenance in the interface.

## Phase 4 — Calibration and independent validation

- Experiment protocols for optical coefficient measurement.
- Calibration and uncertainty analysis.
- Independent benchmarks with documented instruments and conditions.
- Reproducibility packages for published comparisons.

## Phase 5 — Adaptive-filter research

- Generic optimization methods for filter design.
- Approved external research integrations.
- Hardware experiments only where ownership, safety, and confidentiality are
  explicitly handled.
- Patentable or confidential hardware designs remain outside the open-source
  repository.

## Cross-cutting requirements

- No fabricated citations or measured values.
- No claim that a mathematical regression test is experimental validation.
- Maintain backward compatibility or version the schema when it changes.
- Keep the scientific core usable without a hosted service or AI provider key.
- Record significant dependency and API decisions as ADRs.
