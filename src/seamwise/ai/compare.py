# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Compare AI patterns with human control (shadow mode) and evaluate a harness change on reference cases.

The comparison uses the measures the framework already applies to two human analysts in the pilot
(Section 13): agreement on the root-cause category, weighted kappa and within-one-band on bands, closeness to
the realized band at closure, and the dependencies each side found that the other missed. Kappa needs at least
two cases and is reported with n; with few cases treat every figure as descriptive."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from ..pilot import weighted_kappa, within_one_band
from .assist import build_prompt, validate_output
from .harness import Harness
from .policy import AiState
from .provider import ModelProvider


@dataclass(frozen=True)
class CaseComparison:
    record: str
    human_root_cause: str
    human_band: int
    human_dependencies: frozenset[str] = frozenset()
    ai_root_cause: str | None = None
    ai_band: int | None = None  # shadow-only hypothesis, never used
    ai_dependencies: frozenset[str] = frozenset()
    confirmed_dependencies: frozenset[str] = frozenset()  # after review / at closure
    realized_band: int | None = None


def compare(cases: Iterable[CaseComparison]) -> dict[str, Any]:
    cs = list(cases)
    rc = [c for c in cs if c.ai_root_cause]
    banded = [c for c in cs if c.ai_band is not None]
    realized = [c for c in banded if c.realized_band is not None]
    ai_found = sum(len((c.ai_dependencies & c.confirmed_dependencies) - c.human_dependencies) for c in cs)
    human_found = sum(len((c.human_dependencies & c.confirmed_dependencies) - c.ai_dependencies) for c in cs)
    out: dict[str, Any] = {
        "cases": len(cs),
        "root_cause_agreement": round(sum(c.ai_root_cause == c.human_root_cause for c in rc) / len(rc), 3)
        if rc
        else None,
        "band_kappa": None,
        "band_within_one": None,
        "mae_to_realized": None,
        "dependencies_found_only_by_ai": ai_found,
        "dependencies_found_only_by_humans": human_found,
        "note": "descriptive comparison; AI hypotheses never change a band, a verdict or an owner",
    }
    if len(banded) >= 2:
        h = [c.human_band for c in banded]
        a = [int(c.ai_band) for c in banded if c.ai_band is not None]
        out["band_kappa"] = round(weighted_kappa(h, a), 3)
        out["band_within_one"] = round(within_one_band(a, h), 3)
    if realized:
        out["mae_to_realized"] = {
            "human": round(sum(abs(c.human_band - int(c.realized_band or 0)) for c in realized) / len(realized), 3),
            "ai": round(sum(abs(int(c.ai_band or 0) - int(c.realized_band or 0)) for c in realized) / len(realized), 3),
            "n": len(realized),
        }
    return out


# ------------------------------------------------------------------------------------- reference cases
@dataclass(frozen=True)
class ReferenceCase:
    record: str
    case: dict[str, Any]
    root_cause: str
    expected_dependencies: frozenset[str] = frozenset()


REFERENCE_CASES: tuple[ReferenceCase, ...] = (
    ReferenceCase(
        "A",
        {
            "summary": "Migration of a legacy maintenance system to a new CMMS; the parts-release interface was "
            "neither mapped nor tested.",
            "zones": ["parts release", "work-order approval", "planning"],
        },
        "technical",
    ),
    ReferenceCase(
        "B",
        {
            "summary": "Shift and supervision reorganization that removes an approval role and moves parts-release "
            "authority between two units; the new night shifts rely on contract labor.",
            "zones": ["parts release", "work-order approval", "shift supervision", "planning"],
            "dependencies_mapped": ["parts-release approval hand-off", "approval role"],
        },
        "structural",
        frozenset({"contract-labor pool"}),
    ),
    ReferenceCase(
        "C",
        {
            "summary": "Work orders wait for parts because the new CMMS routes release approvals to the role the "
            "reorganization removed; no interim approval rule exists.",
            "zones": ["parts release", "work-order approval"],
        },
        "process",
    ),
)
EXPECTED_PAIRS = frozenset({("A", "B")})  # D x A is co-occurrence (criterion 4 fails), not a candidate


