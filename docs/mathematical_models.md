# Mathematical Models

This document states what the Phase 0 code computes, including domains and
rounding. These are model statements, not claims about every display.

## 1. Single-pass scalar transmission

For layers `i = 1, ..., n` with scalar transmittance `T_i` in `[0, 1]`:

```text
T_total = T_1 * T_2 * ... * T_n
```

The cumulative transmission after layer `k` is:

```text
T_cumulative(k) = product(T_i for i = 1..k)
```

For an empty stack, `T_total = 1` and there are no cumulative stages. The
calculation uses unrounded IEEE-754 binary64 arithmetic in layer order.
Because all factors are in `[0, 1]`, the product is also in `[0, 1]`.

### What the model omits

The product assumes each layer contributes an independent scalar transmission
factor to a single pass. It does not model:

- coherent interference between reflected waves;
- multiple reflections and optical cavities;
- polarization transformations or analyzer alignment;
- light recycling, waveguiding, or spatial scattering redistribution;
- wavelength dependence inside the stack calculation;
- angle dependence, emitter spectra, or photometric weighting.

Optional spectral data stored on a layer is validated and preserved, but the
scalar product uses the layer's scalar `transmittance` field. There is no
implicit integration of the spectrum to a scalar. The result object lists these
model assumptions.

### LCD benchmark

The illustrative coefficients are:

```text
0.80 * 0.90 * 0.95 * 0.90 * 0.42 * 0.90 * 0.33 * 0.95 * 0.98
```

The unrounded binary64 result is `0.07149143786400002`. The decimal reference
`0.071491437864` differs only by binary64 rounding. A regression test checks
the value with an absolute tolerance of `1e-15` and checks its 12-decimal
formatted form. The coefficients are synthetic demonstration assumptions, not
universal industry values.

Adding a passive scalar filter with `T = 0.80` gives:

```text
T_modified = 0.071491437864... * 0.80 = 0.057193150291200014
```

which is approximately `0.0571931502912`. In this scalar model the extra factor
can only leave the total unchanged (when the filter transmittance is one) or
reduce it. This is a model statement, not a claim about total device power.

## 2. Passive-layer conservation

For a passive, non-emitting layer whose three coefficients refer to the same
conditions and wavelength:

```text
T + R + A = 1
```

Photon enforces this when all three are supplied, within an absolute tolerance
of `1e-9`. Violations are rejected. If only some are supplied, known terms may
not already sum above one; omitted terms are not inferred as zero or as a
remainder. A user who needs conservation to hold should supply all three.

The tolerance is a numerical check tolerance, not a statement of measurement
uncertainty. It is intentionally much smaller than typical display-level
uncertainties and does not make scalar coefficients physically validated.

## 3. Simplified equal-luminance drive-power model

Under the explicit assumptions that emitted luminance is proportional to
optical drive power and transmittance with all other conditions fixed:

```text
L = k * P * T
```

For equal luminance:

```text
L_baseline = L_modified
k * P_baseline * T_baseline = k * P_modified * T_modified
P_modified / P_baseline = T_baseline / T_modified
```

For an added filter with `T_modified = 0.80 * T_baseline`:

```text
P_modified / P_baseline = 1 / 0.80 = 1.25
```

The relative increase is 0.25, or 25%. This model defines the comparison only
for positive transmittance in both configurations. A zero baseline
transmittance describes a zero-luminance reference, while a zero modified
transmittance gives a zero denominator (and no finite modified drive power can
match a positive baseline luminance). Rather than assigning a misleading
limiting value to these degenerate zero-emission comparisons, the function
raises `ModelInputError`.

Limits of this relationship:

- `L` here is the emitted luminance in the model, not a complete display
  luminance model with gamma, color gamut, ambient light, or adaptation.
- `P` is optical drive power, not total electrical power. Backlight or driver
  efficiency, electronics, refresh, temperature, and dimming behavior are not
  modelled.
- Real displays may change spectrum, color, dimming, or efficiency when
  transmission changes. Those effects require separate models and data.
