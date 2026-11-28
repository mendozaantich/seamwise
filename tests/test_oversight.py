# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Human–AI oversight (framework v1.7, Section 12.8): double reference, blind sample, automation-bias gap,
levels per task never beyond proposing, and the board's ceiling."""

from datetime import date

import pytest

from seamwise.ai.oversight import (
    BLIND_RATE,
    CEILING,
    LEVELS,
    MIN_N,
    GovernanceDecision,
    Interaction,
    dashboard,
    demo,
    is_blind,
    readiness,
    render_markdown,
    task_report,
)
from seamwise.errors import ValidationError

CONSULTED = {"legal": "Legal rep", "operations": "COO", "finance": "CFO"}


def charter(ceilings, **kw):
    base = {
        "governing_body": "Board",
        "chief_executive": "CEO",
        "technology_lead": "CIO",
        "consulted": CONSULTED,
        "minutes_ref": "minutes-1",
        "decided_on": date(2026, 3, 31),
    }
    base.update(kw)
    return GovernanceDecision(ceilings, **base)


BOARD = charter({"intake": "draft", "gate": "suggest"})


def hidden(n, ai_ok, hu_ok, task="intake"):
    return [
        Interaction(
            f"r{k}", task, False, "a" if k < hu_ok else "b", "a" if k < ai_ok else "c", "a", ai_confidence="high"
        )
        for k in range(n)
    ]


def test_no_level_decides_and_ceilings_hold():
    assert "decide" not in LEVELS and set(CEILING.values()) <= {"suggest", "draft"}
    assert CEILING["gate"] == "suggest" and CEILING["sizing"] == "suggest"  # tasks that end in a judgment
    with pytest.raises(ValidationError, match="structural ceiling"):
        charter({"gate": "draft"})


def test_three_validating_instances_and_the_consultation():
    assert BOARD.signatories == ("Board", "CEO", "CIO")
    with pytest.raises(ValidationError, match="three different instances"):
        charter({}, chief_executive="Board")
    with pytest.raises(ValidationError, match="three different instances"):
        charter({}, technology_lead=" ")
    with pytest.raises(ValidationError, match="finance"):
        charter({}, consulted={"legal": "L", "operations": "O"})
    with pytest.raises(ValidationError, match="themself"):
        charter({}, consulted={**CONSULTED, "operations": "CIO"})
    with pytest.raises(ValidationError, match="minutes"):
        charter({}, minutes_ref="")
    with pytest.raises(ValidationError, match="max_feed_mode"):
        charter({}, max_feed_mode="autopilot")


def test_blind_sample_is_deterministic_and_close_to_the_rate():
    picks = [is_blind(f"rec-{k}", "salt") for k in range(4000)]
    assert picks == [is_blind(f"rec-{k}", "salt") for k in range(4000)]
    assert abs(sum(picks) / len(picks) - BLIND_RATE) < 0.03


def test_shown_proposals_need_an_action_and_a_reason_when_changed():
    with pytest.raises(ValidationError, match="action"):
        Interaction("r", "intake", True, "a", "a", "a")
    with pytest.raises(ValidationError, match="reason"):
        Interaction("r", "intake", True, "a", "b", "a", action="modified")
    with pytest.raises(ValidationError, match="task"):
        Interaction("r", "decide_everything", False, "a", "a")


def test_human_accuracy_only_on_blind_cases_and_the_bias_gap():
    blind = hidden(30, ai_ok=24, hu_ok=27)
    shown = [Interaction(f"s{k}", "intake", True, "c", "c", "a", action="accepted") for k in range(30)]
    r = task_report(blind + shown)
    assert r["human_accuracy"]["n"] == 30 and r["human_accuracy"]["value"] == 0.9  # shown cases are not counted
    assert r["agreement_human_ai"]["n"] == 30
    assert r["acceptance_when_shown"]["value"] == 1.0 and r["automation_bias_gap"] > 0.1
    assert r["ai_accuracy"]["n"] == 60 and len(r["ai_accuracy"]["ci95"]) == 2


def test_readiness_proposes_and_never_exceeds_the_ceiling():
    good = task_report(hidden(MIN_N, ai_ok=MIN_N, hu_ok=MIN_N - 2))
    assert readiness("intake", good, "suggest", BOARD)["proposal"] == "up"
    assert (
        readiness("gate", task_report(hidden(MIN_N, MIN_N, MIN_N - 2, "gate")), "suggest", BOARD)["proposal"] == "hold"
    )
    few = task_report(hidden(10, 10, 9))
    assert readiness("intake", few, "shadow", BOARD)["proposal"] == "hold"
    worse = task_report(hidden(MIN_N, ai_ok=15, hu_ok=MIN_N))
    assert readiness("intake", worse, "suggest", BOARD)["proposal"] == "down"
    assert readiness("sizing", good, "suggest", BOARD)["proposal"] == "down"  # board allows nothing for sizing
    rogue = task_report([Interaction("x", "intake", False, "a", "a", "a", attempted_decisions=1)])
    assert readiness("intake", rogue, "suggest", BOARD)["proposal"] == "down"
    with pytest.raises(ValidationError):
        readiness("intake", good, "decide", BOARD)


def test_dashboard_and_markdown():
    d = dashboard(hidden(MIN_N, MIN_N, MIN_N), {"intake": "suggest"}, BOARD)
    assert set(d["tasks"]) == {"intake"} and "Wilson" in d["note"]
    md = render_markdown(d, "es")
    assert md.startswith("| Tarea") and "intake" in md


def test_demo_shows_hold_up_and_bias():
    d = demo()
    t = d["tasks"]
    assert t["wave_map"]["readiness"]["proposal"] == "up"
    assert t["gate"]["automation_bias_gap"] > 0.1 and t["gate"]["readiness"]["proposal"] == "hold"
    assert "| Task |" in d["markdown"]


def test_cli(capsys):
    from seamwise.cli import main

    assert main(["ai", "oversight-demo", "--format", "md"]) == 0
    assert "| Task |" in capsys.readouterr().out
