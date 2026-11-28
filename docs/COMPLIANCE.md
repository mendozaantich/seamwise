# Non-functional requirements and security controls (v1.0.0)

How Seamwise meets each non-functional requirement, where the evidence is, and which reference framework
the control supports. Seamwise is **designed to support** these frameworks; it is **not certified** against
any of them. Certification (for example ISO/IEC 27001) applies to the organization that operates it.

References: ISO/IEC 25010 (software quality model) · NIST SP 800-218 SSDF v1.1 (practices PO, PS, PW, RV) ·
OWASP ASVS 4.0.3 (chapters V1–V14) · NIST SP 800-92 (log management) · RFC 3161 (time stamps) ·
RFC 8032 (Ed25519) · NIST SP 800-38D (AES-GCM) · OpenID Connect Core 1.0.

Status: ✅ implemented and tested · 🟦 by design, delegated to the platform (documented) · ⚪ not applicable.

## 1. Quality requirements

| Dimension (ISO/IEC 25010) | Requirement | Status | Evidence |
|---|---|---|---|
| Scalability (performance efficiency) | Stateless components, horizontal growth | ✅ | Pure engine; stateless API (`api.py`), N replicas behind a balancer; `Dockerfile` |
| | Load balancing, caching | 🟦 | Balancer at the gateway; results are deterministic, so any HTTP cache keyed on the input works |
| | Pagination | ✅ | `pagination.py`; `--limit/--offset` on `board` and `portfolio`; `test_paginate_and_cli_envelope` |
| | Microservices | ⚪ | One stateless service is enough for the engine's size; splitting it would add coupling, not capacity |
| Security | Authentication with MFA (OAuth 2.0 / OIDC) | ✅ / 🟦 | `security/oidc.py` (RS256, ES256, EdDSA only; iss, aud, exp, iat, sub; optional `amr=mfa`); identity provider supplies MFA |
| | Least privilege, predefined profiles | ✅ | `access.py` (RACI-derived privileges), `security/governance.py` (profiles, dual control, expiry); non-root container |
| | Input validation and output encoding | ✅ | Unknown fields rejected, finite numbers, size limits (`serialization.py`, `cli.py`, `api.py`); SVG text escaped (`panel/svg.py`); no database, so no SQL injection surface |
| Stability (reliability) | Global exception handling | ✅ | `errors.py` hierarchy → stable exit codes and HTTP statuses; fail closed on rule-set integrity |
| | Circuit breaker, retry with back-off | ⚪ | The engine makes no outbound calls; required when connectors are added (roadmap milestone 7) |
| Maintainability | SOLID / DRY, readability | ✅ | Single-responsibility modules; ruff, mypy `--strict` clean; 192 tests, coverage ≥ 90 % |
| | Living documentation | ✅ | `docs/ARCHITECTURE.md`, ADRs, JSON Schemas, this file |
| Shareability (reusability) | Clean APIs, standard packaging | ✅ | Python API (`__all__`), REST adapter, CLI, JSON Schemas; pip package with optional extras |
| Compatibility | Dependency inversion, SemVer | ✅ | Injectable rule set, key provider, storage and token resolver; SemVer for API, schemas and CLI |
| Extensibility | High cohesion, low coupling, testability | ✅ | Read-only extension region (R7); pure functions with injected dependencies |
| Auditability | Immutable audit trail | ✅ | Hash-chained log (`audit.py`) + Ed25519 seal (`security/seal.py`) + RFC 3161 anchor (`security/anchor.py`) |
| | Structured logs without personal data | ✅ | `security/logs.py` (JSON lines, masking); `--log-json`; API request log with request id |

## 2. Confidentiality and integrity

| Control | Status | Evidence | Supports |
|---|---|---|---|
| Encryption in transit (TLS 1.3) | 🟦 | Terminated at the gateway or load balancer | ASVS V9 |
| Encryption at rest of restricted fields (AES-256-GCM, bound to record and field, key rotation by key id) | ✅ | `security/fields.py`; `seamwise fields encrypt/decrypt`; `test_envelope_bound_to_record_and_field` | ASVS V6, V8 |
| Keys in a KMS or HSM | 🟦 | `KeyProvider` protocol; environment provider for pilots only | ASVS V6.4 |
| Tamper-evident audit log and panel archive | ✅ | SHA-256 chains (`audit.py`, `panel/archive.py`) | SSDF PS.2 |
| Proof of who closed a chain (Ed25519 seal, key 0600, optional passphrase) | ✅ | `security/seal.py`; `seamwise keys`, `seamwise seal sign/verify` | SSDF PS.2, ASVS V7 |
| Proof of when (independent time-stamp authority) | ✅ | `security/anchor.py`; `seamwise seal tsq/record-tsr`; OpenSSL verification command stored in the seal | RFC 3161 |
| Blockchain ledger | ⚪ by decision | ADR 0005: anchoring gives the same proof without putting case data on an immutable public ledger | GDPR Art. 17 |
| De-identified sharing (minimum group size) | ✅ | `access.deidentify` | ASVS V8 |

