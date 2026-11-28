# Knowledge management (v1.0.0)

Seamwise does not only run cases: it keeps what each case taught and brings it back when a similar case
appears. The cycle follows the SECI model (Nonaka & Takeuchi, 1995) and is organized as ISO 30401:2018 asks of
a knowledge management system: defined knowledge, roles, a life cycle, enablers and measures.

```mermaid
flowchart LR
  CL[Case closed<br/>SOP-09 / SOP-10] -->|externalize| CAP[Lesson draft<br/>pattern · what worked · tags · evidence]
  CAP -->|data steward| REV[Reviewed]
  REV -->|sponsor| APP[Approved]
  APP -->|similar case at intake / wave map| RET[Retrieved with reasons]
  RET -->|applied| CONF{Held?}
  CONF -->|yes| UP[Confidence up]
  CONF -->|no| DOWN[Contradiction · review flag]
  UP & DOWN --> APP
  APP -->|review cycle or contradiction| REVISE[New version · draft]
  REVISE --> REV
  APP -->|no longer valid| RET2[Retired]
  APP -->|confirmed in ≥ 3 cases| SH[De-identified common repository]
```

| SECI / ISO 30401 | In Seamwise | Module |
|---|---|---|
| Externalization (capture) | At closure the analyst writes the pattern and what worked; bands and links come from the case record (Table 9.1). Optional AI draft (`lesson` task), adopted or discarded by the analyst | `knowledge.base.capture`; `ai.assist` |
| Combination (structure) | Controlled taxonomy: archetype, root cause, interference, layer, stage, measure; dependencies; evidence | `knowledge.base.TAXONOMY` |
| Internalization (distribute) | Similar approved lessons at intake and wave mapping, each with the reasons for the match; lessons in the phone views; de-identified sharing across organizations | `knowledge.retrieve.similar`; `viewer`; `KnowledgeBase.shareable` |
| Socialization | Reviews, after-action meetings and communities of practice stay with people; their outcome is recorded as a revision | `KnowledgeBase.revise` |
| Evolution | Versions kept; confidence from confirmed recurrence; contradictions flag review; annual review cycle; retirement with a reason | `confirm`, `due_for_review`, `retire` |
| Roles and control | Author ≠ reviewer (data steward) ≠ approver (sponsor); nothing is approved or changed automatically; every event in the hash-chained audit log | `review`, `approve` |
| Measures | Lessons approved, coverage of closed cases, reuse rate of retrieved lessons, high-confidence lessons, contradictions, review backlog | `KnowledgeBase.metrics` |

Retrieval is transparent: a weighted overlap of taxonomy facets (root cause and dependencies weigh most), of
dependencies and of description terms. The score orders the list; the analyst judges relevance. Thresholds
(review cycle 365 days, sharing after 3 confirmations, confidence steps) are illustrative defaults.

`seamwise knowledge demo` runs the cycle on the running case (lessons from C, D and E; a new case F finds the
lesson of C because the same approval role is involved). `seamwise knowledge search --kb kb.json --case f.json`
searches an exported knowledge base.
