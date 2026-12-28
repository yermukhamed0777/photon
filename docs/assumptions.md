# Assumptions, Scope, and Evidence Labels

## 1. Model assumptions

### Scalar stack

- Light is treated through scalar transmittance factors in the stated order.
- Each layer is passive and non-emitting; no gain or light recycling is
  included.
- Coherent interference, multiple reflections, polarization, and spatial
  scattering are absent.
- Scalar coefficients are treated as wavelength- and angle-independent inputs.
- Optional spectral data on a layer is stored but not used by the scalar
  calculation.
- The stack is evaluated in a single pass.

### Energy relationship

- Emitted luminance scales linearly with optical drive power and transmittance.
- Other conditions are held constant.
- The comparison is at equal emitted luminance.
- The result concerns optical drive power, not total device electrical power.

### Spectral operations

- Linear interpolation between stored samples is an approximation chosen by
  this library.
- No default extrapolation occurs.
- Spectral products are sampled at merged breakpoints and represented linearly
  between them.

### Coherent thin-film model

- The normal-incidence model is limited to normal incidence, lossless,
  isotropic, nonmagnetic dielectric layers with finite positive real indices
  and finite nonnegative thicknesses in nanometres.
- It uses a characteristic-matrix stack in incident-to-substrate order and
  computes R and T from the resulting amplitudes. The caller is responsible for
  that ordered input: unordered `set`/`frozenset` containers are rejected and
  repeated layers are retained. It does not define `T = 1 - R`.
- Bounds and conservation are checked with an absolute tolerance of `1e-9`
  before tiny binary64 excursions may be clipped. Nonfinite and unsupported
  ranges raise `OpticalValidationError`.
- Absorption, complex refractive indices, oblique incidence, polarization
  algebra, material dispersion, and experimental uncertainty are not modelled
  by the lossless normal-incidence function.
- The thin-film function is independent of the Phase 0 scalar stack and energy
  relationship. It is not integrated into their JSON or CLI.

### Oblique propagating s/p model

- The separate oblique function is restricted to finite angles in `[0, 90)`
  measured from the incident surface normal and exactly `"s"` or `"p"`
  polarization. The two channels are independent scalar calculations.
- It accepts the same ordered real-index layer domain as the normal model but
  rejects unordered containers, critical/near-critical incidences, and
  nonpropagating active films or substrate. The conservative guard is
  `cosine squared <= 1e-12`; angles are never adjusted.
- Zero-thickness films are identity after validation. Transmitted power is
  computed from the tangential-field amplitude and exit-to-entry admittance
  ratio, then checked for bounds and conservation against the existing `1e-9`
  tolerance.
- Absorption, complex refractive indices, evanescent waves, total internal
  reflection, Jones/Mueller matrices, photometry, material dispersion, and
  experimental uncertainty are not modelled.
- The oblique function is independent of the scalar stack, JSON, and energy
  relationship.

### Absorbing complex-index model

- The separate absorbing function is normal-incidence only. Layers require
  explicit `(n, k, d)` or complex `(n+ik, d)` values with `n > 0` and
  `k >= 0`. Real `(n, d)` pairs and real-index tables are rejected.
- The incident medium is lossless and real. The substrate may be real or
  complex. `T` is the power crossing into the substrate. Film absorptance
  `A` is computed from the Poynting flux. Conservation `R + T + A = 1` is
  checked at `1e-9` for this model only.
- `k = 0` recovers the lossless normal-incidence powers. The lossless
  solvers themselves remain real-index APIs.
- The model ships no published `n/k` data and is not experimental
  validation. It is independent of the scalar stack, JSON, CLI, ranking,
  and energy relationship.

### Bounded sweep orchestration

- The sweep command uses `thinfilm_oblique` for every row, including zero
  degrees, with one constant set of layer indices, thicknesses, and boundary
  indices across all wavelengths and angles.
- Wavelengths and angles must be ordered, nonempty, finite, and within the
  model domain (`wavelength > 0`, `0 <= angle < 90`). Layers must remain ordered
  with duplicates preserved; at most 256 layers and 4096 output rows are
  allowed.
- Results are simulation-only outputs for lossless, nonmagnetic,
  propagating-wave real-index layers. They are not photometric, electrical,
  experimental, scalar-stack, or energy-model claims.
- The command writes no files; a failure produces no partial table.

