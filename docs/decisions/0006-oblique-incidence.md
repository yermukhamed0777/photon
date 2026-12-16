# ADR 0006 — Propagating Oblique-Incidence Thin Films

- **Status:** Accepted for the Phase 1 increment
- **Date:** 2026-12-15
- **Scope:** a separate scalar s/p oblique-incidence calculation for lossless,
  nonmagnetic, real-index layers. This does not complete the Phase 1
  thin-film/polarization roadmap.

## Context

`thinfilm_interference` deliberately remains a normal-incidence API. Users need
to compare reflected and transmitted power for s- and p-polarized propagating
waves at several angles. The extension must not change the existing normal
contract, infer order, silently adjust angles, or treat evanescent and
total-internal-reflection cases as ordinary propagating waves.

## Proposed interface

```python
thinfilm_oblique(
    wavelength_nm: float,
    layers: Iterable[tuple[float, float]],
    *,
    angle_deg: float,
    polarization: str,
    n_incident: float = 1.0,
    n_substrate: float = 1.0,
) -> tuple[float, float]
```

The function returns `(R, T)` power fractions. `angle_deg` is measured from the
incident surface normal and must be finite in `[0, 90)`. `polarization` must be
exactly `"s"` or `"p"`. The normal-incidence function is unchanged.

The layer domain matches the existing model: an ordered iterable of `(n, d)`
pairs with finite positive real indices, finite nonnegative thicknesses in
nanometres, retained duplicates, and one-shot iterable support. Unordered
`set`/`frozenset` containers and malformed inputs raise
`OpticalValidationError`. Zero-thickness films are identity after their inputs
are validated. Absorption, complex indices, evanescent waves, total internal
reflection, Jones/Mueller matrices, photometry, and scalar-stack/energy
integration are excluded.

## Equations and convention

For incident index `n0` and angle `theta0`, use the conserved tangential
wavevector:

```text
q = n0 sin(theta0)
c_j = sqrt(1 - (q / n_j)^2)       (positive propagating cosine)
```

For a layer with index `n_j`, thickness `d_j`, and phase
`delta_j = 2 pi n_j d_j c_j / wavelength`, the admittance is

```text
Y_j = n_j c_j       for s polarization
Y_j = n_j / c_j     for p polarization
```

The same admittance definition applies to the incident and substrate media.
The characteristic matrix is

```text
M_j = [[cos(delta_j),             i sin(delta_j) / Y_j],
       [i Y_j sin(delta_j),      cos(delta_j)]]

M = M_1 M_2 ... M_N
```

With substrate admittance `Y_sub` and incident admittance `Y0`:

```text
B = M_00 + Y_sub M_01
C = M_10 + Y_sub M_11

r = (Y0 B - C) / (Y0 B + C)
t = 2 Y0 / (Y0 B + C)
R = |r|^2
T = (Y_sub / Y0) |t|^2
```

The amplitudes are tangential-field amplitudes; they are not identified with
total-field conventions that differ by a cosine factor. Transmitted power is
computed from the amplitude and exit-to-entry admittance ratio, not by
subtracting reflectance from one. At zero degrees both channels reduce to the
existing normal-incidence formulas. The convention follows the tangential-field
multilayer formulation discussed by Steven J. Byrnes, "Multilayer optical
calculations", arXiv:1603.02720; no external solver comparison or experimental
validation is claimed.

## Numerical guard and failure behavior

- A conservative `c_j^2 <= 1e-12` guard rejects critical, near-critical,
  nonpropagating, and near-grazing numerical cases. It is applied to the
  incident medium, active films (`d_j > 0`), and substrate. The angle is never
  adjusted and `NaN` is never returned.
- Nonfinite phases, trigonometric values, matrices, admittances, boundary
  fields, amplitudes, powers, or zero denominators raise
  `OpticalValidationError`.
- Bounds and lossless conservation are checked to the existing absolute
  tolerance of `1e-9` before tiny binary64 excursions are clipped. Substantial
  deviations raise rather than being silently repaired.
- Empty ordered layers are the bare interface. Zero-thickness films do not
  contribute a phase or matrix, but their index and thickness are still
  validated.

## Verification plan

Tests compare both channels at zero degrees with the normal solver, check
Brewster-angle and single-interface Fresnel values independently, compare a
nontrivial two-layer stack in both orders at 30 and 60 degrees against a
test-only Fresnel recursion, and exercise invalid angles, polarization,
unordered or malformed layers, critical glass-to-air incidence, nonpropagating
buried films, zero-thickness films, and overflow cases with warnings promoted
to errors. The example and table are tested separately.
