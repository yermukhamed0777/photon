# Photon

Photon is an open-source computational optics and display engineering library.
It is intended for learning, reproducible numerical experiments, and building
more capable optical models over time.

**Status:** Phase 0 development foundation (`0.1.0.dev0`) plus an in-progress
Phase 1 thin-film, oblique s/p, and indexed-material increments. This is not a production display
design tool and has not been experimentally validated.

## What Phase 0 provides

- An immutable optical-layer model with explicit units, optional reflectance,
  absorptance, thickness, spectral data, material references, provenance, and
  assumptions.
- An ordered optical stack with add/remove/replace operations, cumulative
  transmission, and two-stack comparison.
- A single-pass scalar transmission model:

  ```text
  T_total = product(T_i)
  ```

- An illustrative nine-layer LCD reference stack and an external-filter
  comparison.
- A separate, explicitly simplified equal-luminance drive-power relationship.
- Validated spectral transmittance data with piecewise-linear interpolation,
  no default extrapolation, and spectral multiplication over a shared range.
- A lightweight material-property schema and in-memory registry that keep
  measured, published, synthetic, estimated, and unknown values distinct.
- Versioned JSON interchange, a working CLI, examples, and tests.

Photon is a library first. The CLI is a thin interface to the same Python API.
There is no web application in this phase.

Narrow coherent thin-film increments are described below. They are separate
from the Phase 0 scalar stack and energy relationship and do not complete the
full Phase 1 roadmap.

## Scientific scope and limitations

The Phase 0 scalar model multiplies passive layer transmittances. It does
**not** model coherent thin-film interference, multiple reflections,
polarization transformations, light recycling, or spatial scattering. Spectral
data can be stored and manipulated separately, but the scalar stack product
does not use it automatically.

A separate, narrow `thinfilm_interference` model provides coherent
normal-incidence calculations for real, lossless, nonmagnetic dielectric
layers. It is not used by the scalar stack or energy relationship and does not
include absorption, oblique incidence, polarization, or complex indices.

A separate `thinfilm_oblique` function adds propagating s and p scalar channels
at an angle from the surface normal. It is confined to real, lossless,
nonmagnetic layers; it excludes absorption, evanescent waves, total internal
reflection, and polarization algebra.

The LCD coefficients are illustrative synthetic assumptions. They are not
universal industry values and were not measured for this project. A passing
mathematical regression test does not establish experimental validity.

Adding a passive filter lowers transmission in this model. The energy module
asks how much **optical drive power** would be needed to maintain the baseline
luminance under a linear assumption. It does not claim that a filter reduces
total device electrical power.

See [docs/assumptions.md](docs/assumptions.md) and
[docs/mathematical_models.md](docs/mathematical_models.md).

## Installation

Python 3.10 or newer is required. In the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -e ".[dev]"
```

On other systems, activate the virtual environment with the usual shell
command. The development extra installs the tests, coverage, lint, type-check,
and build tools.

## Python quick start

```python
from photon import OpticalLayer, OpticalStack

stack = OpticalStack(
    layers=[
        OpticalLayer(name="Rear polarizer", transmittance=0.42),
        OpticalLayer(name="Color filter", transmittance=0.33),
    ]
)