## 3. Governed access: profiles

Every profile requires a second factor, an expiry and, where marked, competence evidence (document
Table P.2). Grants are proposed by the tenant's governance officer and approved by its sponsor; nobody
grants to themselves; revocation needs one signature and is immediate.

| Profile | Acts as | Max. grant | Highest data class | Evidence |
|---|---|---|---|---|
| Reporter | reporter (intake only) | 365 days | internal | — |
| Light operator | analyst, Light Mode | 365 days | restricted (own cases) | ✔ |
| Deep analyst | analyst, Deep Mode | 365 days | restricted (own cases) | ✔ |
| Independent reviewer | reviewer | 365 days | restricted (own cases) | ✔ |
| Unit owner | unit_owner | 365 days | restricted (own cases) | — |
| Sponsor | sponsor | 365 days | restricted (own cases) | — |
| Data steward | data_steward | 365 days | internal | — |
| Governance and security officer | grants profiles, approves sharing, enables optional AI (with the sponsor) | 180 days | internal | ✔ |
| Platform administrator | accounts and tenants only; never case content; no other profile | 180 days | shareable | ✔ |
| External auditor | read-only summaries and hash verification | 90 days | internal | ✔ |
| Researcher | de-identified, aggregated data only | 90 days | shareable | ✔ |

Incompatible in the same tenant: governance officer with analyst, reviewer or sponsor; external auditor
with analyst. Case-level segregation (requester ≠ approver, intake author ≠ reviewer) is enforced
separately (`access.check_segregation`).

## 4. Shared projects and hosting

* **Sharing agreement** (`ShareAgreement`): one project or scenario, an owner tenant and partner tenants,
  an access level (read, comment, contribute), a data-class ceiling (never restricted), approval by every
  participating tenant's governance officer, an expiry, and a signature policy (joint or designated) when
  partners contribute.
* **Simultaneous work**: every shared record carries a version; an edit states the version it read and is
  refused if another participant saved first (`check_version`, optimistic concurrency).
* **Hosting baselines** (`deployment_gaps`): SaaS multi-tenant, private cloud, on-premises physical,
  on-premises virtual and air-gapped, each with the controls it must provide (TLS 1.3, IdP with MFA, dual-
  control grants, field encryption, encrypted storage and backups, sealed audit log, shipped logs, patching
  and SBOM, plus tenant isolation, KMS or HSM keys, time-stamp anchoring or an internal TSA, network
  segmentation, physical or hypervisor controls as the mode requires).
* **Historical storage** (`security/storage.py`): own server (`DirectoryStore`, atomic writes), rented cloud
  or external provider (`ObjectStore`, any vendor SDK). Restricted fields are encrypted before upload and
  each object has a SHA-256 manifest. Minimum controls per location (`location_gaps`); an external
  provider adds a data-processing agreement, a security attestation (ISO/IEC 27001 or SOC 2 Type II), an
  exit and deletion clause and a data-residency region.

## 5. Read-only views for phones

