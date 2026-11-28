# Quality-attribute scenarios (v1.0.0)

Each non-functional requirement is stated as a six-part scenario (source, stimulus, artefact, environment,
response, response measure; SEI) and tied to a test or a measurement. Measured values come from
`tools/loadtest.py` (`docs/perf/results-0.9.0.json`: Python 3.13, 2 vCPU, one uvicorn worker sharing the
machine with the load generator, so they are conservative). CI budgets are set well above the measured
values so they catch regressions, not machine noise.

| ID | Attribute | Source → stimulus | Artefact · environment | Response | Measure (measured · budget) | Evidence |
|---|---|---|---|---|---|---|
| QS-1 | Performance | Integrating system → 20 000 sizings | Engine · normal | Each sizing computed with full trace | p95 0.039 ms; 38 800 sizings/s · budget p95 < 2 ms | `tests/test_performance.py::test_engine_latency_budget` |
| QS-2 | Performance | API client → one batch of 500 sizings | HTTP API · normal | 500 results, same as the engine | p95 121 ms · budget < 1 500 ms | `test_api_batch_budget`; `api_batch_500` |
| QS-3 | Scalability | 8 → 200 concurrent clients | One API instance · rising load | Every request answered; latency degrades, no errors | 8 clients: p95 14 ms, 921 req/s · 200 clients: p95 1.0 s, 0 % errors | `stress_ramp`; horizontal scaling is by adding stateless replicas behind a balancer |
| QS-4 | Availability (fail fast) | Infrastructure → the API process dies mid-test | Client · fault | Clients fail immediately instead of hanging | 100 % connection errors within 4 ms (p99) | `server_killed` |
| QS-5 | Security (robustness) | Attacker → random JSON, raw bytes, oversized, deeply nested, header-injection attempts | HTTP API · exposed | Rejected with 4xx, no stack trace, security headers present | 0 server errors in 210+ generated requests; 413 above 1 MB or 500 items | `tests/test_api_dynamic.py`; OWASP ZAP in CI |
| QS-6 | Integrity | Insider → alters the canonical rule set | Rule set file · start-up | Service refuses to start (fail closed) | 0 % of responses computed with an altered canonical rule set | `test_integrity_and_interop.py` |
| QS-7 | Integrity / auditability | Insider with file access → rewrites the audit log or panel archive | Hash chain + seal · at rest | Verification fails | 100 % of rewrites detected | `test_seal_detects_rewritten_chain` |
| QS-8 | Confidentiality | Host or provider → reads the stored history | Storage · cloud or external | Restricted fields unreadable without the key; tampering refused | 0 restricted fields in clear; altered object rejected | `test_history_on_own_server_and_object_store` |
| QS-9 | Access control | User without second factor or grant → requests access | Governance registry · any | Access denied | 0 grants without MFA or expiry | `test_profiles_granted_with_dual_control_and_mfa` |
| QS-10 | Human control | AI provider → times out or returns hostile output | AI layer · enabled | Case continues under human control; nothing decided by AI | 0 decisions by AI; provider error recorded | `test_ai.py` (retries, injection, provider error) |
| QS-11 | Maintainability | Developer → changes the engine | Code · CI | Layering preserved, no new runtime dependency | 0 forbidden imports; core runs without optional packages | `tests/test_architecture.py` |
| QS-12 | Correctness (verification) | Reviewer → reruns the document's running case | Engine · CI | Same bands as the document | A = 4, B = 4, C = 5; D co-occurrence; E missed then caught | `tests/features/*.feature` (BDD) |
| QS-13 | Learnability (knowledge) | Analyst → opens a case similar to a closed one | Knowledge base · normal | Approved similar lessons returned with the reasons for each match; drafts never returned | Lesson of C ranked first for case F, with the shared dependency stated | `tests/test_knowledge.py`; `tests/features/knowledge.feature` |

Validation with users (the pilot of Section 13, SOP-12) is not a quality scenario of the software: it is the
open validation step of the framework and is reported separately.
