# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Epicenter portfolio prioritization (framework v1.7, Section 11.5).

Ranks concurrent case records with a lexicographic order of keys: each key only breaks ties left by the
keys before it, so no key is traded off against another and no weights are involved. This follows the
same logic as the composite band (the maximum, never a sum; Section 3.5) and avoids the known defects
of multiplied ordinal scores such as the FMEA risk priority number.

All keys come from data the framework already records; the rule creates no new measure:

    class   P1-P4, from the criticality floor, the effective band and the response gap; then
    1  criticality floor active (safety, regulatory or legal-compliance process)
    2  effective band (5 -> 1)
    3  response gap: required tier - actual tier, under-reaction only (Table 4.2)
    4  overdue review: time since the last review / review cadence of the band (Table 4.2)
    5  link to an open hybrid (the hybrid itself or one of its source problems)
    6  Reversibility base band, then Reach base band
    7  strategic tag set by the organization (optional)
    8  date opened (oldest first), then the record id, so the order is always total and reproducible

The order of the keys is fixed. An organization configures only thresholds (review cadence of bands
1-2, WIP limit) and the optional strategic tag. The rule recommends; a person decides: any reordering
is allowed with a recorded reason, a reorder that crosses a class needs the sponsor, and a case under
the criticality floor can never be placed below a case that is not.

The rule orders sized records; it never changes a band and is not part of the canonical rule set."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

from .errors import OverrideNotAuthorized, ValidationError

# Review cadence in hours by effective band, from Table 4.2 (daily, twice weekly, weekly). Bands 1-2
# are reviewed in the routine flow, so they have no cadence unless the organization sets one.
DEFAULT_CADENCE_HOURS: dict[int, float | None] = {5: 24.0, 4: 84.0, 3: 168.0, 2: None, 1: None}

CLASS_LABELS: dict[int, tuple[str, str]] = {
    1: ("Immediate", "Inmediata"),
    2: ("High", "Alta"),
    3: ("Medium", "Media"),
    4: ("Routine", "Rutinaria"),
}

# Key names, in order, used to explain which key placed one record above the next.
KEYS: tuple[tuple[str, str, str], ...] = (
    ("class", "priority class", "clase de prioridad"),
    ("floor", "criticality floor", "piso de criticidad"),
    ("band", "effective band", "banda efectiva"),
    ("gap", "response gap", "brecha de respuesta"),
    ("overdue", "overdue review", "revisión vencida"),
    ("hybrid", "link to an open hybrid", "vínculo con un híbrido abierto"),
    ("reversibility", "Reversibility", "Reversibilidad"),
    ("reach", "Reach", "Alcance"),
    ("tag", "strategic tag", "etiqueta estratégica"),
    ("opened", "date opened", "fecha de apertura"),
    ("record", "record id", "identificador del registro"),
)


@dataclass(frozen=True)
class Policy:
    """What an organization may configure. The order of the keys is not configurable."""

    cadence_hours: dict[int, float | None] = field(default_factory=lambda: dict(DEFAULT_CADENCE_HOURS))
    wip_limit: int = 3  # illustrative: cases in Phase 3 columns at once (Section 11.4)
    use_strategic_tag: bool = False

    def __post_init__(self) -> None:
        if isinstance(self.wip_limit, bool) or not isinstance(self.wip_limit, int) or self.wip_limit < 1:
            raise ValidationError("wip_limit must be a positive integer")
        for band in (3, 4, 5):
            if self.cadence_hours.get(band) != DEFAULT_CADENCE_HOURS[band]:
                raise ValidationError("the review cadence of bands 3-5 is set by Table 4.2")


