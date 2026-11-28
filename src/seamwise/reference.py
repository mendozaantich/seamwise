# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Agreed reference lines (framework v1.7, Section 2.4; optional, outside the rule set).

A reference line is a value the organization agrees in advance on an indicator or a measure, so that the
people responsible see, on the same chart, when a situation approaches or crosses a level at which they
committed to act. It is NOT part of the rule set: it never changes a band, a criterion or a verdict.
A crossing produces a notice for named roles; opening Phase 2 still requires the trigger rule or a declared
event (Section 2.3).

Two levels:
  raw  - catalysts and indicators in their own unit (hours, % of budget, defect rate). Statistical lines,
         targets, contractual limits and sigma levels are allowed here.
  band - the five measures on the ordinal 1-5 scale. Only a tolerance expressed as a band is allowed,
         because bands are ordinal (no mean, percentile or sigma level of a band).
Four kinds: statistical (voice of the process), target, tolerance, contractual (voice of the customer).
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from datetime import date
from enum import Enum

from .errors import ValidationError
from .model import Measure

MAX_LINES_PER_CHART = 3


class Level(str, Enum):
    RAW = "raw"
    BAND = "band"


class Kind(str, Enum):
    STATISTICAL = "statistical"  # describes the process: median, percentile, control limit
    TARGET = "target"  # performance goal
    TOLERANCE = "tolerance"  # highest acceptable level, agreed (risk tolerance)
    CONTRACTUAL = "contractual"  # SLA, contract, regulation


class Statistic(str, Enum):
    MEDIAN = "median"
    PERCENTILE = "percentile"
    CONTROL_LIMIT = "control_limit"  # median + k * 1.4826 * MAD, on the log scale for skewed data (3.3)
    MEAN = "mean"  # only for indicators declared symmetric (Section 3.3 uses the median for Time and Cost)


class Direction(str, Enum):
    ABOVE = "above"  # crossing = value rises above the line
    BELOW = "below"  # crossing = value falls below the line


@dataclass(frozen=True)
class Agreement:
    approved_by: str  # role that signs (the sponsor, per SOP-01)
    on: date
    source: str  # minutes, SLA, contract, regulation


@dataclass(frozen=True)
class ReferenceLine:
    line_id: str
    unit: str
    level: Level
    target: str  # indicator name (raw) or measure value (band)
    kind: Kind
    direction: Direction
    agreement: Agreement
    notify: tuple[str, ...]  # roles (RACI names) to be notified on a crossing
    action: str  # what the notified roles do; a line without an action is not registered
    effective_from: date
    effective_to: date | None = None
    version: int = 1
    value: float | None = None  # fixed value (raw unit) or band 1-5 (band level)
    statistic: Statistic | None = None
    percentile: float | None = None  # 0-100, with Statistic.PERCENTILE
    k: float | None = None  # with Statistic.CONTROL_LIMIT
    symmetric_indicator: bool = False  # must be True to allow Statistic.MEAN
    sigma_level: float | None = None  # raw defect rates only; shown as a label, converted outside the rule set
    may_declare_event: bool = False  # the sponsor may add a crossing to the declared-event list (2.3)
    label: str = ""

    def __post_init__(self) -> None:
        if not self.notify or not self.action.strip():
            raise ValidationError(f"{self.line_id}: a reference line needs roles to notify and an action")
        if self.effective_to and self.effective_to < self.effective_from:
            raise ValidationError(f"{self.line_id}: effective_to precedes effective_from")
        if self.level is Level.BAND:
            if self.kind is not Kind.TOLERANCE:
                raise ValidationError(f"{self.line_id}: on the band level only a tolerance is allowed")
            if self.target not in {m.value for m in Measure}:
                raise ValidationError(f"{self.line_id}: unknown measure {self.target!r}")
            if self.value is None or self.value not in (1, 2, 3, 4, 5):
                raise ValidationError(f"{self.line_id}: a band tolerance is a whole band 1-5")
            if self.statistic or self.sigma_level is not None:
                raise ValidationError(f"{self.line_id}: bands are ordinal; no statistic or sigma level on bands")
        if self.kind is Kind.STATISTICAL:
            if self.statistic is None:
                raise ValidationError(f"{self.line_id}: a statistical line names its statistic")
            if self.statistic is Statistic.MEAN and not self.symmetric_indicator:
                raise ValidationError(f"{self.line_id}: the mean is allowed only for an indicator declared symmetric")
            if self.statistic is Statistic.PERCENTILE and not (self.percentile and 0 < self.percentile < 100):
                raise ValidationError(f"{self.line_id}: percentile must be between 0 and 100")
            if self.statistic is Statistic.CONTROL_LIMIT and not self.k:
                raise ValidationError(f"{self.line_id}: a control limit needs k")
        elif self.value is None:
            raise ValidationError(f"{self.line_id}: a {self.kind.value} line needs an agreed value")

    def in_force(self, on: date) -> bool:
        return self.effective_from <= on and (self.effective_to is None or on <= self.effective_to)

    def resolve(self, history: list[float] | None = None) -> float:
        """The value drawn on the chart. Statistical lines are computed from routine history (not incidents)."""
        if self.kind is not Kind.STATISTICAL:
            return float(self.value)  # type: ignore[arg-type]
        if not history or len(history) < 2:
            raise ValidationError(f"{self.line_id}: a statistical line needs routine history")
        if self.statistic is Statistic.MEDIAN:
            return statistics.median(history)
        if self.statistic is Statistic.MEAN:
            return statistics.fmean(history)
        if self.statistic is Statistic.PERCENTILE:
            return statistics.quantiles(history, n=100, method="inclusive")[round(self.percentile) - 1]  # type: ignore[arg-type]
        import math

        logs = [math.log(x) for x in history if x > 0]
        med = statistics.median(logs)
        mad = statistics.median(abs(x - med) for x in logs)
        return math.exp(med + self.k * 1.4826 * mad)  # type: ignore[operator]


