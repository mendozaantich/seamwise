# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Self-audit of the framework (framework v1.7, Section 13.5). It reports; it never corrects.

Three loops, each automated only as far as it can be without the system confirming itself:

1. Integrity (fully automatic): the canonical rule set and SOP pack match their digests; the sizing
   invariants hold on the running case (effective band >= composite base band, <= 5; the criticality
   floor implies band >= 4 and Deep Mode); the portfolio never places a floor case below a non-floor one;
   optionally, an audit log and a panel archive verify their hash chains.
2. Data quality (computed automatically, judged by people): six characteristics of ISO/IEC 25012 checked
   on a history file -- completeness, accuracy (syntactic: types, ranges, units), consistency,
   currentness, credibility (origin of each measure: measured, estimated or assumed) and traceability.
3. Calibration (computed automatically, decided by people): calibration error (KPI 4), recurrence rate
   (KPI 6) and reorder rate (KPI 12), each with its sample size and a 95 % Wilson interval. Below 30
   closed events the result is marked "insufficient sample" (Section 3.3, SOP-05).

Validity and bias (does the rule set describe reality?) cannot be audited by the system itself: the report
only lists what independent reviewers must look at (Table 13.2). Every finding is addressed to a RACI role.
Nothing in this module changes a band, a rule, a record or a threshold."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

