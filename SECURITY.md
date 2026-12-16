# Security Policy

## Scope

Photon is a local Python library and CLI for optical data. The main security
concerns are malformed input, incorrect scientific claims, and dependency
supply-chain risk. It does not host a service, execute uploaded code, or fetch
URLs from optical-stack files.

## Reporting a vulnerability

[Report a vulnerability privately](https://github.com/yermukhamed0777/photon/security/advisories/new) through GitHub. Do not post exploit details or sensitive information in a public issue.

Include the affected version, a minimal input or code path, observed impact,
and any suggested mitigation. Do not include credentials or private research
data.

## Current behavior and trust boundaries

- JSON is parsed with the standard-library parser, not evaluated as code.
- Non-finite JSON numbers (including `NaN`, `Infinity`, and overflow float
  literals such as `1e999`) and duplicate object keys are rejected.
- Unknown fields and unsupported schema versions are rejected.
- The library makes no network requests for stack validation or simulation.
- Spectral arrays are copied and made read-only.
- Input-size limits are not imposed inside the library; callers handling
  untrusted data should set a maximum file size before reading it. The CLI is a
  local file interface and is not a hardened multi-tenant service.

## Known risks

- A very large JSON stack or spectral array can consume substantial memory or
  time. Apply external resource limits where inputs are untrusted.
- Deeply nested JSON might hit recursion limits; current parsing wraps ordinary
  JSON syntax errors, while resource exhaustion should be bounded by the
  caller.
- Numerical results are model outputs. Using them for safety-critical design
  without experimental validation is an engineering risk, not just a software
  bug.
- Runtime dependency risk is limited to NumPy in Phase 0; development tools are
  not runtime dependencies. Dependency versions should be audited before
  release.

## Disclosure

Please allow the maintainer time to investigate and prepare a fix before public
disclosure. No response-time guarantee is made for the Phase 0 foundation.
