# Security policy

## Reporting a vulnerability

Do not open a public issue. Write to mendozaantich@gmail.com with a description, affected version and
steps to reproduce. You will receive an acknowledgement within 7 days. Please allow 90 days for a fix
before public disclosure.

## Supported versions

| Version | Supported |
|---|---|
| 1.0.x | yes |
| 0.9.x | security fixes until 2027-05-31 |
| < 0.9 | no (upgrade to 1.0) |

## Design measures

* Zero runtime dependencies in the core engine (smallest possible supply-chain surface). The security
  layer's cryptography is an optional extra (`seamwise[security]`: `cryptography`, `PyJWT`).
* No `eval`, `exec`, `pickle` or shell calls; input is parsed only as JSON and validated before use.
* Unknown fields are rejected; numeric inputs must be finite; identifiers and storage keys are pattern-restricted.
* Size limits: 1 MB per request or file; 500 items per batch in the API; 1 000 items per export page.
* The API is stateless, writes nothing to disk and refuses to start if the canonical rule set fails its
  integrity check. TLS and rate limiting are delegated to the gateway; authentication too by default, or
  enforced by the API itself with OIDC bearer tokens (asymmetric algorithms only, issuer, audience and
  expiry checked, optional MFA claim) when `SEAMWISE_OIDC_ISSUER` is set.
* Access is governed: predefined profiles, granted by the tenant's governance officer and approved by its
  sponsor (dual control), always with a second factor, always with an expiry; revocation needs one
  signature (`security.governance`).
* Restricted data (people, reporters, incident detail) is encrypted per field with AES-256-GCM before it
  is stored or exported, on any hosting location (`security.fields`, `security.storage`).
* The audit log and the panel archive are hash chains; Ed25519 seals and RFC 3161 time stamps make a
  rewritten chain detectable even by someone who controls the files (`security.seal`, `security.anchor`).
* Operational events are logged as JSON lines with personal data masked (`security.logs`).
* Optional AI assistance is off by default, enabled only by governance with dual control, never decides,
  never receives restricted data, and records every run in the audit log (`seamwise.ai`, `docs/AI.md`).
* API responses carry security headers (nosniff, no-store, no-referrer, frame denial, CSP) and request ids are
  sanitized against header and log injection; random and hostile inputs never cause a server error (fuzz tests).
* Development follows NIST SP 800-218 (Secure Software Development Framework). The repository includes
  CI, security (pip-audit, CodeQL), DAST (OWASP ZAP) and release workflows that run tests, typing and linting, generate a CycloneDX SBOM and publish signed
  build-provenance attestations; they take effect once the repository is published (`RELEASING.md`).

The mapping of these measures to NIST SSDF, OWASP ASVS 4.0 and ISO/IEC 25010 is in
[`docs/COMPLIANCE.md`](docs/COMPLIANCE.md). Seamwise is designed to support those frameworks; it has not
been certified against any of them.