MIN_SAMPLE = 30  # Section 3.3 and SOP-05: no calibration claim below 30 events
MEASURES = ("time", "cost", "impact", "reach", "reversibility")
ORIGINS = ("measured", "estimated", "assumed")
# Monitoring frequency per ecosystem layer (Table 2.1), in hours: micro-operational daily, meso-organizational
# weekly, macro-business monthly (30 days), macro-socioeconomic and macro-political quarterly (90 days).
LAYER_HOURS = {"micro": 24.0, "meso": 168.0, "macro": 720.0, "macro_socioeconomic": 2160.0, "macro_political": 2160.0}
REQUIRED = ("record", "opened", "layer", "effective_band", "source", "recorded_by", "last_observation", "origin")
# Illustrative thresholds; each organization sets its own in the pilot (Section 13.2).
DEFAULT_THRESHOLDS = {
    "completeness": 0.95,
    "accuracy": 0.95,
    "consistency": 0.98,
    "currentness": 0.90,
    "traceability": 0.95,
}


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95 % Wilson score interval for a proportion k/n (Wilson, 1927). Behaves well for small n."""
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (round(max(0.0, centre - half), 3), round(min(1.0, centre + half), 3))


@dataclass(frozen=True)
class Finding:
    loop: str  # integrity | data_quality | calibration | validity
    check: str
    status: str  # ok | below_threshold | insufficient_sample | broken | info
    value: float | None = None
    n: int = 0
    interval: tuple[float, float] | None = None
    detail: str = ""
    role: str = ""  # RACI role the finding is addressed to


@dataclass
class Report:
    findings: list[Finding] = field(default_factory=list)

    @property
    def integrity_ok(self) -> bool:
        return not any(f.status == "broken" for f in self.findings)

    def to_json(self) -> str:
        return json.dumps(
            {"integrity_ok": self.integrity_ok, "findings": [asdict(f) for f in self.findings]},
            ensure_ascii=False,
            indent=2,
        )


# --------------------------------------------------------------------------- loop 1: integrity
def integrity(audit_log: str | Path | None = None, panel_archive: str | Path | None = None) -> list[Finding]:
    from .errors import RulesetIntegrityError
    from .portfolio import rank, running_case_portfolio
    from .ruleset import canonical
    from .running_case import A, B, C, D, E
    from .sizing import size
    from .sop import canonical_pack

    out: list[Finding] = []

    def add(check: str, ok: bool, detail: str = "", role: str = "data_steward") -> None:
        out.append(Finding("integrity", check, "ok" if ok else "broken", detail=detail, role=role))

    try:
        rs = canonical()
        add("rule set digest", rs.canonical, rs.sha256[:12])
    except RulesetIntegrityError as exc:
        add("rule set digest", False, str(exc))
    try:
        pk = canonical_pack()
        add("SOP pack digest", pk.canonical, pk.sha256[:12])
    except RulesetIntegrityError as exc:
        add("SOP pack digest", False, str(exc))
    bad = []
    for x in (A, B, C, D, E):
        r = size(x)
        if not (r.composite_base_band <= r.effective_band <= 5):
            bad.append(f"{x.problem_id}: effective band outside [composite, 5]")
        if r.criticality_floor_applied and not (r.effective_band >= 4 and r.deep_mode_mandatory):
            bad.append(f"{x.problem_id}: floor without band >= 4 and Deep Mode")
    add("sizing invariants (running case)", not bad, "; ".join(bad))
    ranked = rank(running_case_portfolio())
    floors = [r.item.criticality_floor for r in ranked]
    add("portfolio: floor cases never below non-floor", floors == sorted(floors, reverse=True))
    if audit_log is not None:
        from .audit import verify

        ok, n, msg = verify(audit_log)
        add("audit log hash chain", ok, f"{n} entries; {msg}")
    if panel_archive is not None:
        from .panel.archive import verify as verify_archive

        ok, n, msg = verify_archive(panel_archive)
        add("panel archive hash chain", ok, f"{n} snapshots; {msg}")
    return out


# --------------------------------------------------------------------------- loop 2: data quality
def _date(v: Any) -> date | None:
    if not isinstance(v, str):
        return None
    try:
        return datetime.fromisoformat(v).date() if "T" in v else date.fromisoformat(v)
    except ValueError:
        return None


def _band(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 5


def _accurate(r: Mapping[str, Any]) -> bool:
    # The record id is checked here and not only by `completeness`, because `not in (None, "")`
    # is an equality test: an id that parsed as an empty array or an empty object passed it and
    # counted as present. A record whose identifier is a container has no identifier.
    if not isinstance(r.get("record"), str) or not r["record"]:
        return False
    if r.get("layer") not in LAYER_HOURS or not _band(r.get("effective_band")):
        return False
    if _date(r.get("opened")) is None or _date(r.get("last_observation")) is None:
        return False
    if r.get("closed") is not None and _date(r.get("closed")) is None:
        return False
    if r.get("realized_band") is not None and not _band(r.get("realized_band")):
        return False
    origin = r.get("origin")
    return isinstance(origin, Mapping) and set(origin) == set(MEASURES) and all(v in ORIGINS for v in origin.values())


def _consistent(r: Mapping[str, Any]) -> bool:
    o, c = _date(r.get("opened")), _date(r.get("closed"))
    if o and c and c < o:
        return False
    if r.get("criticality_floor") and isinstance(r.get("effective_band"), int) and r["effective_band"] < 4:
        return False
    # a realized band only exists for a closed record
    return not (r.get("realized_band") is not None and r.get("closed") is None)


def data_quality(
    records: Sequence[Mapping[str, Any]], today: date, thresholds: Mapping[str, float] | None = None
) -> list[Finding]:
    th = {**DEFAULT_THRESHOLDS, **(thresholds or {})}
    n = len(records)
    out: list[Finding] = []

    def share(check: str, k: int, total: int, role: str, detail: str = "") -> None:
        v = round(k / total, 3) if total else 0.0
        lim = th.get(check)
        status = "info" if lim is None else ("ok" if total and v >= lim else "below_threshold")
        out.append(Finding("data_quality", check, status, v, total, wilson(k, total), detail, role))

    # Only ids that can be compared take part in the duplicate count: `set(ids)` raised
    # `TypeError: unhashable type` on a record whose id parsed as an array or an object, from
    # inside the one number in this report that counts duplicates -- a report whose whole purpose
    # is to surface records exactly like that one. Such an id is reported by `accuracy` instead,
    # and claiming two of them are duplicates of each other would need a canonical form the
    # framework does not define.
    ids = [r.get("record") for r in records if not isinstance(r.get("record"), (list, dict, set))]
    dup = len(ids) - len(set(ids))
    share(
        "completeness",
        sum(all(r.get(f) not in (None, "") for f in REQUIRED) for r in records),
        n,
        "analyst",
        "required: " + ", ".join(REQUIRED),
    )
    share("accuracy", sum(_accurate(r) for r in records), n, "analyst", "types, ranges and units per schema")
    share(
        "consistency",
        sum(_consistent(r) for r in records) - dup,
        n,
        "analyst",
        f"cross-field rules; {dup} duplicate ids",
    )
    open_recs = [r for r in records if r.get("closed") is None]
    cur = 0
    for r in open_recs:
        last, lay = _date(r.get("last_observation")), LAYER_HOURS.get(str(r.get("layer")))
        if last and lay and (today - last).days * 24 <= 2 * lay:
            cur += 1
    share("currentness", cur, len(open_recs), "unit_owner", "open records observed within two cycles of their layer")
    measured = total = 0
    for r in records:
        origin = r.get("origin")
        if isinstance(origin, Mapping):
            total += len(origin)
            measured += sum(v == "measured" for v in origin.values())
    share("credibility (measured share)", measured, total, "analyst", "measured vs estimated or assumed")
    share(
        "traceability",
        sum(bool(r.get("source")) and bool(r.get("recorded_by")) and bool(r.get("recorded_at")) for r in records),
        n,
        "data_steward",
        "source, recorder and recording time",
    )
    return out


# --------------------------------------------------------------------------- loop 3: calibration
def calibration(records: Sequence[Mapping[str, Any]]) -> list[Finding]:
    closed = [r for r in records if r.get("closed") is not None and _band(r.get("realized_band"))]
    out: list[Finding] = []

    def kpi(check: str, k: int, total: int, role: str, detail: str) -> None:
        status = "insufficient_sample" if total < MIN_SAMPLE else "info"
        v = round(k / total, 3) if total else None
        out.append(Finding("calibration", check, status, v, total, wilson(k, total), detail, role))

    kpi(
        "calibration error (KPI 4)",
        sum(abs(r["effective_band"] - r["realized_band"]) > 1 for r in closed if _band(r.get("effective_band"))),
        len(closed),
        "sponsor",
        "closed events whose predicted and realized effective band differ by more than one",
    )
    rec = [r for r in closed if isinstance(r.get("recurred"), bool)]
    kpi(
        "recurrence rate (KPI 6)", sum(r["recurred"] for r in rec), len(rec), "sponsor", "closed problems that reappear"
    )
    reo = [r for r in records if isinstance(r.get("reordered"), bool)]
    kpi(
        "reorder rate (KPI 12)",
        sum(r["reordered"] for r in reo),
        len(reo),
        "sponsor",
        "portfolio order changed by a person",
    )
    return out


VALIDITY_NOTE = Finding(
    "validity",
    "rule validity and bias",
    "info",
    detail="Not auditable by the system itself: independent review, blind collision review, weighted kappa and "
    "replication (Table 13.2). The system lists the evidence; people outside the case decide.",
    role="reviewer",
)


def run(
    history: Sequence[Mapping[str, Any]] | None = None,
    today: date | None = None,
    *,
    audit_log: str | Path | None = None,
    panel_archive: str | Path | None = None,
    thresholds: Mapping[str, float] | None = None,
) -> Report:
    rep = Report(integrity(audit_log, panel_archive))
    if history is not None:
        rep.findings += data_quality(history, today or date.today(), thresholds)
        rep.findings += calibration(history)
    rep.findings.append(VALIDITY_NOTE)
    return rep


def synthetic_history(n_closed: int = 12, n_open: int = 4, today: date = date(2026, 3, 1)) -> list[dict[str, Any]]:
    """A small synthetic history (no real data) to demonstrate the report. Deliberately below 30 closed
    events, so calibration is marked as an insufficient sample, and with a few data-quality defects."""
    out: list[dict[str, Any]] = []
    for i in range(n_closed + n_open):
        closed = i < n_closed
        pred = 2 + i % 4
        out.append(
            {
                "record": f"S{i + 1:02d}",
                "opened": f"2026-01-{1 + i:02d}",
                "closed": f"2026-02-{1 + i:02d}" if closed else None,
                "layer": ("micro", "meso", "macro")[i % 3],
                "effective_band": pred,
                "realized_band": (min(5, pred + 2) if i in (0, 4) else pred) if closed else None,
                "criticality_floor": False,
                "source": "CMMS" if i != 5 else "",
                "recorded_by": "analyst",
                "recorded_at": f"2026-01-{1 + i:02d}T09:00:00",
                "last_observation": f"2026-02-{20 + i % 9:02d}",
                "origin": {m: ("measured" if m in ("time", "cost") else "estimated") for m in MEASURES},
                "recurred": (i == 2) if closed else None,
                "reordered": i in (1, 9),
            }
        )
    return out


def load_history(path: str | Path) -> list[dict[str, Any]]:
    """Read a history file: a JSON array of records.

    The file is whatever the person running the audit points at -- an export from a CMMS, a
    spreadsheet saved as JSON, another organization's extract -- so every way it can be wrong is
    answered by naming the file. `ValueError` rather than `json.JSONDecodeError`: a file saved in
    the machine's local encoding raises `UnicodeDecodeError`, an integer literal above CPython's
    4300-digit conversion limit raises a bare `ValueError`, and a path holding a NUL byte raises
    one from `Path` itself.
    """
    from .errors import ValidationError

    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValidationError(f"cannot read history {path}: {exc}") from exc
    except RecursionError as exc:
        # Version-dependent, so not something a caller can be asked to know: 3.12 and later parse
        # 3000 levels without recursing through Python frames and the file is refused below by its
        # shape instead, 3.10 and 3.11 raise here at about 1000. CI runs all four.
        raise ValidationError(f"history {path} is nested too deeply to read") from exc
    if not isinstance(data, list):
        raise ValidationError("history must be a JSON array of records")
    for i, rec in enumerate(data, start=1):
        # The array's shape was checked and its contents never were, so a JSON array of anything
        # at all was returned as a list of records. The failure then surfaced from inside the
        # report -- `AttributeError` from `r.get(...)` on a number, a string, null or a nested
        # array -- naming neither the file nor the record.
        if not isinstance(rec, dict):
            raise ValidationError(f"history {path}: record {i} is {type(rec).__name__}, not an object")
    return data


__all__ = [
    "DEFAULT_THRESHOLDS",
    "LAYER_HOURS",
    "MIN_SAMPLE",
    "Finding",
    "Report",
    "calibration",
    "data_quality",
    "integrity",
    "load_history",
    "run",
    "synthetic_history",
    "wilson",
]
