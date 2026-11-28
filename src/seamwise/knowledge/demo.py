# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The knowledge cycle on the running case: lessons captured at closure of C, D and E, reviewed and approved,
then retrieved for a new, hypothetical case F. Illustrative; no real data."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from ..security.governance import Grant, Profile, Registry
from .base import KnowledgeBase, capture
from .retrieve import similar

CLOSURES: tuple[dict[str, Any], ...] = (
    {
        "records": ["C", "A", "B"],
        "title": "Approval role removed while the CMMS still routes approvals to it",
        "pattern": "A reorganization removes an approval role while a system migration keeps routing parts-release "
        "approvals to it; work orders wait for parts. Neither parent change describes the problem.",
        "what_worked": [
            "Interim approval rule from day 2",
            "Hybrid owner named the same day",
            "Update the CMMS routing table before the role is removed",
        ],
        "tags": {
            "archetype": "high_change",
            "root_cause": "process",
            "interference": "constructive",
            "stage": ["5", "6", "7"],
            "measure": ["impact", "reach"],
            "layer": "meso",
        },
        "dependencies": ["parts-release approval hand-off", "approval role", "CMMS routing"],
        "predicted_band": 5,
        "evidence": ["SOP-06 hybrid record C", "Panel archive RC-1#6"],
    },
    {
        "records": ["E", "B"],
        "title": "Contract labor missing from the wave map of a shift reorganization",
        "pattern": "A shift reorganization relies on contract labor for night shifts; the dependency is not mapped, "
        "so the gate misses the collision with a change of staffing vendor.",
        "what_worked": ["Add the contract-labor pool to the dependency checklist of SOP-07"],
        "tags": {
            "archetype": "high_change",
            "root_cause": "structural",
            "interference": "constructive",
            "stage": ["4", "5"],
            "measure": ["reach"],
        },
        "dependencies": ["contract-labor pool"],
        "evidence": ["Counterexample E, Table 10.2"],
    },
    {
        "records": ["D", "A"],
        "title": "Shared office without a shared resource is co-occurrence",
        "pattern": "Two changes share a planning office but no resource, decision, interface or hand-off; recording "
        "co-occurrence avoids a false hybrid.",
        "what_worked": ["Log as co-occurrence and keep monitoring"],
        "tags": {"archetype": "high_change", "root_cause": "technical", "interference": "none", "stage": "5"},
        "dependencies": ["cleaning contract"],
        "evidence": ["Counterexample D, Table 10.2"],
    },
)

NEW_CASE_F = {
    "tags": {"root_cause": "process", "interference": "constructive", "archetype": "high_change"},
    "dependencies": ["approval role", "purchase-order workflow"],
    "text": "Purchase approvals stall after the planning reorganization removed a sign-off role "
    "during the ERP migration",
}


def run() -> dict[str, Any]:
    t0 = datetime.now(timezone.utc) - timedelta(minutes=1)
    reg = Registry()
    for user, prof in (("officer", Profile.GOVERNANCE_OFFICER), ("sponsor", Profile.SPONSOR)):
        reg.bootstrap(
            Grant(user, "depot", prof, frozenset({"*"}), "platform", "legal", t0, t0 + timedelta(days=90), True, "ref")
        )
    reg.grant(
        Grant(
            "steward",
            "depot",
            Profile.DATA_STEWARD,
            frozenset({"*"}),
            "officer",
            "sponsor",
            t0,
            t0 + timedelta(days=90),
            True,
        )
    )
    kb = KnowledgeBase(reg, "depot")
    for c in CLOSURES:
        lesson = kb.add(capture(c, "depot", "analyst"))
        kb.review(lesson.lesson_id, "steward")
        kb.approve(lesson.lesson_id, "sponsor")
    matches = similar(kb, NEW_CASE_F)
    if matches:
        kb.record_use(matches[0].lesson.key, "F", used=True)
    return {
        "demo": "running case; lessons and case F are illustrative",
        "lessons": [lsn.to_dict() for lsn in kb.approved()],
        "query_case_F": NEW_CASE_F,
        "similar_lessons": [m.to_dict() for m in matches],
        "metrics": kb.metrics(closed_records=5),
    }
