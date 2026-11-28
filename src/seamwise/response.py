# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Congruence (Table 4.2), Light/Deep trigger and audited override (Section 6),
Light Mode dashboard (Section 7)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from .errors import OverrideNotAuthorized, ValidationError
from .model import BAND_LABELS, Measure, Mode, SizingResult, traffic_light
from .ruleset import Ruleset, canonical


@dataclass(frozen=True)
class Congruence:
    required_tier: int
    actual_tier: int
    verdict: str  # "congruent" | "under-reaction" | "over-reaction"
    required_response: str
    review_cadence: str


def congruence(result: SizingResult, actual_tier: int, ruleset: Ruleset | None = None) -> Congruence:
    if isinstance(actual_tier, bool) or not isinstance(actual_tier, int) or not 1 <= actual_tier <= 5:
        raise ValidationError("actual_tier must be an integer 1-5")
    rs = ruleset or canonical()
    req = result.effective_band
    gap = rs.section("congruence")["over_reaction_gap"]
    verdict = "under-reaction" if actual_tier < req else "over-reaction" if actual_tier >= req + gap else "congruent"
    resp, cadence = rs.section("response_tiers")[str(req)]
    return Congruence(req, actual_tier, verdict, resp, cadence)


def select_mode(
    result: SizingResult, collision_detected: bool = False, ruleset: Ruleset | None = None
) -> tuple[Mode, tuple[str, ...]]:
    t = (ruleset or canonical()).section("deep_trigger")
    b = result.base_bands
    reasons = []
    if result.effective_band >= t["effective_band"]:
        reasons.append(f"effective band {result.effective_band}")
    if b[Measure.REACH] >= t["reach_band"]:
        reasons.append("Reach base band >= 4")
    if b[Measure.REVERSIBILITY] >= t["reversibility_band"]:
        reasons.append("Reversibility base band >= 4")
    if result.deep_mode_mandatory:
        reasons.append("criticality flag")
    if collision_detected:
        reasons.append("collision detected")
    return (Mode.DEEP if reasons else Mode.LIGHT), tuple(reasons)


@dataclass(frozen=True)
class OverrideEntry:
    problem_id: str
    recommended: Mode
    chosen: Mode
    contradicts: bool
    user: str
    approved_by: str | None
    reason: str
    timestamp: str


def override(
    result: SizingResult,
    recommended: Mode,
    chosen: Mode,
    user: str,
    reason: str,
    sponsor: str | None = None,
    now: datetime | None = None,
) -> OverrideEntry:
    """Overrides contradicting the recommendation are logged and need sponsor approval;
    the criticality floor can never be overridden down to Light Mode."""
    if not user.strip() or not reason.strip():
        raise ValidationError("override needs a user and a reason")
    if result.deep_mode_mandatory and chosen is Mode.LIGHT:
        raise OverrideNotAuthorized("criticality floor: Deep Mode review is mandatory")
    contradicts = chosen is not recommended
    if contradicts and not (sponsor and sponsor.strip()):
        raise OverrideNotAuthorized("an override that contradicts the recommendation needs sponsor approval")
    return OverrideEntry(
        result.problem_id,
        recommended,
        chosen,
        contradicts,
        user.strip(),
        sponsor.strip() if sponsor else None,
        reason.strip(),
        (now or datetime.now(timezone.utc)).isoformat(),
    )


def light_summary(
    result: SizingResult, collision_detected: bool = False, ruleset: Ruleset | None = None
) -> dict[str, Any]:
    mode, reasons = select_mode(result, collision_detected, ruleset)
    return {
        "problem": result.problem_id,
        "measures": {
            m.value: {"label": BAND_LABELS[v], "light": traffic_light(v)} for m, v in result.base_bands.items()
        },
        "effective": {"label": result.label, "light": result.light},
        "flag": "Escalate to Deep Mode" if mode is Mode.DEEP else "Manageable in Light Mode",
        "reason": "; ".join(reasons),
        "why": f"base band {result.composite_base_band} + escalation {result.escalation_step}"
        f" + convergence {result.primary_convergence} -> {result.effective_band}",
    }
