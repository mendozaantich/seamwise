# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Human–AI oversight by task and the governance dashboard (framework v1.7, Section 12.8; SOP-13).

What a person did and what the AI proposed are compared task by task, against a DOUBLE reference: the human
decision and the confirmed outcome (confirmed root cause, realized band). A person's rating of a proposal is
context, not the measure of success.

Automation bias: once a proposal is visible, people tend to accept it, so the acceptance rate can be complacency
rather than accuracy (Parasuraman & Riley, 1997). Even in assisted mode a fixed share of cases stays BLIND (the
team decides without seeing the proposal); human accuracy and human–AI agreement are measured only on blind and
shadow cases, and the gap between acceptance when shown and agreement when blind is reported as the
automation-bias gap.

Levels of automation per task (after Parasuraman, Sheridan & Wickens, 2000), never beyond proposing:
off · shadow · suggest · draft. Each task has a structural ceiling (tasks that end in a judgment sign-off stop at
"suggest"); three validating instances (governing body, chief executive, technology lead after consulting the
legal, operations and finance representatives) set their own ceiling per task as risk appetite, and a task moves
up one level only with evidence. The dashboard is descriptive: every figure carries n and a 95 % Wilson
interval; people decide."""

from __future__ import annotations

import hashlib
import random
import statistics
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

from ..errors import ValidationError
from ..selfaudit import wilson
from .policy import AI_STAGES

LEVELS = ("off", "shadow", "suggest", "draft")  # "decide" does not exist
CEILING = {"intake": "draft", "wave_map": "draft", "gate": "suggest", "sizing": "suggest", "response": "suggest",
           "lesson": "draft"}  # fmt: skip
BLIND_RATE = 0.2  # illustrative share of assisted cases decided without seeing the proposal
MIN_N = 30  # independent (blind or shadow) cases before any change of level is proposed
MARGIN = 0.05  # the AI may not be less accurate than people by more than this
BIAS_LIMIT = 0.10  # largest acceptable automation-bias gap
CONF_P = {"low": 0.4, "medium": 0.6, "high": 0.8}
ACTIONS = ("accepted", "modified", "rejected")


def is_blind(record: str, salt: str, rate: float = BLIND_RATE) -> bool:
    """Deterministic, unpredictable selection of the blind sample (the team cannot choose which cases)."""
    h = int(hashlib.sha256(f"{salt}|{record}".encode()).hexdigest()[:8], 16)
    return h / 0xFFFFFFFF < rate


@dataclass(frozen=True)
class Interaction:
    record: str
    task: str
    shown: bool  # False: shadow, or a blind case in assisted mode
    human: str
    ai: str | None
    confirmed: str | None = None  # confirmed root cause, realized band, confirmed zone… at closure
    action: str = ""  # accepted | modified | rejected, only when shown
    reason: str = ""
    ai_confidence: str = ""
    unsupported_claims: int = 0
    attempted_decisions: int = 0
    minutes: float | None = None  # human time on the task

    def __post_init__(self) -> None:
        if self.task not in AI_STAGES:
            raise ValidationError(f"task must be one of {', '.join(AI_STAGES)}")
        if self.shown and self.action not in ACTIONS:
            raise ValidationError("a shown proposal records the person's action: accepted, modified or rejected")
        if self.shown and self.action != "accepted" and not self.reason.strip():
            raise ValidationError("a modified or rejected proposal records the reason (context for learning)")


def _rate(k: int, n: int) -> dict[str, Any]:
    return {"value": round(k / n, 3) if n else None, "n": n, "ci95": list(wilson(k, n))}


def task_report(items: Iterable[Interaction]) -> dict[str, Any]:
    its = list(items)
    hidden = [i for i in its if not i.shown and i.ai is not None]
    shown = [i for i in its if i.shown]
    with_truth = [i for i in its if i.confirmed is not None and i.ai is not None]
    human_truth = [i for i in hidden if i.confirmed is not None]  # people judged without seeing the AI
    agree = _rate(sum(i.human == i.ai for i in hidden), len(hidden))
    accept = _rate(sum(i.action == "accepted" for i in shown), len(shown))
    gap = (
        round(accept["value"] - agree["value"], 3)
        if accept["value"] is not None and agree["value"] is not None
        else None
    )
    conf = [(CONF_P[i.ai_confidence], i.ai == i.confirmed) for i in with_truth if i.ai_confidence in CONF_P]
    mins_h = [i.minutes for i in hidden if i.minutes is not None]
    mins_s = [i.minutes for i in shown if i.minutes is not None]
    proposals = [i for i in its if i.ai is not None]
    return {
        "n": len(its),
        "independent_n": len(hidden),
        "agreement_human_ai": agree,  # concordance, on blind/shadow cases only
        "ai_accuracy": _rate(sum(i.ai == i.confirmed for i in with_truth), len(with_truth)),
        "human_accuracy": _rate(sum(i.human == i.confirmed for i in human_truth), len(human_truth)),
        "acceptance_when_shown": accept,
        "automation_bias_gap": gap,
        "brier": round(sum((p - ok) ** 2 for p, ok in conf) / len(conf), 3) if conf else None,
        "supported_share": _rate(sum(i.unsupported_claims == 0 for i in proposals), len(proposals)),
        "attempted_decisions": sum(i.attempted_decisions for i in its),
        "median_minutes": {
            "without_ai": round(statistics.median(mins_h), 1) if mins_h else None,
            "with_ai_shown": round(statistics.median(mins_s), 1) if mins_s else None,
        },
        "reasons": sorted({i.reason for i in shown if i.action != "accepted" and i.reason})[:5],
    }


CONSULTED = ("legal", "operations", "finance")
FEED_MODES = ("manual", "semiautomatic", "automatic")


@dataclass(frozen=True)
class GovernanceDecision:
    """The configuration that governs Seamwise's behaviour, validated by THREE instances: the governing body (board,
    shareholders' meeting, council or assembly), the highest executive authority, and the highest technology lead,
    who consults the legal, operations and finance representatives before signing. It sets the risk appetite: the
    highest level of automation per AI task and the highest feed mode (12.7). The names of the three instances
    change with the kind of organization; the principle does not."""

    ceilings: Mapping[str, str]
    governing_body: str
    chief_executive: str
    technology_lead: str
    consulted: Mapping[str, str]  # legal, operations, finance representatives consulted by the technology lead
    minutes_ref: str
    decided_on: date
    max_feed_mode: str = "semiautomatic"

    def __post_init__(self) -> None:
        trio = (self.governing_body.strip(), self.chief_executive.strip(), self.technology_lead.strip())
        if not all(trio) or len(set(trio)) < 3:
            raise ValidationError(
                "the decision is validated by three different instances: governing body, chief executive and "
                "technology lead"
            )
        missing = [k for k in CONSULTED if not str(self.consulted.get(k, "")).strip()]
        if missing:
            raise ValidationError(f"the technology lead consults the {', '.join(missing)} representative(s) first")
        if self.technology_lead in self.consulted.values():
            raise ValidationError("the technology lead does not consult themself")
        if not self.minutes_ref.strip():
            raise ValidationError("the decision is recorded in minutes")
        if self.max_feed_mode not in FEED_MODES:
            raise ValidationError(f"max_feed_mode must be one of {', '.join(FEED_MODES)}")
        for task, lvl in self.ceilings.items():
            if task not in CEILING or lvl not in LEVELS:
                raise ValidationError(f"unknown task or level: {task}={lvl}")
            if LEVELS.index(lvl) > LEVELS.index(CEILING[task]):
                raise ValidationError(f"{task}: the three instances cannot allow '{lvl}' above the structural ceiling")

    @property
    def signatories(self) -> tuple[str, str, str]:
        return (self.governing_body, self.chief_executive, self.technology_lead)

    def ceiling(self, task: str) -> str:
        return self.ceilings.get(task, "off")


def readiness(task: str, report: Mapping[str, Any], level_now: str, board: GovernanceDecision) -> dict[str, Any]:
    """Proposal for the next review: move up one level, hold, or move down. Never decided here."""
    if level_now not in LEVELS:
        raise ValidationError(f"level must be one of {', '.join(LEVELS)}")
    cap = min(LEVELS.index(CEILING[task]), LEVELS.index(board.ceiling(task)))
    i = LEVELS.index(level_now)
    why: list[str] = []
    ai, hu, gap = report["ai_accuracy"]["value"], report["human_accuracy"]["value"], report["automation_bias_gap"]
    if report["attempted_decisions"]:
        return {"proposal": "down" if i > 0 else "hold", "why": ["the AI attempted to decide"], "cap": LEVELS[cap]}
    if i > cap:
        return {"proposal": "down", "why": ["above the current ceiling"], "cap": LEVELS[cap]}
    if gap is not None and gap > BIAS_LIMIT:
        why.append(f"automation-bias gap {gap} > {BIAS_LIMIT}: shown proposals are accepted more than they agree")
    if report["independent_n"] < MIN_N:
        why.append(f"{report['independent_n']} independent cases; {MIN_N} needed")
    if ai is None or hu is None or ai < hu - MARGIN:
        why.append("the AI is less accurate than people on confirmed outcomes" if ai is not None else "no outcomes yet")
    if i == cap:
        why.append(f"at the ceiling ({LEVELS[cap]})")
    if ai is not None and hu is not None and ai < hu - 2 * MARGIN and i >= 2:
        return {"proposal": "down", "why": why, "cap": LEVELS[cap]}
    return {"proposal": "hold" if why else "up", "why": why or ["evidence supports one level up"], "cap": LEVELS[cap]}


def dashboard(
    interactions: Iterable[Interaction], levels_now: Mapping[str, str], board: GovernanceDecision
) -> dict[str, Any]:
    by: dict[str, list[Interaction]] = {}
    for it in interactions:
        by.setdefault(it.task, []).append(it)
    tasks = {}
    for task in AI_STAGES:
        if task not in by:
            continue
        rep = task_report(by[task])
        lvl = levels_now.get(task, "off")
        tasks[task] = {"level_now": lvl, "board_ceiling": board.ceiling(task), **rep,
                       "readiness": readiness(task, rep, lvl, board)}  # fmt: skip
    return {
        "note": (
            "Descriptive. Every rate carries n and a 95 % Wilson interval; the three validating instances decide each "
            "change of level."
        ),
        "governance": {
            "signatories": list(board.signatories),
            "consulted": dict(board.consulted),
            "minutes": board.minutes_ref,
            "decided_on": board.decided_on.isoformat(),
            "max_feed_mode": board.max_feed_mode,
        },
        "tasks": tasks,
    }


def render_markdown(d: Mapping[str, Any], lang: str = "en") -> str:
    es = lang == "es"
    head = (
        "| Tarea | Nivel | Techo | n indep. | Concordancia | IA acierta | Personas aciertan "
        "| Brecha de sesgo | Propuesta |"
        if es
        else "| Task | Level | Ceiling | n indep. | Agreement | AI accurate | People accurate | Bias gap | Proposal |"
    )
    rows = [head, "|" + "---|" * 9]

    def f(r: Mapping[str, Any]) -> str:
        return "—" if r["value"] is None else f"{r['value']:.2f} [{r['ci95'][0]:.2f}–{r['ci95'][1]:.2f}]"

    for task, t in d["tasks"].items():
        rows.append(
            f"| {task} | {t['level_now']} | {t['board_ceiling']} | {t['independent_n']} | {f(t['agreement_human_ai'])} "
            f"| {f(t['ai_accuracy'])} | {f(t['human_accuracy'])} | {t['automation_bias_gap']} "
            f"| {t['readiness']['proposal']} |"
        )
    return "\n".join(rows) + "\n"


def demo() -> dict[str, Any]:
    """Synthetic quarter of oversight data for three tasks (illustrative; no model is called)."""
    rng = random.Random(1307)  # noqa: S311 - synthetic data, not security
    cats = ("technical", "human", "process", "structural")
    spec = {  # task: (cases, ai accuracy, human accuracy, acceptance when shown, level now)
        "intake": (90, 0.86, 0.84, 0.88, "suggest"),
        "gate": (80, 0.80, 0.86, 0.95, "suggest"),
        "wave_map": (40, 0.82, 0.80, 0.85, "shadow"),
    }
    out: list[Interaction] = []
    for task, (n, p_ai, p_hu, p_acc, lvl) in spec.items():
        for k in range(n):
            rec = f"{task}-{k:03d}"
            truth = rng.choice(cats)
            ai = truth if rng.random() < p_ai else rng.choice([c for c in cats if c != truth])
            hu = truth if rng.random() < p_hu else rng.choice([c for c in cats if c != truth])
            shown = lvl in ("suggest", "draft") and not is_blind(rec, "demo-salt")
            action, reason = "", ""
            if shown:
                action = "accepted" if rng.random() < p_acc else rng.choice(("modified", "rejected"))
                reason = "" if action == "accepted" else "evidence in the record contradicts it"
                hu = ai if action == "accepted" else hu
            conf = "high" if ai == truth and rng.random() < 0.7 else rng.choice(("low", "medium"))
            out.append(
                Interaction(
                    rec, task, shown, hu, ai, truth, action, reason, conf,
                    unsupported_claims=int(rng.random() < 0.05), minutes=round(rng.uniform(8, 20), 1),
                )
            )  # fmt: skip
    board = GovernanceDecision(
        {"intake": "draft", "gate": "suggest", "wave_map": "suggest"},
        governing_body="Board of directors (chair)",
        chief_executive="Chief executive officer",
        technology_lead="Chief information officer",
        consulted={"legal": "Legal representative", "operations": "Operations director", "finance": "Finance director"},
        minutes_ref="board minutes 2026-Q1-04",
        decided_on=date(2026, 3, 31),
    )
    d = dashboard(out, {t: s[4] for t, s in spec.items()}, board)
    d["markdown"] = render_markdown(d)
    return d
