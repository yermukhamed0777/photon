# ADR 0003 — JSON Schema and Units

- **Status:** Accepted for Phase 0
- **Date:** 2026-12-15

## Context

Photon stacks must be exchangeable with future visualization tools and readable
without the Python package. Wavelength, thickness, and optical fractions need
unambiguous units. Invalid or typo-laden input should fail clearly.

## Alternatives considered

1. YAML or TOML for compact hand editing.
2. A bare list of layers without version or units.
3. Versioned JSON with explicit units and strict field validation.
4. A Python-only pickle or custom binary format.

## Decision

Use JSON with:

- `schema_version: "1.0"`;
- `kind: "photon.optical_stack"`;
- an explicit top-level `units` object;
- ordered layers under `stack.layers`;
- required per-layer identifiers, names, kinds, transmittances, and provenance;
- thickness as an object with a value and an explicit unit;
- spectral wavelengths in nanometres;
- strict unknown-field rejection and duplicate-key rejection.

The current unit declarations are `wavelength: "nm"`, dimensionless fractions
as `"1"`, and `thickness: "explicit per layer"`, with allowed units limited to
`nm`, `um`, `mm`, `cm`, and `m`.

## Reasoning

- JSON is portable, widely supported, and has a safe parser in the Python
  standard library.
- Explicit units avoid the error class where a bare number is interpreted as
  millimetres instead of micrometres.
- A version field allows a future migration rather than silent reinterpretation.
- Strict field checking catches typos early. New fields require a schema
  decision.
- Pickle and other code-executing serialization are unsuitable for untrusted
  data.

## Consequences

- Adding a field requires updating the parser, schema documentation, and tests.
- Users must write or generate a few extra metadata fields. The examples
  demonstrate the format.
- Empty optional fields are omitted in serialized layer output; `null` is
  accepted on input for optional fields where documented.
- NaN and Infinity tokens are rejected even though Python's default JSON parser
  accepts them. Float literals such as `1e999`, which would otherwise become
  infinity, are also rejected at parse time. Integer literals beyond Python's
  configured decimal digit limit become a structured serialization error.

## Limitations

The schema is not yet published as JSON Schema. Future versions should include
an exported schema document and migration notes. The current format is designed
for optical stacks, not for whole display system results.