result = stack.calculate_transmission()
print(result.total_transmittance)
print(result.model)
```

`calculate_transmission()` returns a `TransmissionResult` with the total, a
per-layer cumulative stage list, the model identifier
`single_pass_scalar`, and the model assumptions. An empty stack has total
transmission 1.0.

## CLI quick start

The repository includes two versioned example files:

```powershell
python -m photon validate .\data\examples\lcd_reference.json
python -m photon simulate .\data\examples\lcd_reference.json
python -m photon compare .\data\examples\lcd_reference.json .\data\examples\lcd_external_filter.json
```

The installed `photon` console script exposes the same commands. Results are
JSON. Invalid input exits with code 2 and emits a JSON error object. The
`validate` command checks schema, required fields, units, layer ordering,
duplicate identifiers, optical ranges, conservation, and dataset validity. It
does not run an optical simulation.

### Bounded thin-film sweep

The additive sweep command evaluates one ordered lossless thin-film stack at
explicit wavelengths and angles:

```powershell
python -m photon sweep --wavelength-nm 450 550 650 --angle-deg 0 45 60 --polarization both --n-incident 1 --n-substrate 1.5 --layer 1.33 70 --layer 1.80 110
```

That command returns 18 rows in wavelength-outer, angle-next, s-then-p order,
with one constant set of indices and thicknesses. It accepts at most 256 layers
and 4096 rows, preserves ordered duplicates, and rejects invalid data, unordered
layers, unsupported angles, and nonpropagating cases with exit code 2, empty
stdout, and the normal JSON error envelope. It writes no files and produces no
partial table on failure. The JSON result includes the model name, units,
assumptions, ordered inputs, row count, and per-row reflectance/transmittance.
It is a simulation-only comparison with no photometric or electrical claim. See
[ADR 0007](docs/decisions/0007-bounded-thinfilm-sweep.md).

### Versioned indexed-sweep experiment

The `sweep-indexed` command runs a self-contained `photon.indexed_sweep` JSON
definition without writing Python:

```powershell
python -m photon sweep-indexed examples/fixtures/indexed_sweep.json
```

The fixture uses the same synthetic table and parameters as the Python example:
five wavelengths, two angles, both channels, and one 100 nm film, giving 20
rows. The command emits the existing indexed-result model, resolved film
indices, interpolation flags, units, assumptions, and simulation basis in the
normal `photon.cli_result` envelope. Invalid files or data, including an
out-of-range wavelength, exit 2 with empty stdout and one `photon.cli_error` on
stderr; no partial rows are emitted. The input format preserves table knots,
uncertainties, and provenance even when some knots are unused, and rejects
unknown/duplicate fields, invalid types, non-finite or oversized numbers, and
files over 16 MiB. Provenance strings must be valid Unicode; unpaired surrogates
are rejected, while valid emoji, combining marks, and multilingual text round
trip unchanged. See [ADR 0009](docs/decisions/0009-indexed-sweep-input-and-cli.md).

## Independent thin-film agreement benchmark

`benchmarks/thinfilm_reference.py` is a repository-only reference that solves
the simultaneous tangential-field boundary conditions with a complex linear
system; it does not import the production solver. It documents the
`2L+2` unknowns, forward-phase convention, and admittance flux conversion in
[ADR 0010](docs/decisions/0010-independent-thinfilm-benchmark.md).

From `photon/`, run the fixed 480-case report with the workspace interpreter:

```powershell
& .\.venv\Scripts\python.exe -B -m benchmarks.benchmark_thinfilm
```

The report requires all 480 cases and absolute power/conservation differences
at most `1e-9`; a wrong transmittance is not hidden even when reflectance
matches. Analytical and zero-degree normal-incidence controls are reported
separately. This is numerical cross-checking, not experimental validation or a
`tmm` comparison.

## LCD reference benchmark

The preset in `photon.displays.presets` contains these illustrative layers:

| Layer or optical stage | Scalar transmittance |
|---|---:|
| LED coupling | 0.80 |
| Light guide plate | 0.90 |
| Diffuser | 0.95 |
| Brightness enhancement film | 0.90 |
| Rear polarizer | 0.42 |
| Liquid crystal cell | 0.90 |
| Color filter | 0.33 |
| Front polarizer | 0.95 |
| Cover glass and AR layer | 0.98 |

The binary64 product is `0.07149143786400002`, which agrees with the decimal
reference `0.071491437864` within floating-point rounding. Adding an external
filter with transmittance 0.80 gives
`0.057193150291200014`, and the equal-luminance drive-power ratio is 1.25 under
the stated assumptions.

```python
from photon import (
    equal_luminance_power_ratio,
    lcd_reference_stack,
    lcd_reference_stack_with_external_filter,
)

baseline_stack = lcd_reference_stack()
filtered_stack = lcd_reference_stack_with_external_filter(0.80)
baseline = baseline_stack.calculate_transmission().total_transmittance
modified = filtered_stack.calculate_transmission().total_transmittance
power = equal_luminance_power_ratio(baseline, modified)

print(power.power_ratio)  # 1.25
print(power.relative_change)  # 0.25
```

## Spectral data

```python
from photon import SpectralTransmission

filter_spectrum = SpectralTransmission(
    wavelengths_nm=[400, 450, 500, 550],
    transmittance=[0.05, 0.10, 0.35, 0.80],
)

print(filter_spectrum.value_at(475))  # linear interpolation
print(filter_spectrum.value_at(650, out_of_range="nan"))
```

Wavelengths are in nanometres. They must be finite, positive, strictly
increasing, and at least two samples are required. Duplicate wavelengths,
non-finite values, and transmittance outside `[0, 1]` are rejected.
Out-of-range interpolation raises by default. Passing `out_of_range="nan"`
returns NaN without extrapolating. Two spectra can be multiplied over their
overlap; grids are merged at their breakpoints and the product is sampled
there, as documented in the mathematical notes.

## Material provenance

```python
from photon import MaterialProperty, MaterialRecord, MaterialRegistry, ValueBasis

