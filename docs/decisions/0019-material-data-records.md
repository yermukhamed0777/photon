# ADR 0019 — Immutable optical-material data records

**Status:** accepted for the bounded Phase 1 increment PHO-023
**Date:** 2026-12-21

## Context

Photon 0.1.0.dev0 already has a shared `Provenance` value object (basis, source
IDs, conditions, notes) and immutable `RefractiveIndexTable` records with
linear interpolation, per-sample uncertainty metadata, and explicit rejection
of extrapolation. Phase 1 needs a higher-level material record that carries a
wavelength-dependent real index together with identity, version, explicit
wavelength units, valid ranges, measurement conditions, temperature, source
URL/DOI and classification, without inventing optical constants or adding
absorption physics.

## Decision

Introduce `photon.materials.OpticalMaterial`, a frozen dataclass wrapping a
`RefractiveIndexTable` plus:

- `material_id` and `version_id` (non-empty strings);
- explicit `wavelength_unit` (`nm` or `um`), with canonical storage in nm;
- `classification` restricted to `measured`, `published` or `synthetic`
  (unknown and estimated numeric tables are rejected);
- non-empty `source_ids`, optional `source_url` (`https://` prefix) and `doi`
  (`10.` prefix);
- optional `temperature_k` (strictly positive) and frozen string mappings for
  `conditions` and `uncertainty_metadata`;
- optional per-sample absolute uncertainties retained from the table.

`index_at(wavelength, unit=None)` converts the declared unit to nm and calls
the existing table; exact samples and interpolated values are distinguished by
`RefractiveIndexValue`. Requests outside the inclusive range raise
`SpectralRangeError`; no extrapolation is performed. All validation errors are
`MaterialValidationError`, and records/mappings are immutable.

A strict versioned JSON contract (`photon.io.material_record`, schema `1.0`,
kind `photon.optical_material`) provides `material_from_dict`,
`material_from_json`, `material_to_dict`, `material_to_json`,
`load_material_file` and `save_material_file`. It rejects duplicate JSON keys,
unknown/missing fields, non-finite numbers, non-increasing wavelengths,
mismatched uncertainty lengths, unsupported units and unsupported schema/kind.
A 16 MiB pre-read file bound is enforced.

The CLI adds `material-inspect FILE [--wavelength VALUE] [--unit UNIT]` and
`material-validate FILE`, reusing the existing CLI JSON envelopes and exit
codes (0 success, 2 invalid input). No physics is duplicated in the CLI.

## Reuse and boundaries

The record reuses `RefractiveIndexTable`, `Provenance`, `ValueBasis` and shared
validation helpers instead of creating a second interpolation or provenance
implementation. It supports only real, positive, lossless refractive indices;
no absorption (`k`), dispersion model, complex index or experimental claim is
introduced. Synthetic test fixtures are labelled synthetic and are not
presented as measured constants. Existing stack JSON and simulation behavior
are unchanged.

## Consequences

- Material data can now be imported, validated and inspected deterministically
  with provenance visible in every record.
- Downstream models may opt into these records later; no existing model is
  automatically switched to material-record data.
- Unsupported extrapolation stays an explicit error, preserving the Phase 0
  rule.
