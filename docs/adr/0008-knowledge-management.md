# ADR 0008 — Knowledge as approved, versioned lessons with transparent retrieval

* Status: accepted (v1.0.0)
* Context: the historical database (Section 9) keeps data, and recalibration learns numbers, but what a case
  taught in words — the pattern, what worked — was lost at closure. Organizations need that knowledge to be
  captured, structured, distributed and kept current.
* Decision: a lesson is captured at closure with a controlled taxonomy and evidence, reviewed by the data
  steward and approved by the sponsor (three different people), versioned on every change, strengthened by
  confirmed recurrence, flagged by contradiction, reviewed on a cycle and retired with a reason. Retrieval uses
  a transparent overlap score that explains each match; no embedding model is required, so it runs anywhere
  and can be audited. Sharing across organizations is de-identified and only after recurrence.
* Consequences: the system learns from cases without changing any rule, band or verdict; knowledge has an
  owner, a history and a measure of its use. A semantic search model can be added later behind the same
  interface, under the AI governance of ADR 0007.