record = MaterialRecord(
    material_id="synthetic-demo-001",
    name="Synthetic demonstration material",
    properties=(
        MaterialProperty(
            name="refractive_index",
            value=1.50,
            unit="1",
            basis=ValueBasis.SYNTHETIC,
            source_ids=("photon-synthetic-fixture-v1",),
            wavelength_range_nm=(400, 700),
        ),
        MaterialProperty(
            name="yield_strength",
            basis=ValueBasis.UNKNOWN,
            unit="MPa",
        ),
    ),
)

registry = MaterialRegistry([record])
print(registry.get("synthetic-demo-001"))
```

The example is synthetic and is not a material recommendation. Unknown
properties carry no numeric value.

## JSON format

The top-level format includes an explicit schema version, object kind, units,
and the ordered stack:

```json
{
  "schema_version": "1.0",
  "kind": "photon.optical_stack",
  "units": {
    "wavelength": "nm",
    "transmittance": "1",
    "reflectance": "1",
    "absorptance": "1",
    "thickness": "explicit per layer"
  },
  "stack": {
    "name": "Example",
    "description": null,
    "assumptions": [],
    "layers": []
  }
}
```

Each layer requires `id`, `name`, `kind`, `transmittance`, and a provenance
object. Optional fields include reflectance, absorptance, thickness with
explicit unit, spectral transmittance, material reference, and assumptions.
Unknown fields are rejected. `load_stack_file`, `stack_from_dict`,
`stack_from_json`, and the stack methods provide the same validation as the
CLI.

## Thin-film interference model (Phase 1 increment)

`photon.optics.thinfilm_interference` is a narrow coherent model for
normal-incidence, lossless, nonmagnetic dielectric stacks with real positive
refractive indices. It is not integrated into the Phase 0 scalar stack, JSON
schema, or energy models.

```python
import math
from photon.optics import thinfilm_interference

wavelength_nm = 550.0
n_glass = 1.5
n_film = math.sqrt(n_glass)
thickness_nm = wavelength_nm / (4.0 * n_film)

R, T = thinfilm_interference(
    wavelength_nm,
    [(n_film, thickness_nm)],
    n_incident=1.0,
    n_substrate=n_glass,
)
print(R, T)  # near 0 and 1 for this ideal quarter-wave design
```

Input contract:

- `wavelength_nm` is a finite, positive wavelength in nanometres.
- `layers` is an ordered iterable of `(n, d)` pairs from the incident medium
  to the substrate. The caller is responsible for the iteration order; unordered
  `set` and `frozenset` containers are rejected and never sorted or inferred.
  Duplicate layers are retained. Each pair must be a two-element sequence such
  as a tuple or list. `n` is a finite, real, positive refractive index and `d`
  is a finite, nonnegative thickness in nanometres. Generators are consumed
  once; an empty ordered iterable means a bare interface.
- `n_incident` and `n_substrate` are finite, positive real indices for
  semi-infinite media; the defaults are `1.0`.
- The return value is `(R, T)`, the reflected and transmitted power fractions.
  Both powers are computed from matrix amplitudes and checked for bounds and
  lossless conservation `R + T = 1` within an absolute tolerance of `1e-9`.

Invalid inputs, malformed pairs, and calculations that leave the supported
numerical range raise `OpticalValidationError`. The model does not cover
absorption, complex indices, oblique incidence, polarization, or a material
database. See [ADR 0005](docs/decisions/0005-thin-film-model.md) for the
equations and boundary convention.

The demo evaluates one fixed quarter-wave film thickness at several
wavelengths:

```powershell
python examples/anti_reflection.py
python examples/anti_reflection.py --output new_results.csv
```

The default run prints a table and writes no file. `--output` requests CSV
output and refuses to overwrite an existing path. The same film thickness is
evaluated at 450, 500, 550, 600, and 650 nm: reflection is minimal near the
550 nm design point and rises away from it. This is not a broadband
anti-reflection design or experimental validation.

### Oblique-incidence s/p model

`photon.optics.thinfilm_oblique` is a separate propagating-wave model for s and
p polarization. It leaves the normal-incidence function unchanged:

```python
import math
from photon.optics import thinfilm_oblique

