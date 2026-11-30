# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Autonomy ladder of a feed (framework v1.7, Section 12.7; SOP-01 step 6).

Autonomy is earned with evidence, as AI assistance moves from shadow to assisted (12.3): a feed starts manual;
after PROMOTE_AFTER consecutive cycles reconciled without discrepancy against the source of record it may move
one step up, with the sponsor's approval (and also the governance and security officer's for the automatic
mode). Any discrepancy moves it one step down at once. Autonomy covers collecting and computing, never deciding:
the trigger rule, the bands and every sign-off stay as they are."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timezone

from ..ai.oversight import GovernanceDecision
from ..audit import AuditLog
from ..errors import AccessDenied, ValidationError
from ..security.governance import Profile, Registry
from .contract import LADDER, Channel, DataContract, Mode

PROMOTE_AFTER = 3  # illustrative, like every number in the framework; set in the pilot
TOLERANCE = 0.005  # relative difference accepted as rounding when reconciling


@dataclass(frozen=True)
class Reconciliation:
    cycle_end: date
    matched: int
    mismatched: tuple[str, ...]  # dates whose value differs from the source of record
    missing: tuple[str, ...]  # dates in the source of record the feed did not bring
    spurious: tuple[str, ...] = ()  # dates the feed brought that the source of record does not have

    @property
    def clean(self) -> bool:
        return not self.mismatched and not self.missing and not self.spurious


def reconcile(feed: Mapping[date, float], record: Mapping[date, float], cycle_end: date) -> Reconciliation:
    """Compare what the feed loaded with the source of record for the same dates (a sample check by a person).

    Three ways to fail, not two: a date the feed did not bring (`missing`), a value that differs
    (`mismatched`), and a date the feed brought that the source of record does not have (`spurious`).
    The third matters most: an invented observation is exactly what can cross a band and fire the trigger
    rule, and a feed that only ever adds data would otherwise reconcile clean and earn autonomy. Only the
    span the source of record covers is judged, so a legitimate later reading is not called spurious."""
    mism, miss, ok = [], [], 0
    for d, v in sorted(record.items()):
        if d not in feed:
            miss.append(d.isoformat())
        elif abs(feed[d] - v) > TOLERANCE * max(abs(v), 1e-9):
            mism.append(d.isoformat())
        else:
            ok += 1
    extra: list[str] = []
    if record:
        first, last = min(record), max(record)
        extra = [d.isoformat() for d in sorted(feed) if d not in record and first <= d <= last]
    return Reconciliation(cycle_end, ok, tuple(mism), tuple(miss), tuple(extra))


@dataclass
class FeedState:
    contract: DataContract
    clean_cycles: int = 0
    history: list[dict[str, str]] = field(default_factory=list)
    log: AuditLog | None = None
    """Where mode changes are recorded. `history` is a plain list held in memory: useful to read back
    within a run, worth nothing as evidence, because anything holding the object can rewrite it. A move
    up or down the ladder is a change in how much the organization lets the feed do on its own, so it
    belongs in the hash-chained log (12.7; 12.8). `promote` refuses without one."""

    @property
    def mode(self) -> Mode:
        return self.contract.mode

    def _record_mode_change(self, event: str, actor: str, when: str, detail: dict[str, object]) -> None:
        if self.log is not None:
            self.log.append(event, actor=actor, sim_time=when, detail=detail)

    def record(self, r: Reconciliation) -> None:
        if r.clean:
            self.clean_cycles += 1
            self.history.append({"cycle": r.cycle_end.isoformat(), "event": "reconciled", "mode": self.mode.value})
            return
        self.clean_cycles = 0
        i = LADDER.index(self.mode)
        if i > 0:
            down = LADDER[i - 1]
            external = self.contract.channel is Channel.EXTERNAL
            self.contract = self.contract.with_mode(down, Channel.EXTERNAL if external else Channel.LOCKER)
        event = "discrepancy: one step down" if i > 0 else "discrepancy: stays manual"
        self.history.append({"cycle": r.cycle_end.isoformat(), "event": event, "mode": self.mode.value})
        if i > 0:
            # A step down is a consequence of the data, not a decision, so it never refuses for want of
            # a log — but where there is one it is recorded, or the trail would show a feed in a mode
            # nothing explains.
            self._record_mode_change(
                "feed_demoted",
                actor="reconciliation",
                when=r.cycle_end.isoformat(),
                detail={
                    "source": self.contract.source,
                    "from": LADDER[i].value,
                    "to": self.mode.value,
                    "reason": event,
                    "mismatched": list(r.mismatched),
                    "missing": list(r.missing),
                    "spurious": list(r.spurious),
                },
            )

    def promote(
        self,
        registry: Registry,
        tenant: str,
        sponsor: str,
        officer: str = "",
        channel: Channel | None = None,
        window_utc: tuple[int, int] | None = None,
        at: datetime | None = None,
        charter: GovernanceDecision | None = None,
    ) -> DataContract:
        """`charter` is required: no step up the ladder without the decision of the three validating
        instances. The parameter keeps its position for compatibility, but None is refused."""
        t = at or datetime.now(timezone.utc)
        if self.log is None:
            raise AccessDenied(
                "a move up the ladder is a governance decision and has to leave a record: attach an "
                "AuditLog to this feed before promoting it (12.7; 12.8)"
            )
        if charter is None:
            raise AccessDenied(
                "the three validating instances set the highest feed mode before any automation is enabled "
                "(12.8; SOP-13 step 2); pass their decision as `charter`"
            )
        i = LADDER.index(self.mode)
        if i == len(LADDER) - 1:
            raise ValidationError("the feed is already automatic")
        if self.clean_cycles < PROMOTE_AFTER:
            raise ValidationError(
                f"{self.clean_cycles} reconciled cycles; {PROMOTE_AFTER} in a row are needed to move up"
            )
        if sponsor not in registry.holders(tenant, Profile.SPONSOR, t):
            raise AccessDenied("the sponsor approves every move up the ladder")
        up = LADDER[i + 1]
        if LADDER.index(up) > LADDER.index(Mode(charter.max_feed_mode)):
            raise AccessDenied("above the highest feed mode set by the three validating instances (12.8)")
        if up is Mode.AUTOMATIC:
            if officer not in registry.holders(tenant, Profile.GOVERNANCE_OFFICER, t) or officer == sponsor:
                raise AccessDenied("the automatic mode also needs the governance and security officer")
            channel = channel or (Channel.EXTERNAL if self.contract.channel is Channel.EXTERNAL else Channel.CONNECTOR)
            if window_utc is None and self.contract.window_utc is None:
                raise ValidationError("the automatic mode needs a reading window")
        self.contract = self.contract.with_mode(up, channel, window_utc)
        self.clean_cycles = 0
        self.history.append({"cycle": t.date().isoformat(), "event": f"promoted by {sponsor}", "mode": up.value})
        self._record_mode_change(
            "feed_promoted",
            actor=sponsor,
            when=t.isoformat(),
            detail={
                "source": self.contract.source,
                "from": LADDER[i].value,
                "to": up.value,
                "tenant": tenant,
                "sponsor": sponsor,
                "officer": officer,          # empty below the automatic mode, which needs no officer
                "clean_cycles": PROMOTE_AFTER,
                "ceiling": charter.max_feed_mode,
                # the minutes are what ties this entry back to the signed decision
                "charter_minutes": charter.minutes_ref,
                "charter_decided_on": charter.decided_on.isoformat(),
                "channel": self.contract.channel.value,
                "window_utc": list(self.contract.window_utc) if self.contract.window_utc else None,
            },
        )
        return self.contract
