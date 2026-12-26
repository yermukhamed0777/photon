# Photon

Photon is an open-source computational optics and display engineering library.
It is intended for learning, reproducible numerical experiments, and building
more capable optical models over time.

**Status:** Phase 0 development foundation (`0.1.0.dev0`) plus an in-progress
Phase 1 thin-film, oblique s/p, indexed-material, and absorbing-film
increments. This is not a production display design tool and has not been
experimentally validated.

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

A separate `thinfilm_absorbing` function adds normal-incidence coherent
calculations for films with an explicit complex index `n + ik` or an explicit
`(n, k)` pair. Real-index tables are not upgraded into absorption. The
lossless solvers keep their real-index contracts. This absorbing model is
not experimental validation and ships no published `n/k` data.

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
and build tools. The optional `benchmark` extra installs `tmm` for the
external thin-film numerical cross-check:

```powershell
.\.venv\Scripts\python -m pip install -e ".[dev,benchmark]"
```

## Fresh-checkout quick starts

With the environment from Installation active, these two commands run from a
fresh checkout after installing the package.

### Scalar stack check

```powershell
python -m photon simulate .\data\examples\lcd_reference.json
```

### Joint thin-film grid

```powershell
python -m photon rank-grid examples\fixtures\two_film_grid.json --layer-a 0 --offset-a-nm 0 30 60 --layer-b 1 --offset-b-nm 0 30 60 --objective mean-r
```

The first prints the illustrative scalar stack transmittance; the second
returns nine 12-sample thin-film candidates and selects ordinal 4 at
100/140 nm.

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
separately. This is numerical cross-checking, not experimental validation.

## External `tmm` numerical cross-check

An optional repository-only comparison against the established `tmm` package
is available after installing the `benchmark` extra. It is not a runtime
dependency and is not a CLI command.

```powershell
.\.venv\Scripts\python -m pip install -e ".[benchmark]"
& .\.venv\Scripts\python.exe -B -m benchmarks.tmm_comparison
```

The fixed lossless real-index matrix covers normal incidence, oblique s and p,
a quarter-wave coating and quarter-wave stack, and the existing 18-row
`sweep_thinfilm` acceptance case. Reflectance and transmittance are compared
independently with an absolute tolerance of `1e-12`. Tests that need `tmm`
skip cleanly when the extra is not installed. This is a numerical cross-check,
not experimental validation. See
[ADR 0017](docs/decisions/0017-external-tmm-comparison.md).

## One-film thickness sensitivity

For an existing indexed-sweep JSON file, compare one layer's ordered thickness
offsets against the nominal stack while keeping every other input fixed:

```powershell
python -m photon sensitivity examples/fixtures/indexed_sweep.json --layer-index 0 --offset-nm -5 0 5
```

The example reports 20 nominal rows and 60 comparison rows at thicknesses 95,
100, and 105 nm, with zero-offset differences of zero and signed
perturbed-minus-nominal R/T changes. Up to 64 offsets are consumed and the
study is preflighted at no more than 4096 evaluated rows including the nominal
sweep. This is a deterministic sensitivity study of the existing model, not a
yield, tolerance, device-power, or experimental claim. See
[ADR 0011](docs/decisions/0011-one-film-thickness-sensitivity.md).

## Ranking explicit thickness offsets

Score and rank only a finite list of offsets you supply, reusing the
sensitivity preflight and rows without another solver call:

```powershell
python -m photon rank-thickness examples/fixtures/indexed_sweep.json --layer-index 0 --offset-nm -10 -5 0 5 10 --objective mean-r
```

The fixture reports five candidates of 20 samples each. The `mean-r` means in
input order are `0.0372748506989135`, `0.0370268941782299`,
`0.0368619408795022`, `0.0367826163918785`, and `0.0367895423632782`, selecting
ordinal 3 (105 nm) uniquely. With `--objective max-r`, all five candidates are
within `1e-12` of `0.0920133630455244`; all five are returned as tied and
ordinal 0 (90 nm) is selected. That tie is a property of this synthetic fixture:
at 450 nm the film index equals the substrate index (1.5), so the worst-case
reflection is independent of film thickness. Do not read 90 nm as uniquely
superior.

