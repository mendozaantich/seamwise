# ADR 0012 — Human–AI oversight by task, blind sample and three validating instances

* Status: accepted (v1.3.0)
* Context: people who operate Light and Deep Mode can give the AI context (accept, modify, reject), and over time the
  AI's preparation work could be automated further. Two failure modes threaten the comparison that would justify
  it: learning from human ratings inherits human bias, and once proposals are visible people tend to accept them,
  so agreement stops being independent evidence (automation bias). Decisions on how far AI may go, and how far data feeds may
  automate, shape the software's behaviour and belong to the organization's top decision makers, who need evidence
  they can read.
* Decision: compare by task against a double reference (human decision and confirmed outcome); keep a deterministic
  blind sample in assisted mode and compute human accuracy and agreement only on blind and shadow cases; report
  the automation-bias gap; define levels per task as off, shadow, suggest and draft, with no level that decides
  and a structural ceiling of "suggest" for tasks ending in a judgment sign-off; let three validating instances —
  the governing body, the highest executive authority and the highest technology lead, who first consults the
  legal, operations and finance representatives — set the ceiling per task and the highest feed mode; move at most one level per review, only with enough independent cases and no loss of accuracy;
  report every rate with n and a 95 % Wilson interval.
* Consequences: automation grows only where the evidence supports it and the three instances allow it; the
  principle holds for companies, groups, public bodies, cooperatives and NGOs, whose instances have other names; sign-offs remain
  human by construction. The blind sample costs some assisted cases per period. Thresholds are illustrative and are
  set in the pilot (milestone 11, Table 15.2).
