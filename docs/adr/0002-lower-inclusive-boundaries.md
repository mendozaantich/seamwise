# ADR 0002 — One lower-inclusive boundary convention

* Status: accepted (framework v1.1, software v0.2.0)
* Context: document v1.0 used lower-inclusive archetype tables ("<0.1 %", "0–2 h") but an
  upper-inclusive Table 3.8 ("≤ 0.5"). Software v0.1 reproduced the inconsistency.
* Decision: a single lower-inclusive convention everywhere; Table 3.8 rewritten as
  "< 0.5 / 0.5 to < 1 / 1 to < 2 / 2 to < 3 / ≥ 3".
* Consequences: a value exactly on a boundary is classified the same way in every table. The running
  case is unaffected. Results may differ from v0.1 only for values exactly equal to a calibrated boundary.
