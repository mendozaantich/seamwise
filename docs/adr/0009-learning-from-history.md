# ADR 0009 — The AI learns from the history through the harness, checked on a fixed hold-out set

* Status: accepted (v1.1.0)
* Context: the history of closed cases holds examples decided by people and checked against the realized band.
  It can make AI proposals more accurate, better grounded and less biased, but learning from it can also leak
  data, learn the AI's own influence, overfit or hide bias, and people cannot accept what they do not understand.
* Decision: learning changes only the harness (instructions, constraints, examples), never the model's weights,
  the rules or the AI policy. The learning set excludes restricted data, unapproved records and cases decided with
  AI in assisted mode. A hold-out set fixed by a hash of the record id is the accompanying variable: candidates are
  chosen on the development set and proposed only if no measure is worse on the hold-out set. Forced simulation
  (missing data, injected instructions) is part of every evaluation. The result is a learning card in plain
  language; approval is refused while an objection is unanswered.
* Consequences: improvement is gradual, measured and reversible (the previous harness stays registered); the
  right to erasure is kept, because no weights memorize records. Fine-tuning a local model would need the same
  cycle plus retraining on erasure, and is out of scope. With few cases every figure is descriptive.
