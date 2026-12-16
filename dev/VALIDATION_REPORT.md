# Local validation

The initial source snapshot was tested on Windows with CPython 3.14.6 on 2026-12-16. The local suite passed 652 tests with 94.44% coverage. Ruff lint and format checks and mypy passed.

The 480-case numerical comparison passed, along with 5 analytical controls and 40 normal-incidence checks. Run python -m benchmarks.benchmark_thinfilm from the repository root. Both methods share physical assumptions. Experimental validation remains open.

See [CI runs](https://github.com/yermukhamed0777/photon/actions) for other environments.