- Therefore the 1.25 ratio must not be reported as a measured or guaranteed
  electrical-energy result. It is a mathematical consequence of the stated
  simplified relation.

## 4. Spectral interpolation

A spectrum is a set of pairs `(lambda_i, T_i)` in nanometres and dimensionless
[0, 1] transmittance with:

```text
lambda_1 < lambda_2 < ... < lambda_n,  n >= 2
```

All values must be finite. For an in-range query, Photon uses piecewise linear
interpolation on the original grid. Values at the endpoints are included.

The default out-of-range behavior is to raise `SpectralRangeError`. There is no
extrapolation. The caller can explicitly select `out_of_range="nan"` to receive
NaN for outside queries while still interpolating in-range queries. That mode
is a missing-value signal, not a physical prediction.

## 5. Spectral multiplication

For two spectra `T_a(lambda)` and `T_b(lambda)`, their product is defined on the
overlap of their wavelength ranges:

```text
lower = max(min(lambda_a), min(lambda_b))
upper = min(max(lambda_a), max(lambda_b))
```

If there is no overlap, or the overlap contains fewer than two distinct sample
points, a `SpectralRangeError` is raised. Otherwise Photon samples the product
on the union of both grids' original breakpoints inside `[lower, upper]`. Each
factor is linearly interpolated at those points. Between them, the stored
product is linearly interpolated.

The product of two piecewise-linear functions is generally quadratic between
breakpoints, so this representation is a documented discretization, not an
exact symbolic product. It is intended for reproducible sampled calculations on
compatible grids. No medical or biological claim is made for any filtered
spectrum.

## 6. Coherent thin-film model

The separate `photon.optics.thinfilm_interference` function models a
normal-incidence, lossless, nonmagnetic dielectric stack with finite positive
real refractive indices and finite nonnegative thicknesses in nanometres. It
does not support absorption, complex indices, oblique incidence, or
polarization.

For layer `j` with index `n_j`, thickness `d_j` in nanometres, and wavelength
`lambda` in nanometres:

```text
delta_j = 2 pi n_j d_j / lambda

M_j = [[cos(delta_j),             i sin(delta_j) / n_j],
       [i n_j sin(delta_j),      cos(delta_j)]]

M = M_1 M_2 ... M_N
```

The factors are ordered from the incident medium to the substrate, and the
off-diagonal signs use the standard characteristic-matrix convention for
normal incidence with continuous tangential electric and magnetic fields. The
caller must supply an ordered iterable; `set` and `frozenset` outer containers
are rejected, the library never sorts or infers order, and repeated layers are
retained. With substrate index `n_s`:

```text
B = M_00 + n_s M_01
C = M_10 + n_s M_11

r = (n_0 B - C) / (n_0 B + C)
t = 2 n_0 / (n_0 B + C)
R = |r|^2
T = (n_s / n_0) |t|^2
```

For an empty stack or an all-zero-thickness stack, `M` is the identity and the
expressions reduce to the bare-interface Fresnel coefficients. The
transmitted power is computed from the amplitude `t`; it is not defined as
`1 - R`. Both powers are checked for finiteness, bounds, and conservation
within an absolute tolerance of `1e-9` before tiny binary64 excursions are
clipped. A substantial violation of bounds or conservation raises
`OpticalValidationError`.

The model guards phase computation, trigonometric terms, characteristic-matrix
products, boundary fields, amplitudes, and division. Nonfinite or unsupported
numerical ranges raise `OpticalValidationError` rather than returning NaN or
issuing a warning. `tmm` is not a runtime dependency. Tests use independent
Fresnel reflection recursion and analytical limits, and an optional
`photon[benchmark]` extra can cross-check a fixed lossless real-index matrix
against `tmm` as recorded in ADR 0017. That comparison is numerical, not
experimental. A quarter-wave reflection minimum near 550 nm is a narrow
numerical result, not a broadband anti-reflection design or an experimental
claim.

## 7. Oblique-incidence propagation model

