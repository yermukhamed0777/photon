# Dependencies and Licensing

## Runtime dependencies

| Dependency | Role | License |
|---|---|---|
| NumPy | Validated arrays, interpolation, spectral arithmetic, thin-film matrices | BSD-3-Clause |

NumPy is the only runtime dependency. The narrow thin-film model uses NumPy for
its characteristic-matrix arithmetic. No SciPy, `tmm`, other optical library,
web framework, AI provider SDK, or database is required at runtime.

## Optional benchmark extra

| Dependency | Role | License |
|---|---|---|
| `tmm` | Optional external thin-film numerical cross-check | MIT |

`tmm` is installed only through `photon[benchmark]`. It is not imported by the
Photon runtime package, is not required by the default `dev` extra, and is
not a production solver. The comparison is documented in ADR 0017.

## Development dependencies

These are installed only through the `dev` extra and are not runtime
dependencies:

| Tool | Role | Declared license (upstream) |
|---|---|---|
| pytest | Test runner | MIT |
| pytest-cov | Coverage integration | MIT |
| coverage | Coverage measurement | Apache-2.0 |
| Ruff | Lint and formatting | MIT |
| mypy | Static type checking | MIT |
| build | Package build front end | MIT |
| setuptools | Build backend | MIT |

Transitive development dependencies (for example `typing_extensions`, `pathspec`,
`packaging`, and `pluggy`) are resolved by the installer and can be inspected
with `python -m pip list`. They are not imported by the Photon runtime package.
License statements here are summaries for engineering review, not legal advice;
confirm exact license texts and obligations before release.

## Project content and data

- All Phase 0 source code was authored for this project and is MIT-licensed.
- The optical stack JSON examples and the LCD coefficients are synthetic values
  authored for demonstration and regression tests. They are not copied from a
  proprietary dataset or from an unidentified source.
- No third-party datasets are bundled. Material records shown in documentation
  are synthetic examples.
- The project does not currently include external optical-constant datasets,
  measured display data, or research data belonging to the owner.
- Dataset licensing is distinct from code licensing. If external data or
  established libraries are added later, their licenses and attribution
  requirements must be reviewed separately.

## Names and publication

The package name `photon` is provisional. The GitHub repository
[yermukhamed0777/photon](https://github.com/yermukhamed0777/photon) is public.
PyPI already has an unrelated `photon` package (version 1.1.9, an OSINT
crawler). This project has no PyPI release. Trademark availability has not
been independently verified.
