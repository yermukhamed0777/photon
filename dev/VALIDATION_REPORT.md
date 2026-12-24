# Local validation

The W–Z source candidate was replayed from the public O–V base and tested
locally on Windows with CPython 3.14.6. The full suite passed 842 tests with
92.08% statement coverage. Ruff lint and format checks (108 files) and mypy
(32 source files) passed. A local sdist/wheel build and fresh isolated-wheel
installation were verified; module help, prior commands, and the new
`screen-grid` and `compare-sampling` paths passed, including invalid-input
exit 2 with empty stdout.

The 480-case numerical comparison passed with 5 analytical and 40
normal-incidence controls; maximum R/T differences were `1.16573417585641e-15`
and `2.1094237467878e-15`. On the joint two-film fixture, `screen-grid`
qualifies ordinals 4, 5, and 7 at ceilings `(0.016, 0.04)`, only 4 at
`(0.010, 0.03)`, and none at `(0.005, 0.02)` with exit 1 and null selection.
`compare-sampling` changes 12 to 72 rows per design, qualifies `4,5,7` to
`4,5`, retains winner 4 at 100/140 nm, and disqualifies ordinal 7 by mean:
`0.015218544057017287` to `0.01620062156863942`. Ceilings apply to the sampled
grid with exact `<=` eligibility; `1e-12` is only the qualifying tie rule.
Huge positive/negative integer ceilings raise `OpticalValidationError` before
ranking. Denser sampling can change the mean by changing contributing points;
a nested grid's sampled maximum cannot decrease beyond numerical roundoff.
This is not convergence, continuous-band, certification, yield, photometric,
or electrical-savings proof.

The public GitHub Actions workflow targets Python 3.10–3.14. CI on `main` at
`b8d48521912fa560f6b3157853b1ced0c54513ce` ran and passed for Python
3.10–3.14 and the wheel job:
https://github.com/yermukhamed0777/photon/actions/runs/50453107758.
The Python 3.12 job recorded 842 passed tests and 92.08% coverage. The local
replay above used Windows CPython 3.14.6. That W–Z replay did not include an
external `tmm` comparison. No physical validation is claimed.

A later increment adds an optional `[benchmark]` extra. On Linux CPython
3.12.3 with `tmm` 0.2.0, the fixed 60-case lossless real-index matrix in
ADR 0017 agreed with Photon within `1e-12` absolute on both R and T. Maximum
absolute differences were `3.3306690738754696e-16` for reflectance and
`1.1102230246251565e-15` for transmittance. This is a numerical cross-check,
not experimental validation.
