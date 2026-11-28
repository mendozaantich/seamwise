# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The hybrid problem (document v1.1, Section 5.4): a new record with independent sizing,
reclassified root cause (Table 5.3) and a named owner. Parent records are never modified."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone
from enum import Enum

from .collision import CollisionAssessment, Interference, Outcome
from .errors import RuleViolation, ValidationError
from .model import RootCause, SizingInput, SizingResult, check_id
from .ruleset import Ruleset
from .sizing import size


class PreventionAnswer(str, Enum):
    """'What absence or design would have prevented this overlap or made it harmless?'"""

    NO_OWNER_HANDOFF_SEQUENCING_OR_RULE = "no_owner_handoff_sequencing_or_rule"
    AUTHORITY_REPORTING_OR_GOVERNANCE_DESIGN = "authority_reporting_or_governance_design"
    INTERFACE_DATAFLOW_OR_DEPENDENCY_UNTESTED = "interface_dataflow_or_dependency_untested"
    INDIVIDUAL_KNOWLEDGE_OR_SKILL_GAP = "individual_knowledge_or_skill_gap"


RECLASSIFICATION: dict[PreventionAnswer, RootCause] = {
    PreventionAnswer.NO_OWNER_HANDOFF_SEQUENCING_OR_RULE: RootCause.PROCESS,
    PreventionAnswer.AUTHORITY_REPORTING_OR_GOVERNANCE_DESIGN: RootCause.STRUCTURAL,
    PreventionAnswer.INTERFACE_DATAFLOW_OR_DEPENDENCY_UNTESTED: RootCause.TECHNICAL,
    PreventionAnswer.INDIVIDUAL_KNOWLEDGE_OR_SKILL_GAP: RootCause.HUMAN,
}


def reclassify(answer: PreventionAnswer) -> RootCause:
    return RECLASSIFICATION[answer]


@dataclass(frozen=True)
class HybridRecord:
    record_id: str
    parents: tuple[str, str]
    interference: Interference
    owner: str
    root_cause: RootCause
    prevention_answer: PreventionAnswer
    sizing: SizingResult
    collision: CollisionAssessment
    opened_at: str


def open_hybrid(
    record_id: str,
    collision: CollisionAssessment,
    interference: Interference,
    owner: str,
    answer: PreventionAnswer,
    intake: SizingInput,
    *,
    ruleset: Ruleset | None = None,
    now: datetime | None = None,
) -> HybridRecord:
    check_id(record_id, "record_id")
    if record_id in (collision.wave_a, collision.wave_b):
        raise ValidationError("the hybrid record id must differ from both parents")
    if collision.outcome is not Outcome.COLLISION:
        raise RuleViolation(f"no hybrid record: outcome is {collision.outcome.value}, not collision")
    if interference is not Interference.CONSTRUCTIVE:
        raise RuleViolation(
            "only constructive interference opens a hybrid record; record destructive "
            "interference as a mitigating interaction"
        )
    if not isinstance(owner, str) or not owner.strip():
        raise RuleViolation("a hybrid problem needs a named owner at once (Section 5.4)")
    root = reclassify(answer)
    sizing = size(replace(intake, problem_id=record_id, root_cause=root), ruleset=ruleset)
    stamp = (now or datetime.now(timezone.utc)).isoformat()
    return HybridRecord(
        record_id,
        (collision.wave_a, collision.wave_b),
        interference,
        owner.strip(),
        root,
        answer,
        sizing,
        collision,
        stamp,
    )
