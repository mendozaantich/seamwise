# ADR 0011 — Data feeds under contracts, with an autonomy ladder and allow-listed external sources

* Status: accepted (v1.3.0)
* Context: monitoring is only as realistic as the way observations arrive. Giving the software broad read access
  to servers, ERP, CMMS or CRM systems, or free access to the internet, would widen the attack surface, break the
  traceability that data quality requires (Table 13.4) and flood the trigger rule with noise. Restricting feeds
  too much risks the opposite failure: a filtered, poorer picture that biases the analysis.
* Decision: every catalyst has a data contract that declares source, fields, units, data class, layer, mode and
  channel. Seamwise receives or reads only what a contract declares, through one of four channels: a form, a
  controlled locker (named depositors, time-limited, append-only, contained), a read-only connector scoped to the
  declared fields and limited to a reading window, or an allow-listed external series. Filtering is by field,
  never by value; rows that fail a check are quarantined with their reason instead of being dropped; restricted
  fields must arrive encrypted. External news never triggers: it becomes a candidate event the sponsor declares or
  dismisses with a reason. Feeds climb an autonomy ladder (manual → semi-automatic → automatic) only after
  consecutive reconciled cycles and the sponsor's approval (plus the governance and security officer's for the
  automatic mode), and step down at the first discrepancy. A coverage report shows where monitoring is blind.
* Consequences: an organization starts manually and earns automation with evidence; integration work is limited to
  exporting declared fields or exposing a scoped view, never to opening a system. The core package performs no
  network access: an installation fetches with its own client and passes the result through the allow-list and
  the contract. Connectors to real systems and their validation on real data remain milestone 7 (Table 15.2).
