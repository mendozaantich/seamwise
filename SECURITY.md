# Security policy

## Reporting a vulnerability

Do not open a public issue. Write to mendozaantich@gmail.com with a description, affected version and
steps to reproduce. You will receive an acknowledgement within 7 days. Please allow 90 days for a fix
before public disclosure.

## Supported versions

| Version | Supported |
|---|---|
| 1.6.x | yes |
| 1.5.x | security fixes until 2027-05-31 |
| < 1.5 | no (upgrade to 1.6) |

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
* Restricted-field keys rotate: new envelopes take the current key, and keys retired by earlier
  rotations keep decrypting what was written under them (`SEAMWISE_FIELD_KEYS_PREVIOUS`).
* Development follows NIST SP 800-218 (Secure Software Development Framework). Every push runs the CI,
  security (pip-audit over the dependency set, CodeQL) and DAST (OWASP ZAP against the running
  container) workflows; tagged releases generate a CycloneDX SBOM and publish signed build-provenance
  attestations (`RELEASING.md`).

## Installing it beside other software

A library is judged on its side effects, not on its intentions. The behaviour below is what makes this
one safe to put next to software it does not own, and `tests/test_install_footprint.py` holds the line
at it, so it stays true as the code changes rather than being true by habit.

**Importing it does nothing.** No socket is opened, no file is written, no process or thread is
started, `sys.path`, the working directory and the host's root logger are left alone, and no
`SEAMWISE_*` setting is read. Configuration is read where it is used, so importing the library never
depends on, or reveals, how the host is configured. The core imports in about 45 ms; the API module
costs more because FastAPI does, and only if you import it.

**It stays in its own namespace.** One entry point is declared, its own `seamwise` command. It does not
register itself as a pytest plugin, a setuptools hook or anything else that loads into another tool's
process. It installs no `atexit` hook, no `__del__` and no signal handler, so it changes nothing about
how the host starts or stops. Panel extensions are read from one group of its own,
`seamwise.panel_extensions`, never by scanning what else is installed.

**It sends nothing anywhere.** There is no telemetry, no usage reporting and no update check, and the
library makes no outbound network call of any kind. The core declares no runtime dependency at all;
`seamwise[api]` and `seamwise[security]` are optional extras, and the OpenTelemetry package that
appears under the API extra arrives with FastAPI's own tree — Seamwise neither emits nor configures it.

**It writes only where it is told.** Session directories, stores and archives are paths the caller
passes. Nothing is written to the home directory, to a configuration directory or to a temporary file
behind the caller's back.

**It needs no privilege.** The container image runs as an unprivileged user (uid 10001), requires no
added capabilities and writes nothing to its own filesystem.

For an integration review, these are the things to verify rather than take on trust: run
`pip download seamwise` and check the wheel against the SHA256SUMS and the build-provenance attestation
published with the release; read the CycloneDX SBOM attached to it; and run that one test.

## What this software does not do

Being clear about the edges is part of the design, not a disclaimer. Seamwise is a library and a
stateless HTTP service. It is not an antivirus, an endpoint agent or a network control, and it cannot
act as one: nothing it does detects or stops ransomware, spyware, worms, trojans or a compromised host.
What it can do, and what the measures above are for, is **not be the way in**.

The organization running it provides, and Seamwise assumes:

| Control | Whose job |
|---|---|
| Endpoint protection (anti-malware, EDR), host hardening and patching | The deploying organization |
| Network segmentation, firewalling, ingress rate limiting, DDoS protection | The deploying organization |
| TLS 1.3 in transit and encryption at rest for the volume | The platform or gateway |
| Identity provider, key management (KMS/HSM), secret storage | The organization |
| Backups, their encryption, and restore drills | The organization |
| Monitoring, alerting and incident response | The organization |

Three boundaries deserve naming, because they are places where trusting the wrong thing undoes the
measures above:

**Panel extensions run as code.** Installing a package already lets it execute code in that
environment, with its privileges; nothing in Seamwise changes that. What Seamwise controls is whether
*it* imports an extension and draws its output on an archived sheet, and that rests on a record:
`panel.trust` loads only the extensions a sealed audit log authorizes, at the SHA-256 fingerprint of
the files their distribution installed, recomputed from disk before anything is imported. An
authorization counts only inside the prefix the seal covers, the seal must come from the trusted
public key, a changed fingerprint is refused until the steward authorizes and seals again, and a
revocation takes effect without a new seal (`seamwise extensions list|authorize|revoke`,
`seamwise panel render --extensions-log … --trusted …`). Their *output* is treated as untrusted and sanitized — tag
allow-list, no scripts or external references, bounded size, depth, element count and attribute length
— but installing a package is granting it execution. Install only what the organization has reviewed,
and prefer a locked, audited environment.

**The key provider decides how well encryption holds.** `EnvKeyProvider` reads keys from the
environment and is meant for pilots. In production the keys belong in a KMS or HSM behind a provider
that never puts them in a process environment variable.

**A hash chain makes tampering evident, not impossible.** Anyone who controls the audit log file can
rewrite the whole chain. Evidence that survives that requires the external anchors: an Ed25519 seal
held elsewhere, or an RFC 3161 time stamp from a third party.

## Reporting what this page gets wrong

The measures above describe the code as it stands, and each is exercised by a test. If one of them does
not hold, that is a vulnerability under the policy at the top of this page, not a documentation error.

The mapping of these measures to NIST SSDF, OWASP ASVS 4.0 and ISO/IEC 25010 is in
[`docs/COMPLIANCE.md`](docs/COMPLIANCE.md). Seamwise is designed to support those frameworks; it has not
been certified against any of them.
