# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Executable acceptance criteria in natural language (BDD, Gherkin): tests/features/*.feature.

They verify that the software does what the document says. Validation with users is the retrospective
pilot (Section 13, SOP-12); no automated scenario replaces it."""

from datetime import datetime, timedelta, timezone

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from seamwise import running_case as rc
from seamwise.ai.policy import AI_STAGES, AiControl, AiPolicy, AiState
from seamwise.collision import Outcome, assess_pair
from seamwise.pilot import precision_recall, weighted_kappa
from seamwise.response import select_mode
from seamwise.security.fields import RESTRICTED_FIELDS
from seamwise.security.governance import Grant, Profile, Registry
from seamwise.sizing import size

scenarios("features")
T0 = datetime.now(timezone.utc) - timedelta(minutes=1)


@pytest.fixture
def ctx():
    return {}


# ---- running case -------------------------------------------------------------------------------------
@given(parsers.parse("problem {record} of the running case"))
def _problem(ctx, record):
    ctx["input"] = getattr(rc, record)


@when("it is sized with the canonical rule set")
def _size(ctx):
    ctx["result"] = size(ctx["input"])


@then(parsers.parse("its composite base band is {n:d}"))
def _composite(ctx, n):
    assert ctx["result"].composite_base_band == n


@then(parsers.parse("its effective band is {n:d}"))
def _effective(ctx, n):
    assert ctx["result"].effective_band == n


@given("the waves of changes A and B")
def _ab(ctx):
    ctx["pair"] = rc.waves()


@given("the waves of A and of counterexample D")
def _ad(ctx):
    ctx["pair"] = (rc.waves()[0], rc.wave_d())


@given("the wave of B mapped without the contract-labor pool and the wave of E")
def _be(ctx):
    ctx["pair"] = (rc.waves()[1], rc.wave_e())


@when("the wave of B is corrected with the contract-labor pool")
def _b_fixed(ctx):
    ctx["pair"] = (rc.wave_b_corrected(), rc.wave_e())


@when("the collision gate assesses the pair")
def _gate(ctx):
    ctx["gate"] = assess_pair(*ctx["pair"], rc.WINDOW)


@then("all four criteria are met")
def _four(ctx):
    g = ctx["gate"]
    assert g.temporal and g.spatial and g.magnitude and g.interaction


@then("criterion 4 is not met")
def _no4(ctx):
    assert not ctx["gate"].interaction


@then("the outcome is a collision")
def _coll(ctx):
    assert ctx["gate"].outcome is Outcome.COLLISION


@then("the outcome is co-occurrence")
def _cooc(ctx):
    assert ctx["gate"].outcome is Outcome.CO_OCCURRENCE


@then("the outcome is no collision")
def _none(ctx):
    assert ctx["gate"].outcome is not Outcome.COLLISION


@given("hybrid C sized with effective band 5")
def _c(ctx):
    ctx["result"] = size(rc.C)
    assert ctx["result"].effective_band == 5


@when("the mode is selected after a detected collision")
def _mode(ctx):
    ctx["mode"] = select_mode(ctx["result"], collision_detected=True)


@then("the mode is Deep")
def _deep(ctx):
    mode, _reasons = ctx["mode"]
    assert mode.value == "deep"


# ---- governance -------------------------------------------------------------------------------------------
@given("an organization with a governance officer and a sponsor")
def _org(ctx):
    reg = Registry()
    for u, p in (("officer", Profile.GOVERNANCE_OFFICER), ("sponsor", Profile.SPONSOR)):
        reg.bootstrap(Grant(u, "T", p, frozenset({"*"}), "platform", "legal", T0, T0 + timedelta(days=90), True, "ref"))
    ctx["reg"], ctx["ai"] = reg, AiControl(reg)


@then("AI assistance is off at every stage")
def _off(ctx):
    assert all(ctx["ai"].state_for("T", s) is AiState.OFF for s in AI_STAGES)


@when("the governance officer enables shadow mode for intake with the sponsor's approval")
def _enable(ctx):
    ctx["ai"].enable(
        AiPolicy(
            "T", AiState.SHADOW, frozenset({"intake"}), "officer", "sponsor", T0, T0 + timedelta(days=30), "a" * 64
        )
    )


@then("AI assistance is in shadow mode at intake")
def _shadow(ctx):
    assert ctx["ai"].state_for("T", "intake") is AiState.SHADOW


@then("AI assistance is off at the collision test")
def _gate_off(ctx):
    assert ctx["ai"].state_for("T", "gate") is AiState.OFF


@when("the sponsor switches AI assistance off")
def _kill(ctx):
    ctx["ai"].disable("T", by="sponsor")


@when("a Deep analyst profile is granted without multi-factor authentication")
def _no_mfa(ctx):
    try:
        ctx["reg"].grant(
            Grant(
                "ana",
                "T",
                Profile.DEEP_ANALYST,
                frozenset({"*"}),
                "officer",
                "sponsor",
                T0,
                T0 + timedelta(days=30),
                False,
                "cert",
            )
        )
        ctx["refused"] = False
    except Exception:
        ctx["refused"] = True


@then("the grant is refused")
def _refused(ctx):
    assert ctx["refused"]


@given("the staff view of the running case")
def _view(ctx):
    from seamwise.viewer import build_view

    ctx["view"] = build_view("staff", "en")


@then("the view contains no restricted field")
def _no_restricted(ctx):
    import json

    keys = set()

    def walk(o):
        if isinstance(o, dict):
            keys.update(o)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(ctx["view"]["content"])
    assert not keys & set(RESTRICTED_FIELDS), keys & set(RESTRICTED_FIELDS)
    assert json.dumps(ctx["view"]).count("@") == 0


@then("the view is read only")
def _ro(ctx):
    assert ctx["view"]["read_only"] is True


# ---- pilot -----------------------------------------------------------------------------------------------
@given(parsers.parse('two analysts rate ten cases with bands "{a}" and "{b}"'))
def _raters(ctx, a, b):
    ctx["kappa"] = weighted_kappa([int(x) for x in a.split()], [int(x) for x in b.split()])


@then(parsers.parse("the weighted kappa is at least {t:f}"))
def _kappa(ctx, t):
    assert ctx["kappa"] >= t


@given(parsers.parse('flagged collisions "{f}" and confirmed collisions "{c}"'))
def _flags(ctx, f, c):
    ctx["pr"] = precision_recall({x.strip() for x in f.split(",")}, {x.strip() for x in c.split(",")})


@then(parsers.parse("precision is {p:f} and recall is {r:f}"))
def _pr(ctx, p, r):
    assert round(ctx["pr"][0], 3) == p and round(ctx["pr"][1], 3) == r


# ---- knowledge -------------------------------------------------------------------------------------------
@given("the lessons of cases C, D and E reviewed by the data steward and approved by the sponsor")
def _kb(ctx):
    from seamwise.knowledge import demo as kd
    from seamwise.knowledge.base import KnowledgeBase, capture

    reg = Registry()
    for u, p in (("officer", Profile.GOVERNANCE_OFFICER), ("sponsor", Profile.SPONSOR)):
        reg.bootstrap(Grant(u, "T", p, frozenset({"*"}), "platform", "legal", T0, T0 + timedelta(days=90), True, "ref"))
    reg.grant(
        Grant(
            "steward",
            "T",
            Profile.DATA_STEWARD,
            frozenset({"*"}),
            "officer",
            "sponsor",
            T0,
            T0 + timedelta(days=90),
            True,
        )
    )
    kb = KnowledgeBase(reg, "T")
    for c in kd.CLOSURES:
        lsn = kb.add(capture(c, "T", "analyst"))
        kb.review(lsn.lesson_id, "steward")
        kb.approve(lsn.lesson_id, "sponsor")
    ctx["kb"], ctx["kd"] = kb, kd


@when("a new case with a process root cause, a constructive collision and a removed approval role is opened")
def _search(ctx):
    from seamwise.knowledge.retrieve import similar

    ctx["matches"] = similar(ctx["kb"], ctx["kd"].NEW_CASE_F)


@then("the most similar lesson is the one from hybrid C")
def _top(ctx):
    assert "C" in ctx["matches"][0].lesson.source_records


@then("the match explains that the approval role is a shared dependency")
def _why(ctx):
    assert any("approval role" in r for r in ctx["matches"][0].reasons)


@when("the data steward captures a new lesson and tries to review it")
def _self_review(ctx):
    from seamwise.knowledge.base import capture

    lsn = ctx["kb"].add(capture({**ctx["kd"].CLOSURES[0], "records": ["Z"]}, "T", "steward"))
    try:
        ctx["kb"].review(lsn.lesson_id, "steward")
        ctx["refused"] = False
    except Exception:
        ctx["refused"] = True


@then("the review is refused")
def _review_refused(ctx):
    assert ctx["refused"]
