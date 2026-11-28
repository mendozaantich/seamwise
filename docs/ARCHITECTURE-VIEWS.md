# Architecture views (4+1) and design rationale (v1.0.0)

Five views (Kruchten, 1995), each tied to the quality attribute it serves. Diagrams are Mermaid.

## 1. Logical view — maintainability

```mermaid
flowchart TB
  subgraph Adapters
    CLI[cli] --- API[api]
    VIEW[viewer]
  end
  subgraph Engine["Pure engine (no I/O, deterministic)"]
    SZ[sizing] --- CAL[calibration] --- COL[collision] --- HY[hybrid]
    RESP[response] --- MON[monitoring] --- MAT[matrices] --- PIL[pilot]
  end
  subgraph Core
    MODEL[model] --- RS[ruleset · pinned digest] --- SOP[sop pack · pinned digest]
  end
  subgraph Beside["Beside the engine, never inside it"]
    SEC[security: logs · oidc · governance · fields · storage · seal · anchor]
    AI[ai: policy · harness · provider · assist · compare — off by default]
    KM[knowledge: lessons · taxonomy · retrieval · sharing]
    PANEL[panel: render · archive · figures]
  end
  Adapters --> Engine --> Core
  Adapters --> Beside
  Beside -. reads results .-> Engine
```

Rules checked on every change (`tests/test_architecture.py`): the engine imports no adapter, security, AI,
panel or third-party web/crypto module; the core has zero runtime dependencies and runs with them absent.

## 2. Process view — stability

```mermaid
sequenceDiagram
  participant C as Client
  participant G as Gateway (TLS, rate limit)
  participant A as API replica (stateless)
  participant E as Engine
  C->>G: POST /v1/size (≤ 1 MB, ≤ 500 items)
  G->>A: request + X-Request-ID
  A->>A: OIDC token check (optional) · body limits · JSON parse
  A->>E: size(input, canonical rule set)
  E-->>A: result + trace + digests
  A-->>C: 200 JSON + security headers · one masked log line
```

* No shared mutable state: replicas never coordinate; any number run concurrently.
* Fail closed at start-up (rule-set digest); fail fast on bad input (4xx) and on a dead instance (QS-4).
* Concurrent edits of shared records use optimistic versioning (`check_version`); AI provider failures never
  block a case (`assist.run`).
* Append-only chains (audit log, panel archive) are written by one process per tenant; seals cover prefixes.

## 3. Development view — shareability

| Unit | Contents | Distribution |
|---|---|---|
| `seamwise` (core) | engine, model, rule set, SOP pack, CLI | `pip install seamwise` — zero runtime dependencies |
| `seamwise[api]` | HTTP adapter | + FastAPI |
| `seamwise[security]` | seals, field encryption, OIDC | + cryptography, PyJWT |
| `schemas/` | JSON contracts (input, result, history, reference line, AI proposal) | versioned, SemVer |
| `tests/` | unit, property, integration, contract, architecture, performance, dynamic, BDD | CI quality gate |

## 4. Physical (deployment) view — scalability

```mermaid
flowchart LR
  U[Users · phones · BI] --> GW[Gateway / load balancer<br/>TLS 1.3 · IdP + MFA · rate limit]
  GW --> R1[API replica 1] & R2[API replica 2] & Rn[API replica n]
  R1 & R2 & Rn --> KMS[(KMS / HSM)]
  ST[(History store<br/>own server · cloud · external)] --- R1
  LOG[(Log platform)] --- R1
  TSA[Time-stamp authority] -. RFC 3161 .- AUD[(Sealed audit log)]
```

Hosting modes and their mandatory controls: `security.governance.BASELINES` (SaaS, private cloud,
on-premises physical or virtual, air-gapped).

## 5. Scenarios (+1)

The running case (A, B, hybrid C) and counterexamples D and E drive all four views; they are executable as
acceptance criteria in `tests/features/` and as quality scenarios in `docs/QUALITY-SCENARIOS.md`.

## Design rationale reconstructed with ADD (retrospective)

*This section reconstructs, after the fact, how the architecture answers the prioritized quality attributes,
following the steps of Attribute-Driven Design (SEI). The architecture was built iteratively from the
framework document; it was not produced by recorded ADD iterations.*

| ADD step | Content |
|---|---|
| Drivers | Integrity of the rules (the author's numbers must be recognizable), human control, confidentiality of case data, adoption without IT projects (zero dependencies), auditability; constraints: Python, source-available licence |
| Iteration 1 — integrity and auditability | Pinned rule set and SOP pack (ADR 0001, 0003); pure deterministic engine; hash chains; later seals and anchoring (ADR 0005) |
| Iteration 2 — adoption and scalability | Library first, stateless API as an optional adapter, JSON contracts; horizontal replicas instead of microservices |
| Iteration 3 — confidentiality and access | Classification, RACI-derived privileges, governed profiles, field encryption, storage controls (ADR 0006) |
| Iteration 4 — human control of AI | Off by default, dual-control enabling, shadow comparison, harness change control (ADR 0007) |
| Iteration 5 — organizational learning | Approved, versioned lessons; transparent retrieval; de-identified sharing (ADR 0008) |
| Verification of the drivers | Quality scenarios QS-1…QS-12 with tests and measurements |
