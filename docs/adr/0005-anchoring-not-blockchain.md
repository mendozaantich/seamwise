# ADR 0005 — Seals and time-stamp anchoring instead of a blockchain

* Status: accepted (v0.7.0)
* Context: the audit log and the panel archive are SHA-256 hash chains. They make tampering evident, but
  whoever controls the files can rewrite a whole chain. A blockchain was considered to make history
  immutable.
* Decision: close the gap with two standard mechanisms. (1) An Ed25519 seal signs the chain's length and
  head with a key held by the data steward (`security.seal`). (2) An RFC 3161 time stamp from an
  independent authority proves when the head existed (`security.anchor`). Air-gapped installations use an
  internal time-stamp authority.
* Consequences: the same proof a public ledger would give (who, what, when; no silent rewrite), with no
  ledger to operate, no transaction costs and no personal data on an immutable public record, which would
  conflict with the right to erasure (GDPR Art. 17). A blockchain anchor can still be added later as one more
  anchor type, since anchors only carry the chain head, never case data.
