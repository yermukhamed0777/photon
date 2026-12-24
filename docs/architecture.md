# Photon Architecture

**Status:** Phase 0 foundation plus in-progress Phase 1 thin-film increments,
version 0.1.0.dev0.

## 1. Design intent

Photon is a scientific library with a thin CLI. It answers a narrow question
correctly and transparently before adding more physics:

> Given an ordered set of passive optical layers and scalar transmittances,
> what fraction of light is transmitted through the stack?

The Phase 0 answer uses `T_total = product(T_i)`. The architecture keeps the
optical data model, the numerical model, provenance, and serialization
separate so that a future transfer-matrix or polarization model can be added
without changing the basic layer vocabulary.

## 2. Component map

```text
              photon.__init__  (public API re-exports)
                       |
  core.layer -------- core.stack -------- io.json_io -------- cli
     |                    |                    |                |
  core.units         optics.scalar            |           displays.presets
  core.provenance         |                   |                |
     |                 optics.spectral --------+          energy.luminance
     |                 optics.thinfilm           materials.schema
     |                 optics.oblique            sensitivity
     |                 optics.absorbing          ranking
     |                 optics.sweep
     |                 optics.indexed_sweep
  validation.checks                              materials.registry
```

Arrows are import-time dependencies. The CLI and JSON layer use the same
public objects as a Python caller; the CLI does not contain a second
verification or simulation path.

## 3. Modules

| Module | Responsibility |
|---|---|
| `core.layer` | Immutable `OpticalLayer`, classification, coefficients, optional data |
| `core.units` | `Thickness` with explicit supported units |
| `core.provenance` | `ValueBasis` labels and read-only `Provenance` metadata |
| `core.stack` | Mutable ordered stack, cumulative result, comparison |
| `optics.scalar` | Running product and total product, with model assumptions |
| `optics.spectral` | Validated spectral grids, interpolation, spectral products |
| `optics.thinfilm` | Narrow normal-incidence, lossless coherent thin-film model |
| `optics.oblique` | Propagating scalar s/p oblique-incidence thin-film model |
| `optics.absorbing` | Separate normal-incidence absorbing model with explicit `n+ik` or `(n, k)` |
| `optics.sweep` | Bounded ordered wavelength/angle sweep helper and typed result |
| `optics.indexed_sweep` | Bounded sweep with wavelength-resolved constant/table film indices |
| `sensitivity` | One-film thickness sensitivity over indexed-sweep inputs |
| `ranking` | Explicit-offset ranking, scenario ranking, joint grids, ceiling screening, and two-grid sampling comparison |
| `materials.refractive_index` | Immutable real refractive-index tables and interpolation |
| `displays.presets` | Illustrative synthetic LCD and external-filter stacks |
| `energy.luminance` | Simplified equal-luminance optical-drive-power ratio |
| `materials.schema` | Material property values and unknown-value representation |
| `materials.registry` | Small in-memory material record store |
| `validation.checks` | Finite, range, sequence, mapping, conservation checks |
| `io.json_io` | Versioned JSON schema and strict parsers |
| `io.indexed_sweep` | Versioned indexed-sweep input, strict loader, and serializer |
| `cli` | `validate`, `simulate`, `compare`, `sweep`, `sweep-indexed`, `sensitivity`, `rank-thickness`, `rank-scenarios`, `rank-grid`, `screen-grid`, `compare-sampling`, JSON output and exit codes |

## 4. Data flow

### Python

```text
OpticalLayer objects
  -> OpticalStack
  -> calculate_transmission()
  -> TransmissionResult (total, stages, model, assumptions)
```

### JSON and CLI

```text
JSON text/file
  -> duplicate-key and non-finite-number rejection
  -> version, kind, units, key-set checks
  -> layer/provenance/spectral validation
  -> OpticalStack
  -> TransmissionResult or StackComparison
```

Errors are grouped under `PhotonError`. Validation failures are also
`ValueError` subclasses where that is useful to Python callers. Serialization
errors add a path such as `$.stack.layers[2].transmittance`.

## 5. Key invariants

- Optical fractions are finite and in `[0, 1]`.
- A complete passive-layer triple must satisfy `T + R + A = 1` within a
  documented tolerance and is never normalized silently.
- Missing reflectance or absorptance remains `None` and is not inferred.
- Layer identifiers are unique within a stack; order is preserved.
- Every completed scalar result reports the model identifier and assumptions.
- An empty stack is the identity, with total transmission one.
- Spectral wavelengths are finite, positive, strictly increasing, and at least
  two samples; out-of-range requests do not extrapolate by default.
- Material values with a non-unknown basis require a source identifier; unknown
  properties cannot carry a numeric value.
