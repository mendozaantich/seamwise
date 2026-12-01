# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Core vocabulary (framework v1.7: Sections 3 and 5; glossary in Section 16).

All value objects are immutable (frozen dataclasses) and validate themselves on construction,
so an invalid object cannot exist anywhere in the pipeline.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType

from .errors import ValidationError

_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


class Archetype(str, Enum):
    STEADY_STATE = "steady_state"
    CRISIS_RECOVERY = "crisis_recovery"
    HIGH_CHANGE = "high_change"
    STARTUP = "startup"


class Measure(str, Enum):
    TIME = "time"
    COST = "cost"
    IMPACT = "impact"
    REACH = "reach"
    REVERSIBILITY = "reversibility"


PRIMARY: tuple[Measure, ...] = (Measure.IMPACT, Measure.REACH, Measure.REVERSIBILITY)
SECONDARY: tuple[Measure, ...] = (Measure.TIME, Measure.COST)


class RootCause(str, Enum):
    HUMAN = "human"
    PROCESS = "process"
    TECHNICAL = "technical"
    STRUCTURAL = "structural"


class Criticality(str, Enum):
    NONE = "none"
    CRITICAL_PROCESS = "critical_process"  # safety-critical, regulatory or legal-compliance process
    SAFETY_HARM = "safety_harm"  # safety event with actual or credible potential for harm


class Mode(str, Enum):
    LIGHT = "light"
    DEEP = "deep"


BAND_LABELS: Mapping[int, str] = MappingProxyType(
    {1: "Low", 2: "Moderate", 3: "Significant", 4: "Severe", 5: "Critical"}
)


def traffic_light(band: int) -> str:
    """Section 7: green for bands 1-2, amber for 3, red for 4-5."""
    check_band(band, "band")
    return "green" if band <= 2 else ("amber" if band == 3 else "red")


def check_band(value: object, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 5:
        raise ValidationError(f"{name} must be an integer band 1-5, got {value!r}")
    return value


def check_id(value: object, name: str = "problem_id") -> str:
    if not isinstance(value, str) or not _ID.match(value):
        raise ValidationError(f"{name} must match {_ID.pattern}, got {value!r}")
    return value


def _check_number(value: object, name: str, upper: float | None = None) -> None:
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f"{name} must be a number, got {value!r}")
    if not math.isfinite(value) or value < 0:
        raise ValidationError(f"{name} must be finite and non-negative, got {value!r}")
    if upper is not None and value > upper:
        raise ValidationError(f"{name} must be <= {upper}, got {value!r}")


def _check_count(value: object, name: str, *, optional: bool = True) -> None:
    """A count of units or of outside parties. `optional` says whether absence is a legitimate state:
    reach (`additional_units`) can be genuinely unknown and is reported downstream as a missing raw
    value, while `external_parties` always has one -- it defaults to zero -- so a null there is a
    malformed input, not a gap. Tolerated, it reached the engine's arithmetic as None and raised a
    TypeError, which the API answers with a 500 instead of the 400 a bad field deserves."""
    if value is None:
        if optional:
            return
        raise ValidationError(f"{name} must be a non-negative integer, got None")
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValidationError(f"{name} must be a non-negative integer, got {value!r}")


@dataclass(frozen=True)
class SizingInput:
    """Raw intake values for one problem (Section 3.4).

    Units: time in hours of delay or disruption; cost in % of the affected unit's current-year
    operating budget; impact in % of processes or people affected within the touched units;
    reach as additional organizational units and external parties beyond the origin unit.
    """

    problem_id: str
    archetype: Archetype
    root_cause: RootCause
    time_hours: float | None = None
    cost_pct: float | None = None
    impact_pct: float | None = None
    additional_units: int | None = None
    external_parties: int = 0
    enterprise_wide: bool = False
    reversibility_band: int | None = None
    escalation_test_met: bool = False
    authority_change_across_units: bool = False
    criticality: Criticality = Criticality.NONE
    band_overrides: Mapping[Measure, int] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        check_id(self.problem_id)
        for name, enum in (("archetype", Archetype), ("root_cause", RootCause), ("criticality", Criticality)):
            if not isinstance(getattr(self, name), enum):
                raise ValidationError(f"{name} must be a {enum.__name__}")
        _check_number(self.time_hours, "time_hours")
        _check_number(self.cost_pct, "cost_pct")
        _check_number(self.impact_pct, "impact_pct", upper=100)
        _check_count(self.additional_units, "additional_units")
        _check_count(self.external_parties, "external_parties", optional=False)
        if self.reversibility_band is not None:
            check_band(self.reversibility_band, "reversibility_band")
        for flag in ("enterprise_wide", "escalation_test_met", "authority_change_across_units"):
            if not isinstance(getattr(self, flag), bool):
                raise ValidationError(f"{flag} must be a boolean")
        frozen: dict[Measure, int] = {}
        for k, v in dict(self.band_overrides).items():
            if not isinstance(k, Measure):
                raise ValidationError(f"band override key must be a Measure, got {k!r}")
            frozen[k] = check_band(v, f"override for {k.value}")
        object.__setattr__(self, "band_overrides", MappingProxyType(frozen))


@dataclass(frozen=True)
class SizingResult:
    problem_id: str
    archetype: Archetype
    root_cause: RootCause
    base_bands: Mapping[Measure, int]
    composite_base_band: int
    driven_by_primary: bool
    escalation_step: int
    escalation_deferred: bool
    primary_convergence: int
    criticality_floor_applied: bool
    effective_band: int
    deep_mode_mandatory: bool
    trace: tuple[str, ...]
    ruleset_id: str
    ruleset_sha256: str
    ruleset_canonical: bool
    input_sha256: str

    @property
    def label(self) -> str:
        return BAND_LABELS[self.effective_band]

    @property
    def light(self) -> str:
        return traffic_light(self.effective_band)
