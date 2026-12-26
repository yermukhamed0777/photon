# ADR 0018: Absorbing films with an explicit complex-index model

## Status

Accepted for the Phase 1 increment.

## Context

The normal-incidence and oblique solvers accept finite positive real indices
only. Real-index tables likewise store real `n` and refuse extrapolation.
Those contracts stay in place. Absorption requires extinction, which is a
different optical-constant domain.

This decision adds a separate normal-incidence absorbing-film function. It
does not change the lossless solvers, does not upgrade real-index tables,
does not add a CLI, ranking, or screening command, and does not add published
`n/k` datasets. Runtime dependency remains NumPy only.

## Decision

Add `photon.optics.thinfilm_absorbing`. The function is a new API. It is not
a flag on `thinfilm_interference` or `thinfilm_oblique`.

### What the model is

- Normal-incidence coherent thin-film interference for isotropic, nonmagnetic,
  planar films.
- Explicit complex index `N = n + i k`, or an explicit real pair `(n, k)`.
- Domain: `n` finite and greater than zero; `k` finite and nonnegative;
  thickness finite and nonnegative; wavelength finite and greater than zero.
- Incident medium: finite, positive, real index. Power is normalized in a
  lossless incident half-space.
- Substrate: real lossless index, or complex `n + ik` in the same `(n, k)`
  domain.
- Layers: ordered `(n, k, d)` triples or complex `(n+ik, d)` pairs.
- Return value: `(R, T, A)`.
- `R` and `T` are computed from amplitudes. `T` is the power crossing into
  the substrate. Film absorptance `A` is computed from the time-averaged
  Poynting flux at the incident face.
- Conservation `R + T + A = 1` is checked to an absolute tolerance of
  `1e-9`. That absorbing tolerance applies only to this model. The lossless
  solvers keep `R + T = 1` at `1e-9`.

### What the model is not

- Not a change to the lossless real-index contracts.
- Not a silent upgrade of `RefractiveIndexTable` or of real `(n, d)` layer
  pairs. Those inputs are rejected.
- Not an oblique, s/p, evanescent, or total-internal-reflection solver.
- Not Jones/Mueller algebra, photometry, or scalar-stack/energy integration.
- Not a material database and not a published `n/k` compilation.
- Not a CLI, ranking, or screening feature.
- Not experimental validation. Agreement with Fresnel identities and with the
  lossless solver at `k = 0` is a numerical check.

Gain (`k < 0`) is outside the domain and is rejected.

## Equations and convention

Public indices use `N = n + i k` with `k >= 0` for absorption. The layer
matrix is the form consistent with that convention:

```text
delta_j = 2 pi N_j d_j / lambda

M_j = [[cos(delta_j),            -i sin(delta_j) / N_j],
       [-i N_j sin(delta_j),     cos(delta_j)]]

M = M_1 M_2 ... M_N
```

At `k = 0` this produces the same `R` and `T` as the lossless
normal-incidence solver. The lossless module writes the opposite imaginary
sign with a real index; the two writings are equivalent on the real-index
domain.

With substrate index `N_s`:

```text
B = M_00 + N_s M_01
C = M_10 + N_s M_11

r = (n_0 B - C) / (n_0 B + C)
t = 2 n_0 / (n_0 B + C)
R = |r|^2
T = Re(N_s) / n_0 |t|^2
```

`A` is not defined as `1 - R - T`. With incident amplitude
`E_i = (n_0 B + C) / (2 n_0)`,

```text
A = Re(B conj(C)) / (n_0 |E_i|^2) - T
```

If the substrate is absorbing, power that has entered the semi-infinite
substrate is reported as `T`, not as film absorptance. A bare interface
therefore has `A = 0` and `R + T = 1`.

## Documented analytical checks

These values are synthetic model references, not measured or published
optical constants.

1. `k = 0` recovery. Layers `(1.38, 0, 100 nm)` then `(1.82, 0, 70 nm)`,
   incident index `1.0`, substrate `1.5`, wavelength `550 nm`, must match
   `thinfilm_interference` within `1e-12` absolute, with `A` within `1e-12`
   of zero.
2. Absorbing single interface. Incident index `1.0`, substrate
   `1.5 + 0.1 i`, empty film list:

   ```text
   R = ((1.5 - 1)^2 + 0.1^2) / ((1.5 + 1)^2 + 0.1^2) = 0.26 / 6.26
     = 0.0415335463258786
   T = 1 - R = 0.9584664536741214
   A = 0
   ```

   Comparison tolerance: `1e-12` absolute.
3. Absorbing slab. Incident index `1.0`, film `N = 1.5 + 0.1 i`,
   thickness `100 nm`, substrate `1.5`, wavelength `550 nm`:

   ```text
   R = 0.041389788963461606
   T = 0.7685174553764285
   A = 0.19009275566010997
   ```

   Comparison tolerance: `1e-12` absolute. `T` is not `1 - R`.

Invalid `n`, `k`, thickness, and wavelength raise `OpticalValidationError`.

## Consequences

The lossless solvers remain the real-index models. Absorbing calculations
must call `thinfilm_absorbing` with explicit extinction. Indexed sweeps,
ranking, and screening continue to use the lossless propagating solver and
do not acquire absorption by reading a real-index table.

This increment is a numerical model with analytical limits. It is not
experimental validation, not a coating-design qualification, and not a
reason to treat synthetic `n` and `k` as material data.