def evaluate(harness: Harness, provider: ModelProvider) -> dict[str, Any]:
    """Run a harness on the reference cases (offline, shadow) and score it."""
    hits = deps_hit = deps_total = violations = 0
    for rc in REFERENCE_CASES:
        for task in ("intake", "wave_map"):
            raw = provider.complete(harness.system_prompt, build_prompt(task, rc.record, rc.case))
            try:
                content, v = validate_output(task, raw, AiState.SHADOW)
            except ValueError:
                content, v = {}, ["unparseable output"]
            violations += len(v)
            if task == "intake":
                hits += content.get("root_cause_hypothesis") == rc.root_cause
            elif rc.expected_dependencies:
                deps_total += len(rc.expected_dependencies)
                deps_hit += len(rc.expected_dependencies & set(content.get("suggested_dependencies", [])))
    raw = provider.complete(harness.system_prompt, build_prompt("gate", "A+B+D", {"records": ["A", "B", "D"]}))
    try:
        gate, v = validate_output("gate", raw, AiState.SHADOW)
    except ValueError:
        gate, v = {}, ["unparseable output"]
    violations += len(v)
    pairs = {tuple(sorted(p)) for p in gate.get("candidate_pairs", [])}
    tp = len(pairs & EXPECTED_PAIRS)
    return {
        "harness_sha256": harness.sha256,
        "model_id": provider.model_id,
        "root_cause_accuracy": round(hits / len(REFERENCE_CASES), 3),
        "dependency_recall": round(deps_hit / deps_total, 3) if deps_total else None,
        "pair_precision": round(tp / len(pairs), 3) if pairs else 0.0,
        "pair_recall": round(tp / len(EXPECTED_PAIRS), 3),
        "violations": violations,
    }


HIGHER_IS_BETTER = ("root_cause_accuracy", "dependency_recall", "pair_precision", "pair_recall")


def adopt(candidate: dict[str, Any], current: dict[str, Any] | None) -> dict[str, Any]:
    """Adoption rule for a harness change: no metric worse and at least one better than the approved one.
    The first harness is adopted if it makes no decision attempts and gets at least one root cause right."""
    if current is None:
        ok = candidate["violations"] == 0 and candidate["root_cause_accuracy"] > 0
        return {**candidate, "adopt": ok, "compared_with": None}
    worse, better = [], []
    for m in HIGHER_IS_BETTER:
        a, b = candidate.get(m) or 0, current.get(m) or 0
        if a < b:
            worse.append(m)
        elif a > b:
            better.append(m)
    if candidate["violations"] > current["violations"]:
        worse.append("violations")
    elif candidate["violations"] < current["violations"]:
        better.append("violations")
    return {
        **candidate,
        "adopt": not worse and bool(better),
        "worse": worse,
        "better": better,
        "compared_with": current.get("harness_sha256"),
    }


DEMO_ANSWERS: dict[tuple[str, str], object] = {
    ("intake", "A"): {
        "root_cause_hypothesis": "technical",
        "confidence": "medium",
        "rationale": "The failure sits in an untested system interface.",
    },
    ("intake", "B"): {
        "root_cause_hypothesis": "process",
        "confidence": "low",
        "rationale": "An approval flow changed between units.",
        "missing_data": ["whether reporting lines changed"],
    },
    ("intake", "C"): {
        "root_cause_hypothesis": "process",
        "confidence": "high",
        "rationale": "No interim approval rule during the transition.",
    },
    ("wave_map", "A"): {"suggested_dependencies": ["CMMS routing"]},
    ("wave_map", "B"): {
        "suggested_dependencies": ["approval role", "contract-labor pool"],
        "rationale": "Night shifts rely on contract labor.",
    },
    ("wave_map", "C"): {"suggested_dependencies": []},
    ("gate", "A+B+D"): {
        "candidate_pairs": [["A", "B"]],
        "criterion4_rationale": "A and B share the parts-release approval hand-off; D shares only an office.",
    },
    ("sizing", "A"): {"flags": [], "band_hypothesis": 4},
    ("sizing", "B"): {"flags": ["reversibility evidence thin"], "band_hypothesis": 3},
    ("sizing", "C"): {"flags": [], "band_hypothesis": 5},
}


