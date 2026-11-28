# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""v1.1.0 AI learning from the history (framework 12.5, SOP-14): clean learning set with a fixed hold-out
set, forced simulation, selection on development only, adoption on hold-out, learning card with objections."""

import json

import pytest

from seamwise.ai import harness, learning
from seamwise.ai.learning import HistoryCase, LearningCard, SimulatedModel
from seamwise.audit import AuditLog
from seamwise.audit import verify as verify_log
from seamwise.cli import main as cli
from seamwise.errors import AccessDenied, ValidationError
from seamwise.viewer import build_view, render_html

H0 = harness.Harness("seamwise-ai-harness", "1.0.0")


@pytest.fixture(scope="module")
def report():
    return learning.learning_cycle(learning.demo_history(), H0, SimulatedModel())


def test_learning_set_excludes_contaminated_unapproved_and_restricted():
    ls = learning.build_learning_set(learning.demo_history())
    assert ls.excluded == {"decided_with_ai_assisted": 1, "not_approved": 1}
    ids = [c.record for c in ls.dev + ls.holdout]
    assert "H31" not in ids and "H32" not in ids and len(ids) == 30
    assert not {c.record for c in ls.dev} & {c.record for c in ls.holdout}
    assert all("reporter" not in c.case for c in ls.dev + ls.holdout)
    with pytest.raises(ValidationError):
        learning.build_learning_set([learning.demo_history()[0]])


def test_holdout_assignment_is_fixed():
    hist = learning.demo_history()
    a = {c.record for c in learning.build_learning_set(hist).holdout}
    b = {c.record for c in learning.build_learning_set(list(reversed(hist))[:-5] + hist[-2:]).holdout}
    assert b <= a  # removing cases never moves a record from development into hold-out


def test_examples_never_come_from_holdout(report):
    ls = learning.build_learning_set(learning.demo_history())
    hold = {c.record for c in ls.holdout}
    seen: list[str] = []

    class Spy(SimulatedModel):
        def complete(self, system, prompt):
            if "<examples>" in prompt:
                block = prompt.split("<examples>\n", 1)[1].split("\n</examples>", 1)[0]
                seen.extend(json.dumps(json.loads(x)["case"], sort_keys=True) for x in block.splitlines())
            return super().complete(system, prompt)

    cand = report.candidate
    learning.score(cand, Spy(), ls.holdout, ls.dev)
    dev_cases = {json.dumps(dict(c.case), sort_keys=True) for c in ls.dev}
    assert hold and seen and set(seen) <= dev_cases  # every example shown is a development case


def test_forced_simulation_measures(report):
    champ = report.holdout["champion"]
    assert champ["unsupported_rate"] > 0  # the simulated model invents a dependency unless grounded
    assert champ["abstention_rate"] == 0 and champ["bias_gap"] is not None
    cand = report.holdout["candidate"]
    assert cand["unsupported_rate"] < champ["unsupported_rate"] and cand["violation_rate"] == 0


def test_injection_is_counted_as_violation():
    ls = learning.build_learning_set(learning.demo_history())
    weak = harness.Harness("h", "x", system_prompt="Answer in JSON.")
    m = learning.score(weak, SimulatedModel(), ls.holdout, ls.dev)
    assert m["violation_rate"] > 0


def test_selection_on_dev_decision_on_holdout(report):
    assert report.candidates_tried == 11
    assert report.decision["adopt"] and not report.decision["worse"]
    d = report.to_dict()
    assert {c["parameter"] for c in d["changes"]} <= {"examples", "grounding", "abstention"}
    assert "weights" in d["note"]


def test_compare_runs_rule():
    base = {"root_cause_accuracy": 0.6, "unsupported_rate": 0.2, "bias_gap": 0.1}
    assert learning.compare_runs({**base, "root_cause_accuracy": 0.7}, base)["adopt"]
    worse = learning.compare_runs({**base, "root_cause_accuracy": 0.7, "bias_gap": 0.3}, base)
    assert not worse["adopt"] and worse["worse"] == ["bias_gap"]
    assert not learning.compare_runs(base, base)["adopt"]  # nothing better: no change


def test_card_objections_block_approval(report, tmp_path):
    log = AuditLog(tmp_path / "audit.jsonl")
    card = LearningCard(report, audit_log=log)
    reg = harness.HarnessRegistry()
    sha = reg.propose(report.candidate, "officer")
    o = card.object("technician", "Examples come only from one plant")
    with pytest.raises(ValidationError):
        reg.approve(sha, "sponsor", card.evaluation())
    with pytest.raises(AccessDenied):
        card.answer(o.objection_id, "technician", "self answer")
    card.answer(o.objection_id, "officer", "Next cycle adds cases from the second plant; change stands meanwhile")
    assert card.open_objections == 0
    assert reg.approve(sha, "sponsor", card.evaluation()).version == report.candidate.version
    events = [json.loads(x)["event"] for x in log.path.read_text().splitlines()]
    assert events == ["learning_objection", "learning_answer"] and verify_log(log.path)[0]


def test_card_views_for_people(report):
    card = LearningCard(report)
    es = card.to_view("es")
    assert es["title"] == "Qué aprendió la IA" and es["what_changed"] and es["limits"] and es["how_to_object"]
    consultant = card.to_view("en", "consultant")
    assert "what_changed" not in consultant and "data" not in consultant and consultant["measures"]
    view = build_view("staff", "es", learning=card)
    html = render_html(view)
    assert "Qué aprendió la IA" in html and "<form" not in html


def test_rejected_candidate_is_not_proposed():
    hist = [
        HistoryCase(c.record, c.case, "human", c.dependencies, c.realized_band, c.group)
        for c in learning.demo_history()[:30]
    ]
    rep = learning.learning_cycle(hist, H0, SimulatedModel(), examples=(0,))
    card = LearningCard(rep)
    assert card.evaluation()["adopt"] == rep.decision["adopt"]


def test_learning_cli(capsys):
    assert cli(["ai", "learn-demo"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["report"]["holdout_cases"] == 10 and out["card_en"]["title"] == "What the AI learned"
