# Data feeds (v1.3.0) · Alimentación de datos

Framework v1.7, Section 12.7 and SOP-01. How observations reach the catalyst register (Section 2.3) without
giving Seamwise generic access to any system or to the internet.

## One rule for every mode
Each catalyst has a **data contract** (`schemas/data-contract.v0.schema.json`). Seamwise receives or reads only
what the contract declares. Filtering is by **field** (what is watched), never by **value**: an extreme
observation is kept; a physically impossible one (for example a negative duration) is quarantined.

| Mode | Who starts it | Channel | What Seamwise may do |
|---|---|---|---|
| Manual | A person | Form, or a file deposited in a locker | Read that locker only |
| Semi-automatic | The source system's export job | Locker; a person approves the batch | Read that locker only |
| Automatic | Seamwise, inside a reading window | Read-only connector scoped to the declared fields, or an allow-listed series | Read the declared fields only |

## Quarantine, not deletion
A row that fails a check (missing required field, wrong type, impossible value, duplicate date, restricted
field in clear) is kept in quarantine with its reason. The quarantine rate is a data-quality signal.

## External sources
Only sources on an allow-list approved by the sponsor and the governance and security officer. Declared series
(price indices, rates, regulatory series) feed the macro layers. News items become **candidate events**: they
trigger nothing until the sponsor declares them (rule d) or dismisses them, always with a reason.

## Autonomy ladder
A feed starts manual. After `PROMOTE_AFTER` (3, illustrative) consecutive cycles reconciled without discrepancy
against the source of record, it may move up one step with the sponsor's approval; the automatic mode also needs
the governance and security officer. Any discrepancy moves it one step down at once.

## Commands
```bash
seamwise feed demo                                   # the three modes on the running case (synthetic data)
seamwise feed check --contract examples/data-contract.json examples/feed.csv  # validate a file; exit 4 if rows were quarantined
```

`examples/data-contract.json` and `examples/feed.csv` are a working pair to start from. A contract's
`fields` must declare **`observed_on` (date)** and **`value` (number)**, whatever else it carries: the
schema states it in the description of `fields` and the loader enforces it, but JSON Schema validation
alone will not catch its absence, so it is worth knowing before writing one.
