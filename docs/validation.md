# Validation Guide

## 1. What is tested

The test suite is organized into three levels:

- **Unit tests** check validation, layer/stack behavior, scalar arithmetic,
  spectral grids and interpolation, the energy relationship, the narrow
  coherent thin-film models including oblique s/p propagation and the
  separate absorbing complex-index model, material provenance, and JSON
  parsing.
- **Integration tests** run the CLI, the JSON file boundary, and the
  anti-reflection and angular-reflectance demos end to end, including the
  bounded `sweep` command through actual module subprocesses.
- **Regression tests** pin the illustrative LCD totals, external-filter
  comparison, equal-luminance ratio, and example-file consistency.

The validation report with executed commands and results is
[`../dev/VALIDATION_REPORT.md`](../dev/VALIDATION_REPORT.md).

## 2. Required invariants

The suite covers:

- perfect transmission and zero transmission;
- an empty stack as the identity;
- single- and multiple-layer products;
- cumulative products at each stage;
- invalid optical coefficients and wrong input types;
- conservation violations and the absence of silent normalization;
- missing reflectance/absorptance remaining unknown;
- duplicate layer identifiers, replacing layers, and preserving order;
- the LCD benchmark and external-filter values;
- equal-luminance power ratios and zero-transmittance rejection;
- spectral grid validation, interpolation, no default extrapolation, and
  overlapping products;
- JSON round trips, unknown fields, invalid schema versions, invalid units,
  duplicate JSON keys, and non-finite JSON numbers;
- material value-basis consistency and unknown properties;
- CLI commands, JSON output, and invalid-input exit codes;
- thin-film empty and zero-thickness limits, bare-interface Fresnel values,
  quarter-wave design, half-wave behavior, off-design recursion comparison,
  incident-to-substrate layer ordering, duplicate-layer preservation, unordered
  set/frozenset rejection, malformed inputs, one-shot generators, and
  warnings-as-errors overflow cases;
- oblique s/p zero-degree equivalence, Brewster suppression, single-interface
  Fresnel comparison, independent two-layer and duplicate-layer recursion,
  critical/near-critical and buried-film rejection, invalid angles and
  polarization, and overflow with warnings as errors;
- absorbing-model `k = 0` recovery of the lossless normal-incidence powers,
  documented absorbing-interface and absorbing-slab references, independent
  complex Fresnel recursion, `R + T + A = 1`, rejection of invalid `n`, `k`,
  thickness, and wavelength, rejection of real `(n, d)` pairs and real-index
  tables, and unchanged lossless rejection of complex indices;
- anti-reflection demo import without side effects, demo execution in an empty
  scratch directory, explicit CSV output verified against the API, and
  refusal to overwrite an existing output path;
- angular demo import without side effects, no default file output, and table
  agreement with `thinfilm_oblique` at the required angles;
- sweep ordering, duplicates, one-shot inputs, limits, solver case indexing,
  invalid numeric tokens, structured CLI errors, last-row failure without a
  partial table, and agreement with `thinfilm_oblique` for every row;
- refractive-index table provenance, basis/source requirements, uncertainties,
  copied mutable inputs, ordered/finite/positive samples, exact knots, linear
  interpolation, outside-range rejection, and sample/interpolation status;
- indexed sweep flat-table equivalence, mixed-stack agreement with explicit
  `thinfilm_oblique` calls at knots and midpoints, both channels, reversed layer
  order, conservation, table preflight failure, bounds, one-shot inputs, and
  distinct result metadata;
- versioned indexed-sweep round trips preserving full tables and uncertainties,
  strict malformed-input/file-limit rejection, layer/row bounds, range failure,
  and the 20-row `sweep-indexed` CLI acceptance with no partial output;
- indexed-loader `max_bytes` override validation (including no I/O for invalid
  values and bounded reads for large valid overrides), multibyte byte-limit
  boundaries, and surrogate/UTF-8 provenance rejection and round trips;
- an independent repository-only complex boundary-condition reference and a
  fixed 480-case s/p comparison, analytical controls, zero-degree
  normal-incidence controls, conservation residual diagnostics, and an
  intentional wrong-T runner failure;
- an optional external `tmm` numerical cross-check of a fixed lossless
  real-index matrix covering normal incidence, oblique s and p, a
  quarter-wave coating and quarter-wave stack, and the existing 18-row
  sweep case, with independent R and T comparisons at `1e-12` absolute and
  a clean skip when the `[benchmark]` extra is not installed;
