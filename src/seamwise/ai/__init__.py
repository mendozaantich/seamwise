# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Optional AI assistance under governance (v0.8.0; framework v1.7, Sections 12.3 and 12.5, SOP-13
and SOP-14). Human control is the
default.

* `policy`: AI is OFF for every organization until its governance and security officer enables it and its
  sponsor approves (dual control), for named stages and a limited time; either of them can switch it off
  alone, at once. States: off (default), shadow (the AI works in parallel and nobody on the case sees it, so
  its patterns can be compared with human control), assisted (the analyst sees the proposal and decides).
  There is no autonomous state.
* `harness`: the system prompt and constraints are a versioned, digested artefact, changed only by an
  approved change after evaluation on reference cases; it never adjusts itself.
* `provider`: any model behind one function (`complete(system, prompt) -> str`); no vendor dependency.
* `assist`: builds the model input without restricted data and with personal data masked, treats case text
  as data, validates the output against a schema and strips anything that would decide (bands, verdicts,
  approvals), then records the run's process metrics in the hash-chained audit log.
* `learning`: the learning cycle with the history (framework 12.5, SOP-14): a fixed hold-out set as the
  accompanying variable, forced simulation, candidates with new parameters chosen on the development set and
  proposed only if no measure is worse on the hold-out set, and a learning card people can object to.
* `repository`: shared learning repositories (framework 12.6, SOP-15) for departments of an institution, a
  consortium or the software owner, under data-use agreements, and federated evaluation where no participant
  may be worse off.
* `compare`: shadow-mode comparison with human control (agreement, weighted kappa, closeness to the realized
  band, dependencies found by one side only) and the evaluation that gates a harness change.

The AI proposes; the rules verify; a person decides; everything is recorded."""
