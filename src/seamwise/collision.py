# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Wave collision detection (document v1.1, Sections 5.2–5.4). All four criteria are required."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from itertools import combinations

from .errors import ValidationError
from .model import SizingResult
from .ruleset import Ruleset
from .sizing import magnitude_ok

TimePoint = int | float | date  # day numbers or dates; datetime is a subclass of date


class Outcome(str, Enum):
    COLLISION = "collision"
    WATCH = "watch"  # overlap only in peripheral zones
    CO_OCCURRENCE = "co_occurrence"  # criteria 1-3 met, no interaction
    NO_COLLISION = "no_collision"


class Interference(str, Enum):
    CONSTRUCTIVE = "constructive"  # opens a hybrid record (5.4)
    DESTRUCTIVE = "destructive"  # mitigating interaction; use when sequencing fixes
    NEUTRAL = "neutral"  # log only


def _frozen(items: object, name: str) -> frozenset[str]:
    if isinstance(items, str) or not isinstance(items, Iterable):
        raise ValidationError(f"{name} must be a collection of strings")
    out = frozenset(items)
    if not all(isinstance(x, str) and x.strip() for x in out):
        raise ValidationError(f"{name} must contain non-empty strings")
    return frozenset(str(x) for x in out)


@dataclass(frozen=True)
class Wave:
    """A live problem's footprint: when it is active, which zones it touches, what it depends on."""

    sizing: SizingResult
    active_from: TimePoint
    active_to: TimePoint
    direct: frozenset[str] = field(default_factory=frozenset)
    adjacent: frozenset[str] = field(default_factory=frozenset)
    peripheral: frozenset[str] = field(default_factory=frozenset)
    dependencies: frozenset[str] = field(default_factory=frozenset)  # resources, decisions, interfaces, hand-offs

    def __post_init__(self) -> None:
        for name in ("direct", "adjacent", "peripheral", "dependencies"):
            object.__setattr__(self, name, _frozen(getattr(self, name), name))
        try:
            if self.active_from > self.active_to:  # type: ignore[operator]
                raise ValidationError(f"{self.id}: active_from is after active_to")
        except TypeError as exc:
            raise ValidationError(f"{self.id}: active_from and active_to must be comparable") from exc

    @property
    def id(self) -> str:
        return self.sizing.problem_id

    @property
    def near_zone(self) -> frozenset[str]:
        return self.direct | self.adjacent


@dataclass(frozen=True)
class CollisionAssessment:
    wave_a: str
    wave_b: str
    temporal: bool
    spatial: bool
    spatial_watch_only: bool
    magnitude: bool
    interaction: bool
    interaction_asserted_by_analyst: bool
    shared_near_zone: frozenset[str]
    shared_dependencies: frozenset[str]
    outcome: Outcome
    window: tuple[TimePoint, TimePoint]

    def table(self) -> list[tuple[str, str]]:
        """Rows equivalent to Table 5.4."""
        met = {True: "Met", False: "Not met"}
        return [
            ("1 Temporal", met[self.temporal]),
            ("2 Spatial", met[self.spatial]),
            ("3 Magnitude", met[self.magnitude]),
            ("4 Interaction", met[self.interaction]),
            ("Outcome", self.outcome.value),
        ]


def assess_pair(
    a: Wave,
    b: Wave,
    window: tuple[TimePoint, TimePoint],
    *,
    interaction: bool | None = None,
    ruleset: Ruleset | None = None,
) -> CollisionAssessment:
    """Criterion 1 (v1.1): both waves active at the same time, and that common period falls within
    the observation window. Criterion 4 is met when both waves share a recorded dependency, unless
    the analyst asserts it explicitly (recorded as such)."""
    if a.id == b.id:
        raise ValidationError("a wave cannot collide with itself")
    w0, w1 = window
    try:
        start, end = max(a.active_from, b.active_from, w0), min(a.active_to, b.active_to, w1)
        temporal = start <= end  # type: ignore[operator]
    except TypeError as exc:
        raise ValidationError("wave times and window must be of the same comparable type") from exc

    shared_near = a.near_zone & b.near_zone
    spatial = bool(shared_near)
    watch_only = not spatial and bool((a.near_zone | a.peripheral) & (b.near_zone | b.peripheral))
    magnitude = magnitude_ok(a.sizing, ruleset) and magnitude_ok(b.sizing, ruleset)
    shared_deps = a.dependencies & b.dependencies
    inter = bool(shared_deps) if interaction is None else interaction

    if temporal and spatial and magnitude and inter:
        outcome = Outcome.COLLISION
    elif temporal and watch_only:
        outcome = Outcome.WATCH
    elif temporal and spatial and magnitude:
        outcome = Outcome.CO_OCCURRENCE
    else:
        outcome = Outcome.NO_COLLISION
    return CollisionAssessment(
        a.id,
        b.id,
        temporal,
        spatial,
        watch_only,
        magnitude,
        inter,
        interaction is not None,
        shared_near,
        shared_deps,
        outcome,
        window,
    )


def assess_all(
    waves: list[Wave], window: tuple[TimePoint, TimePoint], ruleset: Ruleset | None = None
) -> list[CollisionAssessment]:
    """Pairs first (Section 5.3). O(n^2) in the number of LIVE waves, which is small in practice."""
    ids = [w.id for w in waves]
    if len(ids) != len(set(ids)):
        raise ValidationError("wave ids must be unique")
    return [assess_pair(a, b, window, ruleset=ruleset) for a, b in combinations(waves, 2)]


def find_clusters(waves: list[Wave]) -> list[dict[str, list[str]]]:
    """Three or more waves sharing a direct/adjacent element form one cluster record (Section 5.3)."""
    holders: dict[str, set[str]] = {}
    for w in waves:
        for e in w.near_zone:
            holders.setdefault(e, set()).add(w.id)
    clusters: dict[frozenset[str], set[str]] = {}
    for element, ids in holders.items():
        if len(ids) >= 3:
            clusters.setdefault(frozenset(ids), set()).add(element)
    return sorted(
        ({"parents": sorted(k), "shared_elements": sorted(v)} for k, v in clusters.items()), key=lambda c: c["parents"]
    )
