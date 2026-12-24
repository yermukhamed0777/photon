# Contributing to Photon

Thank you for considering a contribution. Phase 0 is a foundation, so clear
limitations and reproducible behavior matter more than the number of features.

## Ground rules

- Be respectful and technically honest. Follow the
  [Code of Conduct](CODE_OF_CONDUCT.md).
- Do not invent measurements, citations, optical constants, or benchmark
  results.
- Do not describe a synthetic example as measured data.
- Do not claim experimental validation from unit tests.
- Report security issues privately as described in [SECURITY.md](SECURITY.md).

## Development setup

Python 3.10 or newer is required. Local validation used Windows CPython 3.14.6.
GitHub Actions on `main` has run and passed for Python 3.10–3.14
([CI run 50453107758](https://github.com/yermukhamed0777/photon/actions/runs/50453107758)).

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -e ".[dev]"
```

To run the optional external `tmm` comparison, install the benchmark extra as
well: `python -m pip install -e ".[dev,benchmark]"`. Default test runs skip
that comparison when `tmm` is absent.

## Before changing code

1. Describe the behavior you expect and how it will be checked.
2. Look for an existing interface that solves the problem before adding a new
   abstraction.
3. For a scientific model, record the equation, domain, assumptions, units, and
   a hand-checkable example.
4. For a provenance or JSON change, consider schema compatibility and update
   the format documentation.
5. Do not silently repair invalid data. Raise a clear error or leave a missing
   value missing.

## Required checks

```powershell
python -m pytest
python -m ruff check .
python -m ruff format --check .
python -m mypy src
python -m build
```

Add regression tests for corrected defects. Keep model-verification claims
separate from physical-validation claims. Do not lower the coverage threshold
to make a change pass; add meaningful tests or explain the uncovered code.

## Scientific contributions

- State whether a value is measured, published, synthetic, estimated, or
  unknown.
- Include source identifiers, applicable conditions, wavelength range, and
  uncertainty when available. Never fabricate missing bibliography data.
- Keep units explicit. Use the documented unit conventions.
- Preserve model assumptions in the result or documentation, not only in a
  private comment.
- Consider numerical tolerance, floating-point behavior, and input validation.
- Avoid medical, energy-saving, or performance claims not supported by the
  model and evidence.

## JSON and compatibility

- The current schema version is `1.0`.
- Adding a required field, changing units, or changing the meaning of a field
  requires a schema-version decision and migration notes.
- Unknown fields are intentionally rejected. Do not silently ignore typos.
- Update the example files only when their content is generated or verified by
  the same code path.

## Pull requests and AI assistance

Keep changes focused. Explain what was run, what passed, and what remains
unverified. Disclose material AI assistance and confirm that a human reviewed
its output. Do not include credentials, confidential research, or third-party
data without a compatible license.

Maintainers decide when a contribution is ready to merge or release.