The separate `photon.optics.thinfilm_oblique` function models propagating
scalar s and p channels in the same lossless, nonmagnetic, real-index layer
domain. Angles are measured from the surface normal. For incident index `n0`
and angle `theta0`:

```text
q = n0 sin(theta0)
c_j = sqrt(1 - (q / n_j)^2)       (positive propagating cosine)
Y_j = n_j c_j                     (s)
Y_j = n_j / c_j                   (p)

delta_j = 2 pi n_j d_j c_j / lambda
M_j = [[cos(delta_j),             i sin(delta_j) / Y_j],
       [i Y_j sin(delta_j),      cos(delta_j)]]
```

The same admittance definition is used for the incident medium and substrate.
With substrate admittance `Y_sub` and incident admittance `Y0`:

```text
B = M_00 + Y_sub M_01
C = M_10 + Y_sub M_11

r = (Y0 B - C) / (Y0 B + C)
t = 2 Y0 / (Y0 B + C)
R = |r|^2
T = (Y_sub / Y0) |t|^2
```

These are tangential-field amplitudes. At zero degrees both channels reduce to
the normal-incidence solver. A conservative guard rejects `c_j^2 <= 1e-12` in
the incident medium, active films, and substrate, so critical, near-critical,
nonpropagating, and near-grazing cases raise `OpticalValidationError` instead
of returning NaN or adjusted angles. Zero-thickness films are identity after
input validation. Absorption, evanescent waves, total internal reflection, and
Jones/Mueller matrices are not included. The transmitted power is computed from
the amplitude and admittance ratio, not as `1 - R`.

## 8. Absorbing complex-index model

The separate `photon.optics.thinfilm_absorbing` function models
normal-incidence coherent stacks whose films may absorb. Indices are supplied
explicitly as `N = n + i k` or as `(n, k)`, with finite `n > 0` and finite
`k >= 0`. The incident medium remains a finite positive real index. The
substrate may be real or complex in that same domain. Real `(n, d)` pairs and
real-index tables are rejected; they are not upgraded to extinction.

```text
delta_j = 2 pi N_j d_j / lambda

M_j = [[cos(delta_j),            -i sin(delta_j) / N_j],
       [-i N_j sin(delta_j),     cos(delta_j)]]

M = M_1 M_2 ... M_N

B = M_00 + N_s M_01
C = M_10 + N_s M_11

r = (n_0 B - C) / (n_0 B + C)
t = 2 n_0 / (n_0 B + C)
R = |r|^2
T = Re(N_s) / n_0 |t|^2
A = Re(B conj(C)) / (n_0 |E_i|^2) - T
```

where `E_i = (n_0 B + C) / (2 n_0)`. `T` is the power crossing into the
substrate. Absorption inside a semi-infinite substrate is not counted as film
absorptance. `A` is not defined as `1 - R - T`. The three powers are checked
for bounds and for `R + T + A = 1` within an absolute tolerance of `1e-9`
before tiny binary64 excursions are clipped. That conservation rule applies
only to this model.

At `k = 0`, `R` and `T` recover the lossless normal-incidence result. A bare
interface from `n_0 = 1` to `N_s = 1.5 + 0.1 i` has
`R = 0.26/6.26`. These checks are numerical, not experimental.

## 9. Floating-point reporting

Library code returns binary64 values without rounding. JSON output stores those
values. Documentation occasionally shows a shortened decimal; tests document
the tolerance used for comparisons. Display rounding is a presentation choice
and must not be used as an input to a scientific decision.

## Design-decision cross-references

- **Index-uncertainty propagation:** Deterministic one-at-a-time index-uncertainty propagation for indexed thin-film screening is specified in [ADR 0020](decisions/0020-uncertainty-propagation.md).
- **Thin-film optical-phase domain bound:** Both thin-film solvers bound per-layer optical phase at `MAX_OPTICAL_PHASE_RAD = 2**33` rad to preserve binary64 phase resolution, as documented in [ADR 0021](decisions/0021-bounded-optical-phase.md).