Each candidate reports ordinal, offset, absolute thickness, sample count,
equal-weight arithmetic mean and maximum reflectance (`math.fsum`), the first
worst-case sample, and both changes relative to the separately reported nominal
scores. Offsets are grouped by input ordinal, so repeated offsets keep their
identity. Ties are all candidates within `1e-12` absolute of the single global
minimum, and the earliest supplied ordinal is selected. Scores in JSON are
exact, unrounded binary64 values. This is a sampled grid with equal weight per
requested wavelength/angle/channel row: no spectral weighting or illumination
distribution is assumed, and the result makes no claim of a continuous optimum,
manufacturing yield, measured benefit, or electrical savings. See
[ADR 0012](docs/decisions/0012-rank-explicit-thickness-offsets.md).

## Scenario ranking across sampled deviations

Rank a finite candidate list across explicitly supplied thickness deviations
using the existing ranking/sensitivity computation:

```powershell
python -m photon rank-scenarios examples/fixtures/indexed_sweep.json --layer-index 0 --candidate-nm 0 5 10 --deviation-nm 0 5 10
```

The fixture evaluates nine candidate/deviation pairs with 20 optical samples
each plus 20 baseline rows. The nominal (zero-deviation) winner is ordinal 1
at 105 nm; the worst-case winner is ordinal 0 at 100 nm. The three candidate
worst-case mean reflectances are approximately `0.0368619408795022`,
`0.0368813469095581`, and `0.037054727505380455`. Up to 64 pairs and 4096
evaluated rows including the baseline are allowed, with an explicit zero
deviation required. This covers only the supplied scenarios and sampled optical
grid; it does not infer an error distribution, manufacturing yield, continuous
optimum, measured performance, or electrical savings. See
[ADR 0013](docs/decisions/0013-sampled-thickness-scenarios.md).

## Joint two-film thickness grid

Compare two distinct films jointly over an explicit Cartesian offset grid:

```powershell
python -m photon rank-grid examples/fixtures/two_film_grid.json --layer-a 0 --offset-a-nm 0 30 60 --layer-b 1 --offset-b-nm 0 30 60 --objective mean-r
```

The synthetic fixture has 3 wavelengths, 2 angles, and both polarizations, so
each candidate has 12 samples. The 9 joint candidates are ordered first-axis
major with the second axis varying fastest; both `mean-r` and `max-r` select
ordinal 4 at 100 nm and 140 nm. The `(70, 110)`, `(100, 140)`, and `(130, 170)`
nm mean/max R anchors are `(0.029704901477740183, 0.1264845764048949)`,
`(0.005916491275181828, 0.022694546811241185)`, and
`(0.01554382228122316, 0.05591679032183687)`. Both films are changed on the same
stack before solving; independent one-film changes are not added. The grid is
limited to 64 pairs and 4096 evaluated rows including the separately reported
original stack. This is only the supplied grid under the existing model
assumptions, not a continuous optimum, yield, photometric, or energy claim.
See [ADR 0014](docs/decisions/0014-joint-two-film-thickness-grid.md).

## Screening joint grids against reflectance ceilings

Filter the same jointly solved film grid against required mean and peak
reflectance ceilings in the unitless inclusive range `[0, 1]`:

```powershell
python -m photon screen-grid examples/fixtures/two_film_grid.json --layer-a 0 --offset-a-nm 0 30 60 --layer-b 1 --offset-b-nm 0 30 60 --objective mean-r --mean-r-limit 0.016 --peak-r-limit 0.04
```

This reuses one `rank-grid` calculation and does not run extra solver calls.
Candidates qualify only when both unrounded scores are less than or equal to
their ceilings; the ranking tolerance is used only to tie qualifying designs.
The example ceilings qualify ordinals 4, 5, and 7 and select ordinal 4 at
100/140 nm. Limits `(0.010, 0.03)` qualify only ordinal 4; `(0.005, 0.02)`
qualify none and exit 1 with null selection. Invalid limits exit 2 with empty
stdout. Each candidate keeps its ordinals, offsets, worst sample, both scores,
signed headroom, failed criteria, and qualification flag. The ceilings are
user-defined for the sampled grid only, not physical certification, a
continuous-band guarantee, or a power claim. See
[ADR 0015](docs/decisions/0015-reflectance-limit-grid-screening.md).