- The coherent thin-film function validates its own inputs, uses finite
  characteristic-matrix arithmetic, and checks R/T bounds and conservation
  before any roundoff clipping. Its layer container must be ordered; unordered
  sets/frozensets are rejected rather than sorted or inferred.
- The oblique function keeps the normal API separate, validates propagating
  cosines for active layers and the substrate, rejects critical and
  near-critical cases, and computes transmitted power from amplitude and
  admittance ratio before bounds/conservation checks.
- The absorbing function is a separate complex-index API. It requires
  explicit `n+ik` or `(n, k)`, rejects real-index tables and real `(n, d)`
  pairs, computes `A` from the Poynting flux, and checks `R + T + A = 1`
  within `1e-9` for that model only.

## 6. Extension points

- **New optical model:** add a new explicit model function rather than changing
  the meaning of `SCALAR_MODEL_ID`. The current result object already carries a
  model identifier and assumptions.
- **Thin-film model extension:** normal-incidence, propagating scalar s/p,
  and absorbing complex-index solvers are deliberately narrow and remain
  separate APIs. Broader evanescent/total-internal-reflection, full
  polarization/Jones, or other angular models need a new API decision.
  Real-index tables are not upgraded into absorption. `tmm` remains outside
  the runtime dependency set. An optional `[benchmark]` extra can compare the
  current lossless real-index solvers with `tmm`; see ADR 0017. That
  cross-check does not extend the solver domain. The absorbing model is
  recorded in ADR 0018.
- **Polarization:** Jones/Mueller matrices must be a separate model with
  explicit complex field and stack-order conventions.
- **Display presets:** add synthetic or properly sourced presets with provenance
  labels; do not relabel synthetic values as measured.
- **Browser visualization:** consume versioned stack JSON. The JSON schema is
  the interchange boundary, not a requirement for a web backend in the Python
  package.
- **Material datasets:** add optional adapters outside the core requirement;
  a local registry is not a materials database.
- **Uncertainty propagation:** future work should carry parameter
  distributions/measurement uncertainties rather than silently treating scalar
  inputs as exact.

## 7. Deliberate omissions

Phase 0 does not include polarization algebra, radiometric units, emitter
spectra, photometric weighting, an optical-constant database, a web app, or
experimental calibration. Narrow Phase 1 thin-film solvers exist for
lossless normal incidence, propagating scalar s/p angles, and a separate
normal-incidence absorbing complex-index model. They are separate from the
scalar stack, JSON, and energy models. The lossless solvers do not include
absorption or complex indices. None of these solvers includes evanescent
waves, total internal reflection, or Jones/Mueller matrices. They are not a
complete Phase 1 implementation.

## 8. Recorded decisions

- [ADR 0001: package layout and dependencies](decisions/0001-package-layout-and-dependencies.md)
- [ADR 0002: scalar transmission model](decisions/0002-scalar-transmission-model.md)
- [ADR 0003: JSON schema and units](decisions/0003-json-schema-and-units.md)
- [ADR 0004: spectral data and out-of-range policy](decisions/0004-spectral-data-and-out-of-range-policy.md)
- [ADR 0005: narrow coherent thin-film model](decisions/0005-thin-film-model.md)
- [ADR 0006: propagating oblique-incidence thin films](decisions/0006-oblique-incidence.md)
- [ADR 0007: bounded thin-film sweep command](decisions/0007-bounded-thinfilm-sweep.md)
- [ADR 0008: wavelength-dependent index tables and indexed sweep](decisions/0008-indexed-material-sweep.md)
- [ADR 0009: versioned indexed-sweep input and CLI](decisions/0009-indexed-sweep-input-and-cli.md)
- [ADR 0010: independent thin-film boundary-condition benchmark](decisions/0010-independent-thinfilm-benchmark.md)
- [ADR 0011: one-film thickness sensitivity study](decisions/0011-one-film-thickness-sensitivity.md)
- [ADR 0012: score and rank explicitly supplied thickness offsets](decisions/0012-rank-explicit-thickness-offsets.md)
- [ADR 0013: rank candidates across explicit sampled thickness deviations](decisions/0013-sampled-thickness-scenarios.md)
- [ADR 0014: joint two-film thickness grid comparison](decisions/0014-joint-two-film-thickness-grid.md)
- [ADR 0015: screen joint film designs against reflectance ceilings](decisions/0015-reflectance-limit-grid-screening.md)
- [ADR 0016: compare screening on two explicit sampling grids](decisions/0016-two-grid-sampling-comparison.md)
- [ADR 0017: external thin-film comparison against tmm](decisions/0017-external-tmm-comparison.md)
- [ADR 0018: absorbing films with an explicit complex-index model](decisions/0018-absorbing-complex-index-films.md)