n_glass = 1.5
n_film = math.sqrt(n_glass)
thickness_nm = 550.0 / (4.0 * n_film)

R_s, T_s = thinfilm_oblique(
    550.0,
    [(n_film, thickness_nm)],
    angle_deg=45.0,
    polarization="s",
    n_incident=1.0,
    n_substrate=n_glass,
)
print(R_s, T_s)
```

`angle_deg` is measured from the incident surface normal and must be finite in
`[0, 90)`. `polarization` must be exactly `"s"` or `"p"`. Layers must be an
ordered iterable of lossless, real, positive-index `(n, d)` pairs; unordered
containers are rejected, zero-thickness films are identity after input
validation, and duplicate layers are retained. A conservative
`cosine squared <= 1e-12` guard rejects critical, near-critical,
nonpropagating, and near-grazing cases in the incident medium, active films,
and substrate. Transmitted power is computed from the amplitude and the
exit-to-entry admittance ratio, not by subtracting reflectance from one.

The model excludes absorption, complex indices, evanescent waves, total
internal reflection, Jones/Mueller matrices, photometry, and scalar-stack or
energy integration. See [ADR 0006](docs/decisions/0006-oblique-incidence.md) for
the equations and numerical policy.

Run the synthetic angular comparison:

```powershell
python examples/angular_reflectance.py
```

It prints bare and fixed quarter-wave-coated s/p power fractions at 0, 30, 45,
the bare-interface Brewster angle, and 60 degrees. The inputs are synthetic, the
default run writes no file, and the example reports the bare-versus-coated p
reflectance difference at Brewster incidence. It is not an experimental
validation.

### Wavelength-dependent index tables

`RefractiveIndexTable` stores ordered wavelength samples, dimensionless real
indices, provenance, and optional per-sample absolute uncertainties. It requires
a non-unknown basis and source IDs, at least two samples, strictly increasing
positive wavelengths, and finite positive indices. `value_at(wavelength_nm)`
returns exact knots or linear interpolation strictly inside the range and
identifies whether the result was interpolated; requests outside the range
raise instead of clipping or extrapolating. Missing uncertainty remains `None`
and is not converted to zero.

`sweep_indexed_thinfilm` resolves constant or tabulated film indices at every
requested wavelength, preflights all tables, shares the resolution across angle
rows, and delegates to the existing lossless propagating s/p solver. Its result
records resolved indices, interpolation indicators, table provenance, units,
and assumptions separately from the constant-index sweep result. Supplying a
real index alone does not model absorption; extinction would require a separate
complex-index model. No CLI or JSON schema was added for this helper.

Run the synthetic table-versus-constant comparison:

```powershell
python examples/index_table_sweep.py
```

It prints 20 paired rows for a 100 nm film between `n=1.0` and `n=1.5` at 450,
500, 550, 600, and 650 nm, 0 and 45 degrees, both channels, with delta R defined
as table minus constant. All four 550 nm differences are zero here and the
largest off-center difference is `0.0176228`. The table is a synthetic local
definition, not measured data or a material recommendation. `tmm` is not
installed in the local environment, so no external solver comparison is claimed.
See [ADR 0008](docs/decisions/0008-indexed-material-sweep.md).

## Repository layout

```text
photon/
  src/photon/          # library and CLI
  tests/               # unit, integration, regression
  examples/            # runnable Python examples
  data/examples/       # versioned example stacks
  docs/                # architecture, equations, assumptions, roadmap, ADRs
  benchmarks/          # local timing and thin-film agreement harnesses
  dev/                 # validation summary
```

## Development checks

```powershell
python -m pytest
python -m ruff check .
python -m ruff format --check .
python -m mypy src
python -m build
```

See the [local validation summary](dev/VALIDATION_REPORT.md) and [GitHub Actions runs](https://github.com/yermukhamed0777/photon/actions).

## Contributing, security, and conduct

- [CONTRIBUTING.md](CONTRIBUTING.md)
- [SECURITY.md](SECURITY.md)
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)
- [CHANGELOG.md](CHANGELOG.md)
- [docs/dependencies.md](docs/dependencies.md)

## License

The source code is distributed under the [MIT License](LICENSE). Dataset and third-party content licensing is separate.

## AI-assisted development

This foundation was written with AI assistance under human supervision. Model
outputs are not treated as evidence. All numerical claims are supported by
executable tests and documented assumptions; physical validation remains
outstanding.
