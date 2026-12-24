# ADR 0001 — Package Layout and Dependencies

- **Status:** Accepted for Phase 0
- **Date:** 2026-12-15
- **Decision owner:** Project owner (provisional foundation)

## Context

Photon needs an installable Python package that can grow from scalar arithmetic
to optics models without conflating a library with a web application. The
environment has Windows and Python 3.10+ as the declared compatibility range;
only Python 3.14.6 was locally verified during this phase.

## Alternatives considered

1. A single top-level Python file with no packaging.
2. A flat package at repository root.
3. A `src` layout with a modern `pyproject.toml`.
4. A web-first application with Python only as a backend.

## Decision

Use a `src/photon` layout, a `pyproject.toml` with setuptools, a console entry
point, and a library-first API. Use NumPy as the only runtime dependency in
Phase 0 and keep spectral operations in that dependency. Do not add SciPy, a
thin-film library, a web framework, or an AI provider dependency yet.

Development tools (pytest, pytest-cov, Ruff, mypy, build) live in a `dev`
extra. Tests and CI use the installed distribution, not relative imports from
the repository root.

## Reasoning

- A `src` layout prevents accidental imports of the source tree as if it were
  the installed package.
- NumPy already justifies its presence for validated arrays and interpolation;
  adding SciPy for Phase 0 would be unnecessary.
- A web-first architecture would invert the scientific priority and create
  maintenance work before the numerical model is stable.
- Keeping the core free of AI/provider keys preserves offline reproducibility.

## Consequences

- Editable installation is required for development.
- New heavy capabilities should be optional extras or separate packages.
- Build and CI configuration must keep the console entry point and package data
  (`py.typed`) intact.
- The version is `0.1.0.dev0`, a development pre-release, not production-ready.

## Limitations

The package name is provisional. The GitHub repository is public. PyPI already
has an unrelated `photon` package. This project has no PyPI release. Trademark
availability has not been independently verified.
