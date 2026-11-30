# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The three feed modes on the running case (illustrative; `seamwise feed demo`).

* The depot's maintenance system exports the weekly median work-order closing time into a locker
  (semi-automatic); the file also carries a column the contract does not declare, a duplicate, a missing value and
  an impossible value. The accepted series is the one of Section 2.3 and fires rule (b).
* An allow-listed price series feeds the macro-socioeconomic layer; two news items arrive, one from an
  allow-listed publisher (a candidate event the sponsor declares) and one from a publisher outside the list.
* The autonomy ladder: three clean cycles and the sponsor's approval move a manual feed up; one discrepancy
  moves it back down.
Every value, publisher item and date is synthetic."""

from __future__ import annotations

import json
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from ..ai.oversight import GovernanceDecision
from ..audit import AuditLog
from ..model import Archetype
from ..monitoring import trigger
from ..running_case import CATALYST
from ..security.governance import Grant, Profile, Registry
from .autonomy import FeedState, reconcile
from .contract import Channel, DataContract, FieldSpec, Mode
from .etl import coverage, values_in_order
from .external import AllowList, ExternalSource, decide, declared_event, propose
from .locker import Locker

TENANT = "DEPOT"
T0 = datetime(2026, 3, 24, 8, 0, tzinfo=timezone.utc)

WORK_ORDERS = DataContract(
    contract_id="FEED-WO-CLOSE",
    catalyst=CATALYST.indicator,
    source=CATALYST.source_system,
    owner=CATALYST.owner,
    layer=CATALYST.layer,
    mode=Mode.SEMIAUTOMATIC,
    channel=Channel.LOCKER,
    fields=(
        FieldSpec("observed_on", "date"),
        FieldSpec("value", "number", unit="h", minimum=0.0),
        FieldSpec("site", "text", required=False),
    ),
)
PRICES = DataContract(
    contract_id="FEED-PRICE-INDEX",
    catalyst="consumer price index, all items (illustrative values)",
    source="national statistics office (allow-listed)",
    owner="data steward",
    layer="macro_socioeconomic",
    mode=Mode.AUTOMATIC,
    channel=Channel.EXTERNAL,
    fields=(FieldSpec("observed_on", "date"), FieldSpec("value", "number", unit="index points")),
    window_utc=(2, 4),
    series_id="PRICE-INDEX-ALL",
)

EXPORT = (
    "observed_on,value,site,technician\n"
    "2026-03-02,12,North depot,A. Rivera\n"
    "2026-03-09,12,North depot,A. Rivera\n"
    "2026-03-12,-3,North depot,A. Rivera\n"
    "2026-03-16,48,North depot,L. Chen\n"
    "2026-03-16,50,North depot,L. Chen\n"
    "2026-03-23,48,North depot,L. Chen\n"
    "2026-03-30,,North depot,L. Chen\n"
)


def _registry() -> Registry:
    reg = Registry()
    for user, prof in (("officer-1", Profile.GOVERNANCE_OFFICER), ("sponsor-1", Profile.SPONSOR)):
        reg.bootstrap(
            Grant(
                user,
                TENANT,
                prof,
                frozenset({"*"}),
                "platform",
                "legal",
                T0 - timedelta(days=30),
                T0 + timedelta(days=150),
                True,
                "ref",
            )
        )
    return reg


def run() -> dict[str, Any]:
    reg = _registry()
    out: dict[str, Any] = {"note": "Illustrative: every value, item and date is synthetic."}

    # 1. semi-automatic: the source system's export job deposits into the locker; Seamwise reads only the locker
    with tempfile.TemporaryDirectory() as tmp:
        locker = Locker(
            Path(tmp) / "wo-close", WORK_ORDERS, frozenset({"export-job:maintenance"}), T0, T0 + timedelta(hours=2)
        )
        locker.deposit("export-job:maintenance", "wo_close_2026-03.csv", EXPORT.encode(), T0 + timedelta(minutes=5))
        try:
            locker.deposit("someone-else", "extra.csv", b"observed_on,value\n", T0 + timedelta(minutes=6))
            refused = "no"
        except PermissionError as e:
            refused = str(e)
        (batch,) = locker.read("feed:FEED-WO-CLOSE", at=T0 + timedelta(minutes=10))
    series = values_in_order(batch.accepted)
    fired = trigger(CATALYST, series, Archetype.HIGH_CHANGE)
    out["locker"] = {
        **batch.report(),
        "deposit_by_unknown_party": refused,
        "series_h": series,
        "trigger": {"fired": fired.fired, "rule": fired.rule},
    }

    # 2. external: allow-listed series and items; candidates wait for the sponsor
    allow = AllowList(TENANT, reg)
    allow.add(
        ExternalSource(
            "stats-office",
            "National statistics office",
            "stats.example.gov",
            "macro_socioeconomic",
            ("PRICE-INDEX-ALL",),
            "sponsor-1",
            "officer-1",
        ),
        T0,
    )
    allow.add(
        ExternalSource(
            "official-gazette",
            "Official gazette",
            "gazette.example.gov",
            "macro_political",
            (),
            "sponsor-1",
            "officer-1",
        ),
        T0,
    )
    prices = allow.ingest_series(
        PRICES,
        [
            {"observed_on": "2025-12-01", "value": "100.0"},
            {"observed_on": "2026-01-01", "value": "100.4"},
            {"observed_on": "2026-02-01", "value": "100.9"},
        ],
        at=T0,
    )
    cands, rejected = propose(
        allow,
        [
            {
                "url": "https://gazette.example.gov/notice/123",
                "title": "Proposed rule on maintenance record-keeping",
                "published_on": "2026-03-20",
            },
            {
                "url": "https://some-blog.example.net/post",
                "title": "Rumor about a merger",
                "published_on": "2026-03-21",
            },
        ],
    )
    declared = decide(allow, cands[0], "sponsor-1", True, "affects the approval workflow under review", T0)
    out["external"] = {
        "series": prices.report(),
        "candidates": [{"title": c.title, "status": c.status} for c in cands],
        "rejected": rejected,
        "declared_by_sponsor": declared.status,
        "trigger": trigger(CATALYST, [], Archetype.HIGH_CHANGE, declared_event=declared_event(declared)).rule,
    }

    # 3. autonomy ladder: the three validating instances set the ceiling first (12.8), then a manual feed
    #    earns the semi-automatic mode, and a discrepancy moves it back
    charter = GovernanceDecision(
        {},
        governing_body="Board",
        chief_executive="CEO",
        technology_lead="CIO",
        consulted={"legal": "Legal rep", "operations": "COO", "finance": "CFO"},
        minutes_ref="board-minutes-2026-01",
        decided_on=date(2026, 1, 2),
        max_feed_mode="semiautomatic",
    )
    with tempfile.TemporaryDirectory() as tmp:
        # Every move up or down the ladder is written to the hash-chained log, which is the point of
        # the exercise: autonomy is granted on record or it is not granted.
        state = FeedState(WORK_ORDERS.with_mode(Mode.MANUAL, Channel.LOCKER), log=AuditLog(Path(tmp) / "feeds.jsonl"))
        for k in range(3):
            d0 = date(2026, 1, 5) + timedelta(weeks=k)
            state.record(reconcile({d0: 12.0}, {d0: 12.0}, d0))
        state.promote(reg, TENANT, "sponsor-1", at=T0, charter=charter)
        state.record(reconcile({date(2026, 3, 30): 30.0}, {date(2026, 3, 30): 36.0}, date(2026, 3, 30)))
        recorded = [
            {k: e[k] for k in ("seq", "event", "actor")}
            for e in (json.loads(x) for x in (Path(tmp) / "feeds.jsonl").read_text().splitlines() if x.strip())
        ]
    out["autonomy"] = {
        "history": state.history,
        "audit_entries": recorded,
        "mode_now": state.mode.value,
        "ceiling": charter.max_feed_mode,
        "contract_version": state.contract.version,
    }

    # 4. coverage: is the monitoring blind where it believes it is watching?
    out["coverage"] = coverage(
        [WORK_ORDERS, PRICES],
        {"FEED-WO-CLOSE": date(2026, 3, 23), "FEED-PRICE-INDEX": date(2025, 8, 1)},
        date(2026, 3, 24),
    )
    return out