- one-film thickness-sensitivity preflight/no-solve tests, 64-offset and
  4096-row limits, repeated-offset/tie behavior, two-layer isolation, directly
  compared selected 550 nm cases, and the additive `sensitivity` CLI example.
- explicit-offset ranking: the five fixture candidates with 20 samples each and
  reference means within `1e-12`, the mean selects ordinal 3 (105 nm), all five
  `max-r` candidates tie within `1e-12` of `0.0920133630455244` and select
  ordinal 0, separate nominal scores, unique max winner where mean differs,
  repeated offsets, reordered ties, no zero offset, a single-global-comparison
  near-tie chain, one-shot generator inputs, invalid objective/final offset
  rejected before any solve, reused 64-offset/4096-row limits, no extra solver
  call, and the additive `rank-thickness` CLI success and failure paths.
- sampled candidate/deviation scenarios against direct nested-loop meanings,
  candidate-major flattened ranking order with one ranking call, explicit-zero
  deviation, signed/repeated scenario order, second-layer isolation, nominal
  and worst-case global tie chains, exact/excessive pair and row limits,
  invalid-final-scenario preflight with zero ranking calls, and the additive
  `rank-scenarios` CLI success/failure paths.
- joint two-film grid anchors and full-grid direct-call agreement, representative
  boundary-system reference samples, zero-only second-axis agreement with
  `rank-thickness`, swapped-axis pairs, a fixed third tabulated film, repeats,
  generators, ties, nominal reuse, invalid-final and other preflight paths with
  zero solver calls, exact/excessive pair and row limits, and the additive
  `rank-grid` CLI success/failure paths.
- reflectance-limit screening reference cases for both objectives, exact
  `math.nextafter` boundaries, signed headroom and failed criteria, retained
  candidate/worst-sample data, a controlled over-limit winner excluded from
  qualifying ties, one ranking call, zero-solve invalid limits, and the
  additive `screen-grid` CLI success/no-qualifying/invalid paths.
- two-grid screening comparison against two standalone screens for both
  objectives, original 12/refined 72 rows, original/refined qualifying and tie
  sets, newly qualifying/disqualified ordinals, signed per-ordinal deltas,
  null winners, repeated offsets, controlled changed winners, nested-axis/
  table-domain/work preflight with zero screen calls, bounded refined
  iterables, and the additive `compare-sampling` CLI paths.
- randomized scalar invariants using a fixed seed.

## 3. Regression values and precision

The LCD decimal references are rounded for exposition. The implementation
returns binary64 products such as `0.07149143786400002`. Tests compare using a
documented absolute tolerance and also check the formatted decimal. Do not
replace meaningful tolerances with tests that only assert rounded strings.

The thin-film R/T checks compare against separate normal-incidence and oblique
test-only Fresnel recursions, not only against `R + T = 1`. The lossless
conservation tolerance is `1e-9` absolute; substantial deviations raise rather
than being clipped. The absorbing model checks `R + T + A = 1` at `1e-9`
absolute and compares documented analytical references at `1e-12`.

The independent recursion, analytical limits, and the 480-case
boundary-condition reference remain numerical checks. An optional `tmm`
comparison is recorded in
[ADR 0017](decisions/0017-external-tmm-comparison.md). It is a numerical
cross-check of the lossless real-index solvers, not experimental validation.
Default test runs skip that comparison when `tmm` is not installed.

## 4. Coverage

Coverage is measured by `pytest-cov`. The configured threshold is 85% for the
package. Coverage measures execution of branches in this implementation, not
the validity of the physics. A high percentage must not be presented as
scientific validation.

## 5. Clean-environment verification

For a release-style check:

1. Build an sdist and wheel with `python -m build`.
2. Create a fresh virtual environment outside the repository.
3. Install the built wheel and its runtime dependencies.
4. Run an import check and CLI command from a directory outside the source
   tree.
5. Optionally install the development extra separately and run the test suite.

The local validation record records what was executed on that machine. GitHub
Actions on `main` has run and passed for Python 3.10–3.14:
https://github.com/yermukhamed0777/photon/actions/runs/50453107758.

## 6. Physical validation status

**Outstanding.** No measured optical stacks, instrument data, or experimental
uncertainty analysis are included. No claim of experimental validity is made.
