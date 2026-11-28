# ADR 0007 — AI assistance off by default, enabled by governance, compared in shadow mode

* Status: accepted (v0.8.0)
* Context: AI could speed up intake, wave mapping and drafting, and organizations want to know whether its
  patterns match human control. A self-adjusting agent would contradict two rules of the framework: the
  panel decides nothing, and recalibration is never automatic.
* Decision: AI is off for every tenant by default. Only the governance and security officer, with the
  sponsor's approval, enables it, for named stages and at most 90 days; either can switch it off alone. In
  shadow mode the AI works hidden from the case team so that its proposals can be compared with human
  decisions without anchoring them; assisted mode shows proposals to the analyst. The AI never decides: its
  output is schema-validated and deciding keys are removed. The harness is a digested artefact changed only
  after evaluation on reference cases and a second approval.
* Consequences: AI use is attributable, bounded and measurable with the same instruments the framework uses
  for human analysts; the framework's rules and digests stay untouched. A model vendor is never a dependency.
