# Architecture

## Layers

```
schemas/ (JSON contracts)      ← what other systems integrate against
   │
cli.py · api.py (adapters)     ← I/O, size limits, error → exit code / HTTP status
   │
serialization.py               ← JSON ⇄ value objects; rejects unknown fields
   │
sizing · calibration · collision · hybrid · response · monitoring · matrices   (pure engine)
   │
model.py (immutable, self-validating value objects) · ruleset.py (pinned, versioned defaults)

security/ (v0.7.0, beside the engine, never inside it)
   logs (masked JSON) · oidc (bearer tokens) · governance (profiles, sharing, hosting baselines)
   fields (AES-256-GCM) · storage (own server, cloud, external) · seal (Ed25519) · anchor (RFC 3161)
viewer.py (v0.7.0)             ← read-only phone views: KPIs, priorities, required actions, staff instructions
ai/ (v0.8.0, optional, off)    ← policy · harness · provider · assist · compare: proposes, never decides
```

* **Pure core.** The engine performs no I/O, holds no global mutable state and is deterministic: the
  same input and rule set always give the same output and the same digests. This is what makes it safe
  to run concurrently, cache, replay for audits and scale horizontally.
* **Data-driven rules.** Numeric defaults are data (`rulesets/*.json`), not code. Organizations calibrate
  by supplying their own rule set; results then say `ruleset_canonical: false`.
* **Fail closed.** The API refuses to start if the shipped canonical rule set fails its digest check.
* **Security beside the engine.** The security layer protects data and access around the pure engine; it
  never changes a band, a criterion or a verdict. Controls and their evidence: `docs/COMPLIANCE.md`.

## Deployment patterns

| Pattern | How |
|---|---|
| Library inside another product | `pip install seamwise`; call `seamwise.size(...)`; zero runtime dependencies |
| Batch / spreadsheet / BI | `seamwise size cases.json > results.json` |
| Microservice behind a gateway or proxy | `uvicorn --factory seamwise.api:create_app`; stateless, N replicas; TLS, auth and rate limiting at the gateway |
| Serverless function | wrap `serialization.input_from_dict` → `size` → `result_to_dict` |
| Air-gapped / local disk | install from a verified wheel; no network access needed at runtime |

## Not in scope of v0.2

Persistence (the historical repository of Section 9), the Historical Correlation Sub-Matrix, identity
and authorization, multi-tenant data separation. These belong to the application that embeds the
engine and are planned as separate modules so the core stays dependency-free.