`seamwise view` (module `viewer.py`) builds a snapshot for one audience — executives (KPI tiles and
priorities), departments (cases by stage with the minimum response of Table 4.2), consultants (aggregated
KPIs only) or the staff involved (the governing SOP's steps, by role) — as JSON for an app or as a
self-contained phone page.

| Control | Evidence |
|---|---|
| View only: no form, no script, no external resource (CSP `default-src 'none'`), no referrer, not indexed | `render_html`; `test_view_per_audience_is_read_only_and_bounded` |
| At most internal data; consultants get aggregates only; restricted data never | `build_view` (`data_class`) |
| Expiry (1–168 h), content SHA-256, rule-set and SOP-pack digests | `build_view`, `verify_view` |
| Optional Ed25519 signature, checkable against the organization's public key | `sign_view`, `verify_view`; `test_view_signature_expiry_and_tampering` |
| Distribution | Through the organization's mobile app, MDM-managed browser or messaging channel; the view is a file, not a session, so it carries no credential |

## 6. Optional AI assistance (v0.8.0)

| Control | Evidence | Supports |
|---|---|---|
| Off by default; enabled only by the governance officer with the sponsor's approval, for named stages, ≤ 90 days; one-signature kill switch; expiry reverts to off | `ai/policy.py`; `test_default_is_off_and_no_model_is_called`, `test_enable_needs_governance_officer_and_sponsor`, `test_kill_switch_single_signature` | NIST AI RMF Govern; ISO/IEC 42001 |
| Shadow mode hidden from the case team; revealed after closure to governance only | `ai/assist.py` (`Ledger`) | AI RMF Measure |
| No decision by AI: schema-validated output, deciding keys removed and recorded | `validate_output`; `schemas/ai-proposal.v0.schema.json` | AI RMF Manage; ASVS V5 |
| No restricted data to a model; personal data masked; case text treated as data | `safe_input`, `build_prompt`, harness system prompt | ASVS V8; AI RMF Map |
| Harness as a controlled artefact; change only after evaluation and a second approval | `ai/harness.py`, `compare.evaluate`, `compare.adopt` | ISO/IEC 42001 change control |
| Every policy change, run and outcome in the hash-chained audit log | `AiControl`, `assist.run`, `Ledger.record_outcome` | ASVS V7; AI RMF Govern |
| Comparison with human control | `compare.compare` (agreement, weighted kappa, MAE to realized band, dependencies) | AI RMF Measure |

## 7. Knowledge management (v1.0.0)

| ISO 30401:2018 element | Evidence |
|---|---|
| Knowledge development: acquisition, application, retention | `capture`, `similar`, versioned `KnowledgeBase` (`docs/KNOWLEDGE.md`) |
| Knowledge conversion (SECI) and transfer | Taxonomy, retrieval with reasons, phone views, de-identified sharing |
| Governance, roles and responsibilities | Author ≠ data steward (review) ≠ sponsor (approval); retirement with a reason; audit log |
| Enablers: technology, process, culture | Retrieval at intake and wave mapping (SOP-03, SOP-07); review cycle; socialization outcome recorded as revisions |
| Performance evaluation | `KnowledgeBase.metrics`: coverage, reuse, confidence, contradictions, review backlog |

Designed to support ISO 30401; not certified.

## 8. Design and verification (V-model)

| Level | Left side (design) | Right side (verification) | Status |
|---|---|---|---|
| Business goals | Framework document: objective and claims A1–A3 (Introduction, Table 15.1) | Acceptance criteria in Gherkin (`tests/features/`, pytest-bdd); **validation with users = pilot, SOP-12, pending** | ✅ verification · ⏳ validation |
| System requirements | Quality-attribute scenarios QS-1…QS-12 (`docs/QUALITY-SCENARIOS.md`) | Load and stress ramp, fault injection (`tools/loadtest.py`), performance budgets, in-process API fuzzing, OWASP ZAP (CI) | ✅ |
| Architecture | 4+1 views and retrospective ADD rationale (`docs/ARCHITECTURE-VIEWS.md`), ADRs 0001–0007 | Architecture fitness functions (`tests/test_architecture.py`); contract tests with JSON Schemas | ✅ |
| Modules | Single-responsibility modules, typed (`mypy --strict`) | Unit and property-based tests, coverage ≥ 90 % (94 %) | ✅ (tests written with the code, not test-first) |
| Pipeline | `ci.yml`, `security.yml` (pip-audit, CodeQL), `dast.yml` (ZAP), `release.yml` (SBOM, attestations) | Every gate fails the change; locally all pass (pip-audit: no known vulnerabilities) | ✅ defined · ⏳ runs once the repository is published |

## 9. Secure development (NIST SSDF)

| Practice | Evidence |
|---|---|
| PO.1–PO.5 Prepare the organization | `SECURITY.md`, `CONTRIBUTING.md`, `CODEOWNERS`, ADRs |
| PS.1 Protect code · PS.2 Integrity · PS.3 Archive releases | Signed tags; SHA-256 checksums; build-provenance attestations; pinned rule set and SOP pack digests |
| PW.4 Reuse well-secured software · PW.5 Secure coding | Zero core dependencies; vetted crypto libraries only (`cryptography`, `PyJWT`); ruff security rules (S) |
| PW.7 Review · PW.8 Test | mypy strict; 258 tests (unit, property, contract, architecture, performance, dynamic, BDD); CI on every change; SAST (ruff S, CodeQL), SCA (pip-audit), DAST (ZAP) |
| RV.1–RV.3 Respond to vulnerabilities | `SECURITY.md` disclosure policy; Dependabot |

