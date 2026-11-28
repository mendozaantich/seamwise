# ADR 0001 — Defaults as a pinned, versioned rule set

* Status: accepted (v0.2.0)
* Context: the framework's numbers are illustrative defaults that organizations must calibrate. Hard-coding
  them would force edits to source code; free editing would let altered rules be presented as the author's.
* Decision: all defaults live in `rulesets/wpc-ruleset-<framework version>.json`. The canonical file is
  pinned by the SHA-256 of its canonical JSON serialization (`ruleset.CANONICAL_SHA256`). Custom rule sets
  load normally but are flagged non-canonical, and a modified copy that keeps the canonical id is renamed
  `<id>+modified`. Every result records rule set id, digest and canonical flag.
* Consequences: calibration needs no code change; provenance is visible in every output; changing a
  canonical default is a deliberate act that changes the digest and requires a new framework version.
  This detects and discloses modification — it does not, and cannot, prevent someone from editing a
  copy of source-available code. Legal protection comes from copyright, the license and the CLA.
