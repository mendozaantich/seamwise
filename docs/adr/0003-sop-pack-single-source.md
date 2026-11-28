# ADR 0003 — SOPs as one controlled data pack

* Status: accepted (framework v1.2, software v0.3.0)
* Context: procedures written separately in the document and in the software drift apart; ISO 9001:2015
  clause 7.5 requires documented information to be identified, versioned, reviewed and protected.
* Decision: the twelve SOPs are authored once in `tools/build_sop_pack.py`, emitted as
  `sops/sop-pack-1.2.json` (pinned by SHA-256) and used both to generate Annex A of the document and to
  drive `seamwise sop run`. A test fails if the JSON and the authoring source differ.
* Consequences: text and execution cannot disagree; a change to a procedure is a reviewed change to one
  file plus a new digest. The published pack contains SOP summaries only; detailed work instructions and
  training material stay outside the repository under a commercial license.