@dataclass(frozen=True)
class Crossing:
    """A notice, not a decision: who must be told, that the line was crossed, and what they agreed to do."""

    line_id: str
    version: int
    observed_on: date
    value: float
    line_value: float
    notify: tuple[str, ...]
    action: str
    may_declare_event: bool


def crossings(
    line: ReferenceLine,
    series: list[tuple[date, float]],
    history: list[float] | None = None,
) -> list[Crossing]:
    """First observation of each excursion beyond the line, using only the version in force on that date."""
    out: list[Crossing] = []
    lv = line.resolve(history)
    beyond_prev = False
    for on, v in series:
        if not line.in_force(on):
            beyond_prev = False
            continue
        beyond = v > lv if line.direction is Direction.ABOVE else v < lv
        if beyond and not beyond_prev:
            out.append(
                Crossing(line.line_id, line.version, on, v, lv, line.notify, line.action, line.may_declare_event)
            )
        beyond_prev = beyond
    return out


def chart_lines(lines: list[ReferenceLine], target: str, on: date) -> list[ReferenceLine]:
    """Lines to draw on one chart on a given date: in force, one version each, at most three."""
    live = [ln for ln in lines if ln.target == target and ln.in_force(on)]
    if len(live) > MAX_LINES_PER_CHART:
        raise ValidationError(f"{target}: {len(live)} lines in force; at most {MAX_LINES_PER_CHART} per chart")
    return live


@dataclass(frozen=True)
class ReferenceSet:
    """Versioned set of lines for a unit; its fingerprint goes into the panel sheet (Annex B.3)."""

    unit: str
    lines: tuple[ReferenceLine, ...] = field(default_factory=tuple)

    def fingerprint(self) -> str:
        import hashlib
        import json

        rows = sorted((ln.line_id, ln.version, ln.kind.value, ln.level.value, ln.target, ln.value) for ln in self.lines)
        return hashlib.sha256(json.dumps(rows, default=str).encode()).hexdigest()


__all__ = [
    "MAX_LINES_PER_CHART",
    "Agreement",
    "Crossing",
    "Direction",
    "Kind",
    "Level",
    "ReferenceLine",
    "ReferenceSet",
    "Statistic",
    "chart_lines",
    "crossings",
]
