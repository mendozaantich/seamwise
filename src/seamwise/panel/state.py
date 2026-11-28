# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a panel shows, as plain immutable data.

A `PanelState` is built only from results the rule set produced (see `build.py`). Its canonical
JSON is hashed; the digest is printed on the sheet and chained in the panel archive, so a printed
panel can be matched to the record it came from (framework v1.7, Annex B)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import Any

from ..errors import ValidationError

MEASURE_ORDER = ("time", "cost", "impact", "reach", "reversibility")
SECONDARY = ("time", "cost")


@dataclass(frozen=True)
class Gauge:
    """One problem on the sizing gauges."""

    problem_id: str
    label: str
    root_cause: str
    base_bands: dict[str, int]
    composite: int
    driven_by_primary: bool
    escalation_step: int
    escalation_deferred: bool
    convergence: int
    floor_applied: bool
    effective: int
    hybrid: bool = False
    parents: tuple[str, ...] = ()
    provisional: bool = False

    def __post_init__(self) -> None:
        if set(self.base_bands) != set(MEASURE_ORDER):
            raise ValidationError("a gauge needs the five measures")
        for v in (*self.base_bands.values(), self.composite, self.effective):
            if not 1 <= v <= 5:
                raise ValidationError("bands are integers 1-5")


@dataclass(frozen=True)
class Recognition:
    """One epicenter at stage 2 (Phase 2, Section 2.5): located, owned, a root-cause hypothesis and a
    provisional sizing in ranges (min, likely, max band per measure, computed by the rule set)."""

    problem_id: str
    label: str
    unit: str
    layer: str
    owner: str
    owner_signed: bool
    hypothesis: str  # technical | human | process | structural (confirmed only in Phase 3)
    ranges: dict[str, tuple[int, int, int]]
    composite: tuple[int, int, int]
    actions: str
    involvement: str
    missing: str
    critical: bool = False


@dataclass(frozen=True)
class CatalystTrace:
    indicator: str
    unit: str
    baseline: float
    observations: tuple[float, ...]
    lower_bounds: tuple[float, ...]  # lower boundaries of B2..B5 on the same scale as the observations
    obs_bands: tuple[int, ...]
    rule: str | None  # rule that fired, e.g. "b"
    fired_at: int | None  # index of the observation where the rule fired


@dataclass(frozen=True)
class WaveView:
    wave_id: str
    label: str
    direct: tuple[str, ...]
    adjacent: tuple[str, ...]
    peripheral: tuple[str, ...]


@dataclass(frozen=True)
class GateView:
    pair: tuple[str, str]
    lamps: tuple[bool | None, bool | None, bool | None, bool | None]
    outcome: str  # collision | watch | co_occurrence | no_collision
    shared_zone: tuple[str, ...]
    shared_dependencies: tuple[str, ...]
    hybrid_id: str | None = None


@dataclass(frozen=True)
class ResponseView:
    problem_id: str
    mode: str  # light | deep
    reasons: tuple[str, ...]
    required_tier: int | None = None
    actual_tier: int | None = None
    verdict: str | None = None


@dataclass(frozen=True)
class Scenario:
    name: str
    band: int | None
    note: str


@dataclass(frozen=True)
class ExtensionBlock:
    name: str
    svg: str  # sanitized fragment, drawn inside the extension slot only


@dataclass(frozen=True)
class PanelState:
    case_id: str
    title: str
    lang: str
    stage: int
    period: str
    archetype: str
    ruleset_id: str
    ruleset_sha256: str
    ruleset_canonical: bool
    software: str
    fictional: bool = True
    gauges: tuple[Gauge, ...] = ()
    recognition: tuple[Recognition, ...] = ()
    catalyst: CatalystTrace | None = None
    waves: tuple[WaveView, ...] = ()
    gates: tuple[GateView, ...] = ()
    responses: tuple[ResponseView, ...] = ()
    scenarios: tuple[Scenario, ...] = ()
    records: tuple[str, ...] = ()
    extensions: tuple[ExtensionBlock, ...] = ()
    prev_digest: str = "0" * 64
    meta: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not 1 <= self.stage <= 8:
            raise ValidationError("stage must be 1-8")
        if self.lang not in ("en", "es"):
            raise ValidationError("lang must be en or es")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @property
    def digest(self) -> str:
        """SHA-256 of the canonical JSON of the state (includes the previous digest)."""
        raw = json.dumps(self.to_dict(), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()