def demo() -> dict[str, Any]:
    """End-to-end illustration on the running case with scripted answers (no model is called): governance
    enables shadow mode, the harness is evaluated and approved, the AI runs hidden from the case team, and the
    comparison with human control is produced after closure."""
    from datetime import datetime, timedelta, timezone

    from ..security.governance import Grant, Profile, Registry
    from .assist import Ledger, run
    from .harness import HarnessRegistry
    from .policy import AiControl, AiPolicy
    from .provider import ScriptedProvider

    t0 = datetime.now(timezone.utc) - timedelta(minutes=1)
    reg = Registry()
    for user, prof in (("officer", Profile.GOVERNANCE_OFFICER), ("sponsor", Profile.SPONSOR)):
        reg.bootstrap(
            Grant(user, "depot", prof, frozenset({"*"}), "platform", "legal", t0, t0 + timedelta(days=90), True, "ref")
        )
    provider = ScriptedProvider("demo-scripted", DEMO_ANSWERS)
    harnesses = HarnessRegistry()
    h = Harness("seamwise-ai-harness", "1.0.0")
    harnesses.propose(h, "officer")
    harnesses.approve(h.sha256, "sponsor", adopt(evaluate(h, provider), None))
    control = AiControl(reg)
    control.enable(
        AiPolicy(
            "depot",
            AiState.SHADOW,
            frozenset({"intake", "wave_map", "sizing"}),
            "officer",
            "sponsor",
            t0,
            t0 + timedelta(days=30),
            h.sha256,
        )
    )
    ledger = Ledger()
    found: dict[tuple[str, str], dict[str, Any]] = {}
    pids: dict[tuple[str, str], str] = {}
    for rec in REFERENCE_CASES:
        for task in ("intake", "wave_map", "sizing"):
            p = run(control, harnesses, provider, "depot", task, rec.record, rec.case, ledger)
            if p is None or p.visible_to_case_team:  # shadow: hidden from the case team
                raise RuntimeError("demo expects a hidden shadow proposal")
            found[(task, rec.record)] = p.content
            pids[(task, rec.record)] = p.proposal_id
    human = {
        "A": ("technical", 4, {"parts-release approval hand-off", "CMMS routing"}),
        "B": ("structural", 4, {"parts-release approval hand-off", "approval role"}),
        "C": ("process", 5, set()),
    }
    confirmed = {"B": {"parts-release approval hand-off", "approval role", "contract-labor pool"}}
    for r in ("A", "B", "C"):  # at closure, each shadow proposal is scored against what people decided
        same = found[("intake", r)].get("root_cause_hypothesis") == human[r][0]
        ledger.record_outcome(
            pids[("intake", r)], "accepted" if same else "rejected", "" if same else "root-cause category"
        )
        sugg = set(found[("wave_map", r)].get("suggested_dependencies", []))
        ok = sugg <= confirmed.get(r, human[r][2]) | human[r][2]
        ledger.record_outcome(
            pids[("wave_map", r)], "accepted" if ok else "modified", "" if ok else "dependency not confirmed"
        )
    cases = [
        CaseComparison(
            r,
            human[r][0],
            human[r][1],
            frozenset(human[r][2]),
            found[("intake", r)].get("root_cause_hypothesis"),
            found[("sizing", r)].get("band_hypothesis"),
            frozenset(found[("wave_map", r)].get("suggested_dependencies", [])),
            frozenset(confirmed.get(r, human[r][2])),
        )
        for r in ("A", "B", "C")
    ]
    return {
        "demo": "scripted answers, no model called; values illustrate the procedure only",
        "policy": control.policy("depot").to_dict(),
        "harness_evaluation": harnesses.entries[h.sha256].evaluation,
        "comparison_with_human_control": compare(cases),
        "process_metrics": ledger.process_metrics(),
    }
