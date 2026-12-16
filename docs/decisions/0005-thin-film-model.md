# ADR 0005 — Narrow Coherent Thin-Film Model

- **Status:** Accepted for the Phase 1 increment
- **Date:** 2026-12-15
- **Scope:** normal-incidence coherent optics for the existing
  `thinfilm_interference` API. This is not completion of the full Phase 1
  roadmap.

## Context

The experimental thin-film branch contains a narrow transfer-matrix function
with an existing tuple API. Correctness review found input-validation,
numerical-range, and transmission-formula defects. The model is intentionally
limited to lossless, isotropic, nonmagnetic dielectric layers with real
positive refractive indices at normal incidence.

`tmm` is not installed in the workspace environment, so it cannot be used as an
external reference without adding a dependency or installing an unverified
package. The work order requires no new runtime dependency.

## Alternatives considered

1. Replace the implementation with a dependency on an established thin-film
   library such as `tmm`.
2. Keep the narrow NumPy characteristic-matrix solver and validate it against
   independent analytical Fresnel calculations.
3. Expand the model immediately to absorbing materials, oblique incidence,
   polarization, and wavelength arrays.

## Decision

Retain the existing signature and return type:

```python
thinfilm_interference(
    wavelength_nm: float,
    layers: Iterable[tuple[float, float]],
    n_incident: float = 1.0,
    n_substrate: float = 1.0,
) -> tuple[float, float]
```

The input contract remains:

- wavelength in nanometres, finite and greater than zero;
- `layers` an ordered iterable from incident medium to substrate as `(n, d)`
  pairs. The caller is responsible for iteration order and intentional
  duplicates; `set`/`frozenset` containers are rejected rather than sorted or
  reordered;
- `n` finite, real, and greater than zero;
- `d` finite and nonnegative, in nanometres;
- incident and substrate media semi-infinite, lossless, with finite positive
  real indices;
- no absorption, oblique incidence, polarization, or complex refractive-index
  support.

The implementation retains the existing NumPy dependency and the 2x2
characteristic-matrix formulation. It does not add `tmm` as a dependency. The
missing `tmm` comparison is recorded instead of represented as an external
validation result.

## Equations and boundary convention

For layer `j`, with thickness `d_j` in nanometres, wavelength `lambda` in
nanometres, and real index `n_j`:

```text
delta_j = 2 pi n_j d_j / lambda

M_j = [[cos(delta_j),             i sin(delta_j) / n_j],
       [i n_j sin(delta_j),      cos(delta_j)]]
```

The stack matrix is the incident-to-substrate ordered product:

```text
M = M_1 M_2 ... M_N
```

The boundary convention is the standard characteristic-matrix convention for
normal incidence in the lossless, nonmagnetic case: tangential electric and
magnetic fields are continuous across each interface, and the layer matrix
relates the fields at the incident side to those at the substrate side. With
substrate index `n_s`, define:

```text
B = M_00 + n_s M_01
C = M_10 + n_s M_11

r = (n_0 B - C) / (n_0 B + C)
t = 2 n_0 / (n_0 B + C)
R = |r|^2
T = (n_s / n_0) |t|^2
```

For an empty layer list or an all-zero-thickness stack, `M` is the identity and
the expressions reduce to the bare-interface Fresnel coefficients. `N = 0` is
the identity case, not a separate code path.

The reflected and transmitted values are both computed from the amplitudes.
They are not defined as `T = 1 - R`; conservation is an independent check.

## Numerical policy

- Validate the ordered input iterable and every pair explicitly, rejecting
  unordered `set`/`frozenset` containers; do not truth-test a generator or use
  an invalid container as "empty".
- Reject booleans, complex values, nonfinite numbers, negative thickness, and
  malformed pairs with `OpticalValidationError`.
- Guard phase calculation and trigonometric evaluation; a nonfinite phase is
  an unsupported numerical range.
- Guard matrix construction and multiplication with NumPy's floating-point
  error state; a nonfinite matrix entry is an unsupported numerical range.
- Guard boundary-field, denominator, reflection-amplitude, and transmission-
  amplitude arithmetic; reject nonfinite or zero denominators.
- Compute both powers from amplitudes. Check finiteness, bounds, and
  conservation before any roundoff handling.
- Use an absolute conservation/bounds tolerance of `1e-9`. Only deviations
  within that tolerance may be clipped to the closed interval `[0, 1]`.
  Substantial deviations raise `OpticalValidationError`; they are not silently
  clamped.

## Verification strategy

Because `tmm` is unavailable, the model is checked with independent analytical
calculations:

- bare-interface Fresnel reflectance and transmittance;
- physical bounds and conservation;
- quarter-wave minimum, zero-thickness, and half-wave limits;
- non-design-wavelength comparison to an independent reflected-wave recursion
  that combines interface Fresnel coefficients from the substrate side;
- the two-layer ordering values in the existing review fixture, reproduced by
  that recursion.

These are numerical checks, not experimental validation.

## Consequences and limitations

- The model remains a narrow normal-incidence, lossless, real-index teaching
  and research foundation.
- It does not represent absorption, oblique incidence, polarization, complex
  indices, or a material database.
- It is not a complete Phase 1 thin-film/polarization platform and does not
  claim experimental validity.
- A later decision may adopt or compare against an established thin-film
  library after dependency and API review.
- A separate propagating s/p function is recorded in ADR 0006; it leaves this
  normal-incidence API and contract unchanged.