@dataclass(frozen=True)
class Item:
    """One sized case record as the portfolio sees it."""

    record: str
    title: str
    stage: int
    effective_band: int
    criticality_floor: bool
    actual_tier: int
    hours_since_review: float
    hybrid_link: bool
    reversibility_band: int
    reach_band: int
    opened: str  # ISO date
    strategic_tag: int = 0  # 0 = none; higher first, only if the policy enables it
    owner: str = ""

    def __post_init__(self) -> None:
        for name in ("effective_band", "actual_tier", "reversibility_band", "reach_band"):
            v = getattr(self, name)
            if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= 5:
                raise ValidationError(f"{name} must be an integer 1-5")
        if not 1 <= self.stage <= 8:
            raise ValidationError("stage must be 1-8")
        if self.criticality_floor and self.effective_band < 4:
            raise ValidationError("the criticality floor implies an effective band of at least 4 (3.5)")
        if self.hours_since_review < 0:
            raise ValidationError("hours_since_review cannot be negative")

    @property
    def required_tier(self) -> int:
        return self.effective_band  # Table 4.2: the required tier equals the effective band

    @property
    def gap(self) -> int:
        """Levels of under-reaction (0 if congruent or over-reacting)."""
        return max(0, self.required_tier - self.actual_tier)


def priority_class(item: Item) -> int:
    """P1: criticality floor or effective band 5. Otherwise the band sets the class (4 -> P2, 3 -> P3,
    1-2 -> P4, since tiers 1 and 2 are both handled by the local owner) and an under-reaction raises it
    one class, never into P1, so that P1 stays reserved for the floor and for band 5."""
    if item.criticality_floor or item.effective_band == 5:
        return 1
    base = {4: 2, 3: 3, 2: 4, 1: 4}[item.effective_band]
    if item.gap > 0 and base > 2:
        base -= 1
    return base


def overdue_ratio(item: Item, policy: Policy | None = None) -> float:
    """Time since the last review divided by the band's cadence; above 1.0 the review is overdue."""
    cadence = (policy or Policy()).cadence_hours.get(item.effective_band)
    return round(item.hours_since_review / cadence, 2) if cadence else 0.0


@dataclass(frozen=True)
class Ranked:
    position: int
    priority_class: int
    item: Item
    gap: int
    overdue: float
    decided_by: str  # key that placed this record above the next one ("" for the last)


def _key(item: Item, policy: Policy) -> tuple[object, ...]:
    return (
        priority_class(item),
        -int(item.criticality_floor),
        -item.effective_band,
        -item.gap,
        -(1 if overdue_ratio(item, policy) > 1.0 else 0),
        -int(item.hybrid_link),
        -item.reversibility_band,
        -item.reach_band,
        -(item.strategic_tag if policy.use_strategic_tag else 0),
        item.opened,
        item.record,
    )


def rank(items: list[Item], policy: Policy | None = None, lang: str = "en") -> list[Ranked]:
    pol = policy or Policy()
    if len({i.record for i in items}) != len(items):
        raise ValidationError("record ids must be unique")
    ordered = sorted(items, key=lambda i: _key(i, pol))
    out: list[Ranked] = []
    for n, it in enumerate(ordered):
        why = ""
        if n + 1 < len(ordered):
            a, b = _key(it, pol), _key(ordered[n + 1], pol)
            k = next(j for j in range(len(a)) if a[j] != b[j])
            why = KEYS[k][1 if lang == "en" else 2]
        out.append(Ranked(n + 1, priority_class(it), it, it.gap, overdue_ratio(it, pol), why))
    return out


def next_to_enter(ranked: list[Ranked], in_phase3: set[str], policy: Policy | None = None) -> str | None:
    """Which waiting record enters the Phase 3 columns next. P1 records enter even when the WIP limit is
    reached (an expedite lane, as in Kanban classes of service); others wait for a free slot."""
    pol = policy or Policy()
    waiting = [r for r in ranked if r.item.record not in in_phase3 and r.item.stage <= 3]
    if not waiting:
        return None
    top = waiting[0]
    if top.priority_class == 1 or len(in_phase3) < pol.wip_limit:
        return top.item.record
    return None


@dataclass(frozen=True)
class Reorder:
    record: str
    from_position: int
    to_position: int
    crosses_class: bool
    user: str
    approved_by: str | None
    reason: str
    timestamp: str


