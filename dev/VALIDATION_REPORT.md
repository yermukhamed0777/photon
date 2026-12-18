# Local validation

The O–V source snapshot was tested locally on Windows with CPython 3.14.6. The
full suite passed 776 tests with 92.68% coverage. Ruff lint and format checks
and mypy passed. A local sdist/wheel build and fresh isolated-wheel installation
were verified; module CLI commands passed, including invalid-input exit 2 with
empty stdout.

The 480-case numerical comparison passed with 5 analytical and 40
normal-incidence controls; maximum R/T differences remained `1.166e-15` and
`2.109e-15`. One-film sensitivity (60 comparison rows), explicit-offset
ranking, sampled scenario ranking (nominal 105 nm versus worst-case 100 nm),
and joint two-film grid ranking (9 candidates, 12 samples; both objectives
select ordinal 4 at 100/140 nm) passed direct/reference and CLI checks. The
grid is a comparison over supplied offsets only, not a continuous optimum,
yield, photometric, or electrical-savings claim.

The public GitHub Actions workflow targets Python 3.10–3.14; it has not run
against this O–V candidate. Only Windows CPython 3.14.6 was exercised locally.
No physical validation is claimed.
