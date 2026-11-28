# Guided SOPs — user guide · Guía de uso

## What it is
Seamwise ships the fifteen Standard Operating Procedures (SOPs) of the framework's Annex A as one
controlled, bilingual data pack. The pack is the **single source** for two things:

1. the Annex A text in both editions of the document (generated, never retyped);
2. the guided runs of the software (`seamwise sop run`).

Because both come from the same file, the procedure a reader studies and the procedure the software
executes cannot drift apart. The pack is pinned by SHA-256 like the rule set; a modified pack is
reported as non-canonical.

## Document control (ISO 9001:2015, clause 7.5)
| Field | Value |
|---|---|
| Pack | `seamwise-sop-1.2` (stable format identifier), pack version 1.4 |
| Status | Pilot — not yet validated in operation |
| Owner | Jorge R. Mendoza A. |
| Review | Annually, and after the pilot of SOP-12 |
| Change rule | Edit `tools/build_sop_pack.py`, regenerate, update the pinned digest, the document annex and CHANGELOG in the same pull request |

## Training run (fictional scenario)
*Harbor Point Rail Depot* is invented. It replays the document's running case with people, dates and
narration:

| Role | Person (fictional) |
|---|---|
| Analyst | Maya Torres |
| Unit owner | Daniel Reyes |
| Sponsor | Laura Chen |
| Data steward | Priya Nair |
| Independent reviewer | Samuel Okafor |

```bash
seamwise sop run all --session training            # interactive: Enter to continue, p to pause
seamwise sop run all --session training            # same command again resumes where you stopped
seamwise sop run SOP-06 SOP-07 --lang es           # selected procedures, in Spanish
seamwise sop run all --session demo --auto         # non-interactive, for demonstrations
seamwise sop verify training                       # audit-log integrity
```

At each step the run shows the instruction, executes the rule it refers to (sizing, collision gate,
hybrid opening, congruence, pilot metrics…), states the decision rule and the time limit, and stops
for the required **sign-off**. Sign-offs default to the scenario person; type another name to sign as
someone else. Conditional sign-offs (for example sponsor approval of an override) are skipped and
logged as *not required* when the condition does not arise.

## Records
Each session folder holds:
* `state.json` — completed steps (for pause and resume), written atomically;
* `audit.jsonl` — one JSON line per event, each carrying the SHA-256 of the previous line. Editing,
  deleting or reordering any line is detected by `seamwise sop verify`. The first line records the
  software version and the digests of the SOP pack and the rule set used.

The log makes tampering evident, not impossible: whoever controls the file can rewrite the whole chain.
For evidence that must hold up externally, store the final hash shown by `verify` in the case record.

## From training to real cases
The guided run uses the training scenario. Real cases are sized with `seamwise size input.json`, the
Python API or the REST API; the SOP texts tell the team who does what, in what order and with which
records. A guided run on live data is planned for a later version.
