# ADR 0013 — Controls hold on evidence, never on assertion

* Status: accepted (framework v1.7, software v1.6.0)
* Context: five findings closed on 2026-11-30 looked unrelated — a resumed session, a feed's mode, a
  replayed step, a cross-tenant signature, a rotated key — and shared one shape. In each, something the
  framework promises was recorded, verifiable and binding was in practice taken on trust: the digests a
  session opened under were written and never read back; a move up the autonomy ladder went only to a
  list held in memory; `state.json` outranked the hash-chained log in deciding which steps were done;
  the tenant a signature spoke for was read off the signature itself; and an envelope's algorithm field
  was carried but never checked. Each control looked present in the code and could be satisfied without
  the thing it was meant to require.
* Decision: where a control exists to require something, the code resolves it against the record that
  holds it, and refuses when there is none.
  - **Procedure.** A session resumes only under the SOP pack and rule set digests its `session_start`
    recorded, read back from the audit log rather than from the state file.
  - **Autonomy.** `FeedState.promote` refuses without an `AuditLog`: an unrecorded grant of autonomy is
    not a grant. A step down never refuses for want of one, because it follows from the data rather
    than from a decision, and blocking a safety response would cost more than the gap it closes.
  - **Completion.** The chained log decides which steps are done; `state.json` is a cache that may lag
    it, never the other way round.
  - **Identity.** `HybridSignOff.validate` resolves every signer's tenant, and every designee's
    delegator, against the `Registry`. This changed the method's signature, deliberately.
  - **Keys and algorithms.** The envelope's `alg` is verified and still never obeyed. Keys retired by a
    rotation stay available, so rotating does not make earlier records unreadable.
* Consequences: four of these are breaking changes to callers, and the alternative — a boundary that a
  caller can satisfy by declaring it satisfied — is not a boundary. The cost is that a deployment must
  now supply what the control needs: a log for a feed that will be promoted, a registry for a
  cross-tenant sign-off, the previous keys after a rotation. That cost is the control working.
  The rule generalizes to code not yet written: when a check reads a value from the thing it is
  checking, the check is decorative.