## Comparing screening on two sampling grids

Compare screening results on the original sampling axes and an explicit nested
refined wavelength/angle grid:

```powershell
python -m photon compare-sampling examples/fixtures/two_film_grid.json --layer-a 0 --offset-a-nm 0 30 60 --layer-b 1 --offset-b-nm 0 30 60 --objective mean-r --mean-r-limit 0.016 --peak-r-limit 0.04 --refined-wavelength-nm 450 475 500 525 550 575 600 625 650 --refined-angle-deg 0 15 30 45
```

The original grid has 12 rows per design and the refined grid 72. With these
ceilings the original qualifying ordinals are 4, 5, and 7; the refined grid
qualifies 4 and 5, so ordinal 7 is newly disqualified because its refined mean
exceeds the mean ceiling. Ordinal 7 changes from original mean/peak
`0.015218544057017287` / `0.030658875568697046` to refined
`0.01620062156863942` / `0.03962302527652769`. Both grids select ordinal 4 at
100/140 nm. The comparison reports per-ordinal signed deltas, newly qualifying
and newly disqualified lists, null winners when none qualify, and retains the
64-pair/work limits. Denser equal-weight sampling can change the mean by
changing which points contribute; a nested grid's sampled maximum cannot
decrease beyond numerical roundoff. This is not proof of convergence,
continuous-band performance, or certification. See
[ADR 0016](docs/decisions/0016-two-grid-sampling-comparison.md).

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

### Absorbing complex-index model

`photon.optics.thinfilm_absorbing` is a separate normal-incidence model for
films whose extinction is supplied explicitly. It does not change
`thinfilm_interference` or `thinfilm_oblique`.

```python
from photon.optics import thinfilm_absorbing

R, T, A = thinfilm_absorbing(
    550.0,
    [(1.5, 0.1, 100.0)],
    n_incident=1.0,
    n_substrate=1.5,
)
print(R, T, A)
```

Input contract:

- `wavelength_nm` is a finite, positive wavelength in nanometres.
- `layers` is an ordered iterable of `(n, k, d)` triples or complex
  `(n+ik, d)` pairs. Real `(n, d)` pairs and real-index tables are rejected.
  `n` is finite and positive, `k` is finite and nonnegative, and `d` is a
  finite nonnegative thickness in nanometres. `k = 0` is the lossless limit
  of this model; it does not change the lossless solvers.
- `n_incident` is a finite, positive real index. `n_substrate` may be real
  or complex `n+ik` with the same `(n, k)` domain.
- The return value is `(R, T, A)`. `T` is the power crossing into the
  substrate. Film absorptance `A` is computed from the Poynting flux, not as
  `1 - R - T`. Conservation `R + T + A = 1` is checked within an absolute
  tolerance of `1e-9` for this model only.

A documented synthetic slab at 550 nm with film `1.5+0.1j` and thickness
100 nm between air and glass `n = 1.5` has
`R ≈ 0.0413897889634616`, `T ≈ 0.7685174553764285`, and
`A ≈ 0.190092755660110`. A bare interface from air to substrate `1.5+0.1j`
has `R = 0.26/6.26`. These are analytical model values, not measurements.
See [ADR 0018](docs/decisions/0018-absorbing-complex-index-films.md).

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
real index alone does not model absorption. Indexed sweeps still call the
lossless solver and do not upgrade real-index tables into extinction. The
separate absorbing model requires explicit `n+ik` or `(n, k)` values. The
`sweep-indexed` command and the versioned `photon.indexed_sweep` JSON schema
expose this helper; see
[ADR 0009](docs/decisions/0009-indexed-sweep-input-and-cli.md).

Run the synthetic table-versus-constant comparison:

```powershell
python examples/index_table_sweep.py
```

It prints 20 paired rows for a 100 nm film between `n=1.0` and `n=1.5` at 450,
500, 550, 600, and 650 nm, 0 and 45 degrees, both channels, with delta R defined
as table minus constant. All four 550 nm differences are zero here and the
largest off-center difference is `0.0176228`. The table is a synthetic local
definition, not measured data or a material recommendation. The optional
`tmm` comparison in ADR 0017 covers constant real-index solvers; it does not
validate this synthetic index table and is not experimental validation.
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
