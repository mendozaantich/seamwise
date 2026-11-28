# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Catalyst register and trigger rule (Section 2.3); variability reading (Section 4.3)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from statistics import mean, pstdev

from .calibration import CalibratedTable
from .errors import ValidationError
from .model import Archetype, Measure
from .ruleset import Ruleset, canonical
from .sizing import band_from_boundaries


@dataclass(frozen=True)
class Catalyst:
    indicator: str
    source_system: str
    owner: str
    baseline_median: float | None  # no registered baseline -> cannot trigger
    measure: Measure  # Time, Cost or Impact (the measure its values are banded on)
    cadence: str
    layer: str

    def __post_init__(self) -> None:
        if self.measure not in (Measure.TIME, Measure.COST, Measure.IMPACT):
            raise ValidationError("catalysts are banded on Time, Cost or Impact")


@dataclass(frozen=True)
class TriggerResult:
    fired: bool
    rule: str | None


def trigger(
    catalyst: Catalyst,
    observations: Sequence[float],
    archetype: Archetype,
    *,
    declared_event: str | None = None,
    calibrated: CalibratedTable | None = None,
    ruleset: Ruleset | None = None,
) -> TriggerResult:
    """Rules on the latest observations: (a) one at Band 4+ on Time or Cost; (b) two consecutive at
    Band 3+; (c) six consecutive strictly on the same side of the median (v1.1: a value equal to the
    median breaks the run); (d) a declared event."""
    if declared_event:
        return TriggerResult(True, f"d: declared event ({declared_event})")
    if catalyst.baseline_median is None or not observations:
        return TriggerResult(False, None)
    for v in observations:
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0:
            raise ValidationError(f"observations must be finite non-negative numbers, got {v!r}")
    rs = ruleset or canonical()
    cfg = rs.section("trigger_rule")
    table = rs.boundaries(catalyst.measure, archetype)
    bands = [calibrated.band(v) if calibrated else band_from_boundaries(v, table) for v in observations]
    if catalyst.measure in (Measure.TIME, Measure.COST) and bands[-1] >= cfg["single_band"]:
        return TriggerResult(True, "a: one observation at Band 4 or higher")
    k = cfg["consecutive_count"]
    if len(bands) >= k and all(b >= cfg["consecutive_band"] for b in bands[-k:]):
        return TriggerResult(True, "b: two consecutive observations at Band 3 or higher")
    run = observations[-cfg["run_length"] :]
    med = catalyst.baseline_median
    if len(run) == cfg["run_length"] and (all(v > med for v in run) or all(v < med for v in run)):
        return TriggerResult(True, "c: six consecutive observations on the same side of the median")
    return TriggerResult(False, None)


def rhythm(inter_arrival_times: Sequence[float], ruleset: Ruleset | None = None) -> str:
    """v1.1: rhythmic when CV <= 0.3 over >= 6 occurrences; fewer occurrences -> no classification."""
    cfg = (ruleset or canonical()).section("rhythm")
    if len(inter_arrival_times) < cfg["min_occurrences"]:
        return "insufficient data"
    m = mean(inter_arrival_times)
    if m <= 0:
        raise ValidationError("inter-arrival times must have a positive mean")
    return "rhythmic" if pstdev(inter_arrival_times) / m <= cfg["cv_limit"] else "disruptive"
