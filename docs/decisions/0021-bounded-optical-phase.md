# ADR 0021: Bound the optical phase in thin-film solvers

## Status

Accepted for the numerical-domain hardening increment (audit P0-3). The
accuracy rationale was corrected after review; the constant is unchanged.

## Context

Both solvers accumulate a per-layer optical phase

```
delta_j = 2*pi * n_j * d_j * cos(theta_j) / lambda
```

and previously checked only `math.isfinite(delta_j)`. Binary64 represents the
phase with a spacing that grows with its magnitude: at `2**33` rad the spacing
is `2**-19` rad, and at `2**53` rad it is 2 rad, so the stored phase no longer
carries a fractional turn. On this platform libm's argument reduction still
evaluates the stored float accurately; the limitation is the stored phase, not
the trigonometric implementation. The characteristic-matrix conservation
identity `R + T = 1` is algebraic in whatever `sin`/`cos` values were produced,
so it cannot detect a collapsed phase. A lossless stack with `n = 1.5`,
`d = 1e15` nm at 550 nm therefore returned reflectance drifting from
`0.1453684480` to `0.1453729778`, and at `d = 1e20` nm returned `0.0157705972`
while still satisfying `R + T = 1`.

A numerically meaningful guard must bound the phase itself, not `n*d/lambda`,
so a single threshold covers normal and oblique incidence.

## Decision

`photon.optics.thinfilm.MAX_OPTICAL_PHASE_RAD = float(2**33)` (~8.59e9 rad) is
the largest per-layer optical phase the solvers accept. `_require_bounded_phase`
raises `OpticalValidationError` above it; nothing is clipped or wrapped
silently. `thinfilm_interference` labels the failure `layers[i]`; the oblique
solver passes its own layer label.

Justification: binary64 has a 53-bit significand, so at magnitude `2**33` rad
the spacing between adjacent floats is `2**33 / 2**52 = 2**-19` rad
(~1.9e-6 rad); at `2**53` rad the spacing is 2 rad and the stored phase carries
no fractional turn at all. The `2**-19` rad spacing is about 1900 times larger
than the `1e-9` tolerance, i.e. roughly 3.3 orders of magnitude *above* it, not
below it. The `1e-9` tolerance applies to the algebraic conservation identity
`R + T = 1`; it is not a bound on agreement with an exact-phase oracle.

On this platform, `math.sin`/`math.cos` evaluate the stored binary64 phase to
better than one ulp (measured at most 0.49 ulp near the bound against a
70-digit Decimal oracle). The dominant error is formation of the phase itself:
`2*pi*n*d/lambda` rounds in binary64, including the rounded `math.pi` constant,
leaving a phase error of up to about `1.6e-6` rad in the sampled boundary cases
(a few `1e-7` rad at the nominal boundary sample). Multiplied by the
stack's reflectance sensitivity `|dR/dphase|`, this produced a measured
worst-case reflectance deviation from the exact-phase calculation of about
`2.4e-7` for air/1.5/1.0 and `1.6e-6` for the high-contrast air/3.5/1.0 stack
over 3000 sampled phases spanning one `2*pi` interval inside the accepted
domain at `2**33`; at `0.99 * 2**33` the corresponding values were about
`2.3e-7` and `1.6e-6`. The lossless
conservation check cannot detect this error because it is algebraic in whatever
`sin`/`cos` values were returned.

The guard is therefore a physical-domain sanity bound, not an oracle-accuracy
certificate: it admits phases up to the first binary64 exponent at which the
phase spacing reaches about `2e-6` rad, and rejects larger phases whose spacing
is coarser still (at `2**53` rad it is 2 rad). The threshold is a deliberate
convention, not a value derived from the `1e-9` tolerance. At 550 nm and
`n = 1.5` the bound corresponds to about `5.06e11` nm (506 m of film), which no
physical interference coating approaches. The `1e-9` conservation tolerance must
not be read as a guarantee of `1e-9` absolute reflectance accuracy near the
bound. Tightening the bound would move the accuracy/size trade-off but not
change the mechanism, and would reject thick coherent layers that the model can
still evaluate; a caller that needs a particular absolute accuracy at very large
phase must form the phase at higher precision externally.

## Consequences

- `thinfilm_interference(550.0, [(1.5, 1e20)])` raises `OpticalValidationError`
  instead of returning noise; `thinfilm_oblique` behaves identically for `s` and
  `p` polarization at every accepted angle.
- Boundary behaviour is pinned by tests: rejection at `1e12`, `1e15`, `1e20` nm
  and at a `1e-6` micrometre wavelength, plus an acceptance case at 0.99x the
  bound that still satisfies `|R + T - 1| <= 1e-9`.
- `tests/unit/test_phase_bound_accuracy.py` pins the accuracy statement with an
  independent 70-digit Decimal oracle: at `2**33` and `0.99 * 2**33` the
  reflectance deviation stays inside a documented envelope (`4e-7` for
  air/1.5/1.0, `2e-6` for air/3.5/1.0), the stored phase's `sin`/`cos` are
  within one ulp, and `R + T = 1` still holds to `1e-9` even where the oracle
  deviation is larger than `1e-9`.
- The bound is exported so callers and tests can reason about it symbolically;
  it is not a tunable parameter and cannot be relaxed through JSON input.
- No dependency was added and no existing scientific assertion was weakened.