### Wavelength-dependent index tables and indexed sweeps

- `RefractiveIndexTable` uses ordered, finite, positive wavelengths and
  dimensionless finite positive real indices with at least two samples. It is a
  real-index table, not a complex-index or absorption model. Values above one
  are valid; missing uncertainty is `None`, not zero.
- Interpolation is piecewise linear strictly between adjacent knots. Exact knot
  values are returned as samples, interior values are marked as interpolated
  estimates, and requests outside the inclusive range raise instead of clipping
  or extrapolating. Uncertainty is retained as metadata in base interpolation and propagated deterministically one-at-a-time in uncertainty-aware screening per [ADR 0020](decisions/0020-uncertainty-propagation.md). Per-layer thin-film optical phase is bounded by `MAX_OPTICAL_PHASE_RAD = 2**33` rad per [ADR 0021](decisions/0021-bounded-optical-phase.md).
- `sweep_indexed_thinfilm` resolves film indices at each requested wavelength
  before solving and shares those values across angle rows. It uses the same
  lossless, nonmagnetic, real-index, propagating-wave s/p model, the same
  256-layer/4096-row bounds, and the same ordered duplicate semantics as the
  constant-index sweep. It is separate from scalar stacks, energy calculations,
  and existing JSON.
- Supplying a real refractive index alone does not model absorption. Indexed
  sweeps still use the lossless solver and do not upgrade real-index tables
  into extinction. Absorption requires the separate complex-index model and
  explicit `n+ik` or `(n, k)` values. Results are simulation outputs only,
  with no photometric, electrical, or experimental validation claim.
- The `photon.indexed_sweep` JSON input is a versioned self-contained request,
  not a scalar-stack format. Loading and serialization preserve all original
  table knots, order, duplicate layers, uncertainties, and provenance; running
  still preflights every requested wavelength and rejects extrapolation.

## 2. What the LCD benchmark is and is not

The nine coefficients in the LCD reference preset were supplied for a
deterministic demonstration. The layer entries carry the provenance basis
`synthetic` and a synthetic source identifier. They are not:

- universal LCD industry values;
- measured values for a particular panel;
- optimized design values;
- evidence of display performance.

Do not copy these numbers into a real design without replacing them with
measured or applicable published data and documenting the conditions.

## 3. Provenance bases

`ValueBasis` has five labels:

| Label | Intended meaning |
|---|---|
| `measured` | A value obtained by measurement; source conditions and uncertainty should be recorded when available |
| `published` | A value from a cited publication, datasheet, or database record |
| `synthetic` | A value constructed for a demonstration or test |
| `estimated` | A value produced by a calculation, model, or informed estimate |
| `unknown` | The value is not known; no numeric value may be attached |

A label is metadata supplied by the author of the data. Photon validates
consistency of the record (for example, a non-unknown numeric property needs a
source identifier and unit) but cannot verify that the source is genuine. The
absence of a recorded source is not proof of fabrication; the presence of a
source is not proof of correctness.

## 4. Numerical validation versus physical validation

Unit and regression tests establish that the implementation agrees with the
stated equations and validation rules. They do not establish that:

- the equations are an adequate physical model for a particular device;
- the synthetic coefficients resemble a real display;
- a filter improves visual comfort or health;
- the simplified power ratio predicts a real product's electricity use;
- a quarter-wave reflection minimum at 550 nm implies broadband
  anti-reflection performance or experimental validation.

Physical validation would require measured optical coefficients at documented
conditions, a defined stack and geometry, suitable instruments, uncertainty
analysis, and comparison against the model. Such a programme is not part of
Phase 0 or the current Phase 1 increment.

## 5. Human-facing claims to avoid

Do not describe Photon as production-ready, experimentally validated, a
validated display design tool, or a complete optical simulation suite. Do not
claim medical benefits from reduced blue transmission. Do not claim electrical
energy savings from an added attenuating filter without a model and evidence
for total device power. Do not present synthetic example files as measured
datasets. Do not describe the narrow thin-film model as a broadband AR design,
an absorbing or evanescent/total-internal-reflection solver, a full
polarization/Jones model, or an experimentally validated tool. Do not describe
the normal-incidence function as an oblique solver, or the oblique function as
complete polarization algebra. Do not describe the absorbing model as
experimental validation, a published optical-constant database, or an
oblique/evanescent solver.
