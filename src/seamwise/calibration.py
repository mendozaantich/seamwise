# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Robust calibration of Time and Cost (document v1.1, Section 3.3, Table 3.8).

v1.1 conventions: (a) observations at Band 4+ on the ARCHETYPE table are excluded (the calibrated
table cannot filter its own sample); (b) zero values are excluded (no logarithm) and always Band 1;
(c) band boundaries are lower-inclusive, as in the archetype tables; (d) the drift guard compares
the LOWER boundary of Band 3."""

from __future__ import annotations

import math
from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from statistics import median

from .errors import ValidationError
from .model import Archetype, Measure
from .ruleset import Ruleset, canonical


@dataclass(frozen=True)
class CalibratedTable:
    measure: Measure
    archetype: Archetype
    log_median: float
    log_scale: float  # mad_scale x MAD on the log scale
    z_boundaries: tuple[float, ...]
    n: int
    excluded_band4plus: int
    excluded_zero: int
    b3_lower_raw: float
    archetype_b3_lower: float
    drift_alert: bool

    def z(self, value: float) -> float:
        return (math.log(value) - self.log_median) / self.log_scale

    def band(self, value: float) -> int:
        if value < 0 or not math.isfinite(value):
            raise ValidationError("value must be finite and non-negative")
        if value == 0:
            return 1
        return 1 + bisect_right(list(self.z_boundaries), self.z(value))  # lower-inclusive in z

    def boundaries_raw(self) -> tuple[float, ...]:
        return tuple(math.exp(self.log_median + t * self.log_scale) for t in self.z_boundaries)


def calibrate(
    values: Sequence[float], measure: Measure, archetype: Archetype, ruleset: Ruleset | None = None
) -> CalibratedTable | None:
    """Returns None when the archetype table must still govern (too few observations or no spread)."""
    if measure not in (Measure.TIME, Measure.COST):
        raise ValidationError("calibration applies only to Time and Cost (Section 3.3)")
    from .sizing import band_from_boundaries

    rs = ruleset or canonical()
    cfg = rs.section("calibration")
    arch = rs.boundaries(measure, archetype)
    clean = []
    for v in values:
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0:
            raise ValidationError(f"calibration values must be finite non-negative numbers, got {v!r}")
        clean.append(float(v))
    zeros = sum(1 for v in clean if v == 0)
    positive = [v for v in clean if v > 0]
    routine = [v for v in positive if band_from_boundaries(v, arch) < 4]
    if len(routine) < cfg["min_sample"]:
        return None
    logs = [math.log(v) for v in routine]
    m = median(logs)
    mad = median(abs(x - m) for x in logs)
    if mad == 0:
        return None
    scale = cfg["mad_scale"] * mad
    z = tuple(cfg["robust_z_boundaries"])
    b3 = math.exp(m + z[1] * scale)
    drift = b3 > arch[1] * (1 + cfg["drift_tolerance"])
    return CalibratedTable(
        measure, archetype, m, scale, z, len(routine), len(positive) - len(routine), zeros, b3, arch[1], drift
    )