def reorder(
    ranked: list[Ranked],
    record: str,
    to_position: int,
    user: str,
    reason: str,
    sponsor: str | None = None,
    now: datetime | None = None,
) -> tuple[list[Ranked], Reorder]:
    """A person may change the recommended order. The change is logged with its reason; crossing a class
    needs the sponsor, who cannot be the requester; a floor case can never go below a non-floor case."""
    if not user.strip() or not reason.strip():
        raise ValidationError("a reorder needs a user and a reason")
    if not 1 <= to_position <= len(ranked):
        raise ValidationError("position out of range")
    items = list(ranked)
    src = next((r for r in items if r.item.record == record), None)
    if src is None:
        raise ValidationError(f"unknown record {record}")
    items.remove(src)
    items.insert(to_position - 1, src)
    for n, r in enumerate(items):
        below = items[n + 1 :]
        if r.item.criticality_floor is False and any(x.item.criticality_floor for x in below):
            raise OverrideNotAuthorized("a case under the criticality floor cannot be placed below one that is not")
    lo = items.index(src)
    crosses = (lo > 0 and items[lo - 1].priority_class > src.priority_class) or (
        lo + 1 < len(items) and items[lo + 1].priority_class < src.priority_class
    )
    if crosses and not (sponsor and sponsor.strip()):
        raise OverrideNotAuthorized("a reorder that crosses a priority class needs sponsor approval")
    if crosses and sponsor and sponsor.strip() == user.strip():
        raise OverrideNotAuthorized("the requester cannot approve their own reorder")
    new = [Ranked(n + 1, r.priority_class, r.item, r.gap, r.overdue, "") for n, r in enumerate(items)]
    entry = Reorder(
        record,
        src.position,
        to_position,
        crosses,
        user.strip(),
        sponsor.strip() if sponsor else None,
        reason.strip(),
        (now or datetime.now(timezone.utc)).isoformat(),
    )
    return new, entry


def class_label(cls: int, lang: str = "en") -> str:
    return f"P{cls} · {CLASS_LABELS[cls][0 if lang == 'en' else 1]}"


def export(ranked: list[Ranked], fmt: str = "csv", lang: str = "en") -> str:
    rows = []
    for r in ranked:
        d = asdict(r.item)
        rows.append(
            {
                "position": r.position,
                "class": class_label(r.priority_class, lang),
                **d,
                "required_tier": r.item.required_tier,
                "gap": r.gap,
                "overdue_ratio": r.overdue,
                "decided_by": r.decided_by,
            }
        )
    if fmt == "json":
        return json.dumps(rows, ensure_ascii=False, indent=2)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


# Illustrative running case (Section 10) at stage 6, the moment of the Kanban board (Figure 17). Only
# C's actual tier (2) is stated in the document; the tiers of A, B and D and the review times are
# illustrative values chosen to show how the keys work.
_ILLUSTRATIVE = {
    # record: (actual tier, hours since last review, linked to open hybrid C, opened)
    "A": (4, 40.0, True, "2026-01-05"),
    "B": (3, 100.0, True, "2026-01-10"),
    "C": (2, 30.0, True, "2026-01-12"),
    "D": (3, 72.0, False, "2026-01-15"),
}


def running_case_portfolio(lang: str = "en") -> list[Item]:
    from .model import Measure
    from .panel.board import running_case_board
    from .running_case import A, B, C, D
    from .sizing import size

    inputs = {"A": A, "B": B, "C": C, "D": D}
    out = []
    for card in running_case_board(lang):
        r = size(inputs[card.record])
        tier, hrs, link, opened = _ILLUSTRATIVE[card.record]
        out.append(
            Item(
                record=card.record,
                title=card.title,
                stage=card.stage,
                effective_band=card.effective_band,
                criticality_floor=r.criticality_floor_applied,
                actual_tier=tier,
                hours_since_review=hrs,
                hybrid_link=link,
                reversibility_band=r.base_bands[Measure.REVERSIBILITY],
                reach_band=r.base_bands[Measure.REACH],
                opened=opened,
                owner=card.accountable,
            )
        )
    return out


__all__ = [
    "CLASS_LABELS",
    "DEFAULT_CADENCE_HOURS",
    "KEYS",
    "Item",
    "Policy",
    "Ranked",
    "Reorder",
    "class_label",
    "export",
    "next_to_enter",
    "overdue_ratio",
    "priority_class",
    "rank",
    "reorder",
    "running_case_portfolio",
]
