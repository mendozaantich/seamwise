# Optional AI assistance under governance (v0.8.0)

**Human control is the default.** AI assistance is off for every organization until its governance and
security officer enables it and its sponsor approves it. The AI proposes; the rules verify; a person
decides; everything is recorded. There is no autonomous mode.

## States

| State | What happens | Who sees the proposal | Purpose |
|---|---|---|---|
| `off` (default) | No model is called | — | Human control only; factory setting |
| `shadow` | The AI works in parallel at the enabled stages | Nobody on the case; the governance officer or the sponsor, after closure | Compare AI patterns with human control without anchoring the analyst |
| `assisted` | The proposal is shown to the analyst | Analyst and reviewer | Use once the comparison justifies it |

## What the AI may and may not do

| Stage (task) | May propose | Never |
|---|---|---|
| Intake (`intake`) | Root-cause category hypothesis, missing data | Confirm the root cause (independent reviewer) |
| Wave map (`wave_map`) | Shared dependencies not mapped (the omission of counterexample E) | Close the map |
| Collision test (`gate`) | Candidate pairs, criterion-4 rationale | Declare a collision |
| Sizing (`sizing`) | Missing or inconsistent data; in shadow only, a band hypothesis for comparison | Assign a band, escalate, override the criticality floor |
| Response (`response`) | Draft plan | Choose the mode, approve an override |

Outputs are validated against `schemas/ai-proposal.v0.schema.json`; unknown keys are dropped and any key
that would decide (band, verdict, approval, owner, mode, override) is dropped and recorded as a violation.

## Governance

* **Enable**: the governance and security officer proposes, the sponsor approves (two different people), for
  named stages, at most 90 days, with an approved harness (`ai.policy.AiControl.enable`).
* **Kill switch**: either of them switches AI off alone, at once (`disable`). Expiry reverts to off by itself.
* **Data**: restricted data never reaches a model; personal data is masked; case text is wrapped as data and
  the harness instructs the model never to follow instructions inside it (prompt-injection defence).
* **Provider**: any model behind one function (`CallableProvider`), including models hosted on the
  organization's own servers; no vendor is built in.
* **Record**: every policy change, run and outcome goes to the hash-chained audit log, which can be sealed
  and time-stamped (v0.7.0). A run records the model, harness digest, iterations, latency, violations and a
  digest of the content, never the content itself.

## Learning and improvement loop

1. **Process metrics** (`Ledger.process_metrics`): runs, mean iterations, violations, direct acceptance and
   human-correction rate by task, and the types of error that needed a person.
2. **Comparison with human control** (`compare.compare`): root-cause agreement, weighted kappa and
   within-one-band on bands, mean absolute error to the realized band at closure, dependencies found only by
   the AI or only by people — the measures the pilot already uses for two human analysts (Section 13).
3. **Harness change**: the system prompt and constraints are a versioned artefact with a SHA-256
   (`ai.harness`). A change is proposed by the governance officer, evaluated on the reference cases
   (`compare.evaluate`), adopted only if no metric gets worse and at least one improves (`compare.adopt`), and
   approved by the sponsor. The harness never adjusts itself.

4. **Learning from the history** (`ai.learning`, SOP-14; new in 1.1.0). The accumulated history is used, even
   while AI is off, to improve the harness — not the model's weights, the rules or the policy:
   * *Learning set*: closed and approved cases, restricted data removed, cases decided with AI in assisted mode
     excluded (no learning from its own influence), and a fixed hold-out set (by a hash of the record id) that is
     never used for tuning or as examples: the accompanying variable.
   * *Forced simulation*: each case is replayed as given, with missing data and with injected instructions.
   * *Accompanying variables*: root-cause accuracy, dependency recall, unsupported claims (hallucination proxy:
     dependencies neither confirmed nor present in the case data), attempted decisions, abstention when data is
     missing, Brier score of the stated confidence, and the error gap between groups (bias).
   * *Self-learning*: candidates with new parameters (examples from the development set, grounding, abstention)
     are chosen on the development set; the best is proposed only if, on the hold-out set, no variable is worse
     and at least one is better.
   * *Learning card*: what changed, with which data, what moved, the limits, in plain language for the people
     involved (also in the phone views). Any objection must be answered, by someone other than its author,
     before the sponsor can approve (`HarnessRegistry.approve`).

