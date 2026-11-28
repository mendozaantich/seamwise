# ADR 0010 — Shared learning repositories under data-use agreements, with federated evaluation

* Status: accepted (v1.2.0)
* Context: one organization's history is small; pooling histories between departments, organizations or with the
  software owner can make the AI's learning more realistic. Pooling also moves data across legal boundaries,
  can make an organization recognizable, and gives the software owner an interest in the data.
* Decision: three scopes (institution, consortium, steward) with conditions that tighten with distance. Every
  contribution needs a data-use agreement signed by the contributor's governance officer and sponsor, naming the
  purposes, the jurisdiction whose law applies, the residency region, the transfer basis and the expiry; the
  steward scope also needs a written data licence. Restricted data and the hold-out set never leave; records are
  pseudonymized; outside the institution, groups below five cases are suppressed (k-anonymity) and free text needs
  review. A ledger and a statement per contributor make use visible; withdrawal deletes and flags for
  re-evaluation. Adoption of a common harness is decided by federated evaluation: each participant scores it on
  its own hold-out set and only metrics travel; no participant may be worse off.
* Consequences: small organizations benefit most from institutional pooling; outside it, little may be
  contributable until groups reach five cases. The software owner's interest is a declared conflict of interest
  (Legal Notices §9) and is limited by purpose, licence and withdrawal. Legal review in each jurisdiction remains
  the organization's responsibility.
