# ADR 0010: Independent thin-film boundary-condition benchmark

## Status

Accepted for PHO-015M/N.

## Context

The shipped `thinfilm_oblique` solver uses a characteristic-matrix recurrence.
An independent numerical check is useful for the propagating, lossless,
nonmagnetic, real-positive-index s/p domain, but a comparison is only useful if
the reference does not import the production solver or its test helpers and if
disagreement is visible rather than normalized away.

## Decision

`benchmarks/thinfilm_reference.py` is a repository-only NumPy reference. It
does not import `photon`. Only `benchmarks/benchmark_thinfilm.py` imports both
the reference and the production API.

For `L` finite layers, the reference solves `2L + 2` complex boundary equations
for the reflected tangential electric amplitude `r`, the transmitted tangential
electric amplitude `t`, and forward/backward waves per film. The incoming
tangential amplitude is one and there is no incoming substrate wave. Tangential
electric and admittance-scaled magnetic fields are matched at every interface.

The local forward coordinate uses time dependence `exp(-i*omega*t)` and
`exp(+i*k_z*z)` for forward waves (`k_z = 2*pi*n*cos(theta)/wavelength`);
backward waves use `exp(-i*k_z*z)`. The real positive admittance is
`Y = n*cos(theta)` for s and `Y = n/cos(theta)` for p. Power fractions come
directly from `R = |r|^2` and `T = (Y_substrate/Y_incident)*|t|^2`; T is never
`1 - R`, and residuals are never normalized.

The reference rejects nonpropagating inputs, nonfinite values, condition
numbers above `1e12`, linear residuals above `1e-12`, and solve failures. Such
cases are reported explicitly and are not counted as agreement.

The comparison runner fixes the axes before execution: incident index `1.0`,
substrate index `1.5`, wavelengths `[450, 500, 550, 600, 650]` nm, angles
`[0, 15, 30, 45, 60, 75]` degrees, and both s and p. It crosses them with the
ordered stacks bare, zero-thickness, quarter-wave, A/B, B/A, A/A/B, AB
repeated four times, and a 100 nm synthetic index-table film. Stack 8 uses the
actual indexed-sweep API for production values and explicit reference indices
`[1.50, 1.48, 1.46, 1.45, 1.44]` at the five wavelengths.

The runner emits deterministic JSON with environment versions, case
definitions and case IDs, attempted/completed/failed counts, maximum absolute
R and T differences with worst inputs, maximum conservation residual per
solver, and explicit failures. All 480 cases and absolute power/conservation
errors at most `1e-9` are required. Missing, nonfinite, unresolved, or failing
cases exit nonzero. Analytical controls and zero-degree normal-incidence
controls are reported separately and are not part of the 480.

## Consequences

The benchmark provides a second numerical method and quantifies agreement. It
does not change production equations, add a runtime dependency, establish
experimental validation, cover absorption/evanescent/TIR, or claim a `tmm`
comparison. The reference and harness are repository-only and are not part of
the installed wheel.