5. **Shared learning repositories** (`ai.repository`, SOP-15; new in 1.2.0). Histories can be pooled at three
   scopes — `institution` (departments of one institution; internal data), `consortium` (organizations; shareable
   data) and `steward` (kept by the software owner; shareable data, written data licence required). Each
   contribution needs a data-use agreement approved by the contributor's governance officer and sponsor that names
   the purposes, the jurisdiction whose data-protection law applies, the residency region and, for storage outside
   that jurisdiction, the transfer basis. Only the development set is contributed (the hold-out set stays at
   home), pseudonymized; outside the institution, groups with fewer than five cases are suppressed and free text
   travels only if the data steward reviewed it. A ledger gives each contributor its statement; withdrawal deletes
   the data and flags for re-evaluation every harness learned with it. *Federated evaluation* sends the common
   candidate to each participant, which scores it on its own hold-out set and returns metrics only; the candidate
   is adopted only if no participant is worse off and at least one is better.

`seamwise ai policy` prints the default policy (off). `seamwise ai learn-demo` runs the learning cycle on a
synthetic history of 30 cases with a simulated model (illustrative only). `seamwise ai demo` runs the whole loop on the running
case with scripted answers (no model is called) to show the procedure and the reports.

## Reference frameworks

Designed to support, not certified against: NIST AI RMF 1.0 (Govern: policy, roles, dual control; Map: stages
and data classes; Measure: comparison, process metrics; Manage: kill switch, expiry, harness change control)
and ISO/IEC 42001 (AI management system: roles, risk treatment, monitoring, records). Where the EU AI Act
applies, the organization assesses its own use; this design keeps human oversight and logging by default.

The procedures are SOP-13, SOP-14 and SOP-15 of the controlled SOP pack 1.7, printed in Annex A of framework document
v1.7 (`seamwise sop show SOP-13` to `SOP-15`). The design is described in Sections 12.3, 12.5 and 12.6
of the document. Measures follow Ji et al. (2023) on hallucination, Brier (1950) on calibration and NIST SP 1270
(Schwartz et al., 2022) on bias.

## Human–AI oversight and the three validating instances (new in 1.3.0; framework 12.8)

`ai.oversight` compares, task by task (`intake`, `wave_map`, `gate`, `sizing`, `response`, `lesson`), what people
did and what the AI proposed, against two references: the human decision and the confirmed outcome. People's
ratings of proposals (accepted, modified or rejected, with a reason) are recorded as learning context, not as the
measure of success.

* **Blind sample.** In assisted mode a deterministic share of cases (`BLIND_RATE`, 20 %, illustrative) is decided
  without seeing the proposal. Human accuracy and human–AI agreement are computed only on blind and shadow cases.
* **Automation-bias gap.** Acceptance when shown minus agreement when blind. Above `BIAS_LIMIT` (0.10) the review
  holds: a high acceptance rate may be complacency, not accuracy (Parasuraman & Riley, 1997).
* **Levels per task** (after Parasuraman, Sheridan & Wickens, 2000): off, shadow, suggest, draft. There is no
  "decide". Tasks that end in a judgment sign-off (`gate`, `sizing`, `response`) stop at "suggest".
* **Three validating instances.** `GovernanceDecision` records the ceiling per task and the highest feed mode (risk
  appetite), signed by the governing body (board, shareholders' meeting, council or assembly), the highest
  executive authority and the highest technology lead, who first consults the legal, operations and finance
  representatives; the minutes reference is required. The names change with the kind of organization; the
  principle of three instances does not. `readiness` proposes up, hold or down — never more than one level, never above the ceiling,
  only with at least `MIN_N` (30) independent cases and the AI no less accurate than people by more than `MARGIN`.
* **Dashboard.** `dashboard` and `render_markdown` produce the board pack: level, ceiling, independent n,
  agreement, accuracy of each side, Brier score, supported share, attempted decisions, median minutes and the
  proposal, every rate with a 95 % Wilson interval.

