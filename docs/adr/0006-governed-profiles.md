# ADR 0006 — Predefined profiles granted under dual control

* Status: accepted (v0.7.0)
* Context: organizations, auditors, research centres and public bodies share projects across networks,
  clouds and own servers. Hand-built permissions drift and are hard to audit.
* Decision: access is given only through predefined profiles (`security.governance.PROFILES`), each mapped
  to a framework role whose privileges come from the SOP pack's RACI, or to a platform role. A grant is
  proposed by the tenant's governance and security officer and approved by its sponsor, always with a
  second factor and an expiry; revocation takes one signature. Cross-organization work uses sharing
  agreements approved by every participating governance officer; restricted data never leaves its tenant.
* Consequences: what a person may do follows from the procedure they run, as in v0.6.0, and every grant is
  attributable and time-bound. Identity, MFA and session management stay with the organization's identity
  provider; Seamwise checks the result (token claims) and the grant.
