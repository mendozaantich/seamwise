# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Rule-level tests: each v1.1 clarification (A1-A11) and every table edge."""

import math
import random
from dataclasses import replace

import pytest

from seamwise import (
    Archetype,
    Catalyst,
    Criticality,
    Interference,
    Mode,
    Outcome,
    OverrideNotAuthorized,
    PreventionAnswer,
    RootCause,
    RuleViolation,
    SizingInput,
    ValidationError,
    Wave,
    assess_all,
    assess_pair,
    band_from_boundaries,
    calibrate,
    find_clusters,
    light_summary,
    open_hybrid,
    override,
    reach_band,
    reclassify,
    rhythm,
    size,
    trigger,
)
from seamwise import Measure as M

H = Archetype.HIGH_CHANGE


def inp(**kw):
    base = {
        "problem_id": "X",
        "archetype": H,
        "root_cause": RootCause.HUMAN,
        "time_hours": 1,
        "cost_pct": 0.1,
        "impact_pct": 1,
        "additional_units": 0,
        "reversibility_band": 1,
    }
    base.update(kw)
    return SizingInput(**base)


# ---- A1/A2: one lower-inclusive convention everywhere ----
def test_a1_lower_inclusive_archetype_boundaries():
    assert band_from_boundaries(3.99, (4, 24, 72, 168)) == 1
    assert band_from_boundaries(4, (4, 24, 72, 168)) == 2


def test_a2_calibrated_bands_lower_inclusive_in_z():
    random.seed(7)
    t = calibrate([math.exp(random.gauss(math.log(6), 0.4)) for _ in range(80)], M.TIME, H)
    assert t is not None
    b2, b3, _, _ = t.boundaries_raw()
    assert t.band(b2 * 0.999999) == 1 and t.band(b3 * 1.000001) == 3


# ---- A3/A4/A5: calibration ----
def test_a3_exclusion_uses_archetype_table_and_a4_zeros():
    random.seed(1)
    routine = [math.exp(random.gauss(math.log(6), 0.4)) for _ in range(60)]
    t = calibrate([*routine, 500, 600, 0, 0], M.TIME, H)
    assert t is not None and (t.n, t.excluded_band4plus, t.excluded_zero) == (60, 2, 2)
    assert t.band(0) == 1


def test_a5_drift_guard_on_lower_b3_boundary():
    random.seed(2)
    chronic = [math.exp(random.gauss(math.log(50), 0.3)) for _ in range(60)]
    t = calibrate(chronic, M.TIME, H)
    assert t is not None and t.drift_alert and t.b3_lower_raw > t.archetype_b3_lower * 1.5


def test_calibration_minimum_sample_and_scope():
    assert calibrate([5.0] * 29, M.TIME, H) is None
    assert calibrate([5.0] * 40, M.TIME, H) is None  # no spread: archetype governs
    with pytest.raises(ValidationError):
        calibrate([1.0] * 40, M.IMPACT, H)
    with pytest.raises(ValidationError):
        calibrate([1.0, float("nan")] * 20, M.TIME, H)


# ---- A6: Reach ----
@pytest.mark.parametrize(
    ("units", "ext", "ent", "band"),
    [
        (0, 0, False, 1),
        (1, 0, False, 2),
        (3, 0, False, 3),
        (4, 0, False, 4),
        (0, 1, False, 4),
        (0, 2, False, 5),
        (0, 0, True, 5),
    ],
)
def test_a6_reach_table(units, ext, ent, band):
    assert reach_band(units, ext, ent) == band


# ---- composite, escalation, convergence (A11), criticality ----
def test_no_escalation_below_band_3():
    r = size(inp(root_cause=RootCause.STRUCTURAL, time_hours=5))
    assert (r.composite_base_band, r.escalation_step, r.effective_band) == (2, 0, 2)


def test_secondary_only_driver_defers_escalation():
    r = size(inp(root_cause=RootCause.STRUCTURAL, time_hours=100))
    assert not r.driven_by_primary and r.escalation_deferred and r.effective_band == 4


def test_a11_deferral_with_convergence_is_moot():
    r = size(inp(root_cause=RootCause.STRUCTURAL, time_hours=500, impact_pct=25, additional_units=4))
    assert r.escalation_deferred and r.primary_convergence == 1 and r.effective_band == 5


def test_structural_plus_two_needs_both_parts():
    assert (
        size(
            inp(root_cause=RootCause.STRUCTURAL, impact_pct=10, additional_units=4, authority_change_across_units=True)
        ).escalation_step
        == 2
    )
    assert size(inp(root_cause=RootCause.STRUCTURAL, impact_pct=10, additional_units=4)).escalation_step == 1


def test_process_needs_observable_test():
    assert size(inp(root_cause=RootCause.PROCESS, impact_pct=10)).escalation_step == 0
    assert size(inp(root_cause=RootCause.PROCESS, impact_pct=10, escalation_test_met=True)).escalation_step == 1


def test_criticality_floor_and_safety():
    r = size(inp(criticality=Criticality.CRITICAL_PROCESS))
    assert r.effective_band == 4 and r.criticality_floor_applied and r.deep_mode_mandatory
    assert size(inp(criticality=Criticality.SAFETY_HARM)).effective_band == 5


def test_overrides_replace_missing_raw_values():
    r = size(inp(time_hours=None, band_overrides={M.TIME: 3}))
    assert r.base_bands[M.TIME] == 3
    with pytest.raises(ValidationError):
        size(inp(time_hours=None))


# ---- input validation (fail fast, never guess) ----
@pytest.mark.parametrize(
    "bad",
    [
        {"time_hours": -1},
        {"impact_pct": 101},
        {"cost_pct": float("inf")},
        {"reversibility_band": 6},
        {"additional_units": 1.5},
        {"problem_id": "bad id"},
        {"problem_id": ""},
        {"enterprise_wide": "yes"},
        {"band_overrides": {M.TIME: 0}},
    ],
)
def test_invalid_inputs_rejected(bad):
    with pytest.raises(ValidationError):
        inp(**bad)


def test_inputs_are_immutable():
    x = inp()
    with pytest.raises(AttributeError):
        x.time_hours = 5  # type: ignore[misc]
    with pytest.raises(TypeError):
        x.band_overrides[M.TIME] = 2  # type: ignore[index]


# ---- collision gate (A7, A8) ----
def _wave(pid, direct, adj=(), peri=(), deps=(), impact=10, frm=0, to=30):
    return Wave(
        size(inp(problem_id=pid, impact_pct=impact)),
        frm,
        to,
        frozenset(direct),
        frozenset(adj),
        frozenset(peri),
        frozenset(deps),
    )


def test_a7_waves_must_overlap_each_other_inside_window():
    a = _wave("a", {"x"}, deps={"d"}, frm=0, to=10)
    b = _wave("b", {"x"}, deps={"d"}, frm=20, to=30)
    assert assess_pair(a, b, (0, 30)).outcome is Outcome.NO_COLLISION  # both in window, never together
    c = _wave("c", {"x"}, deps={"d"}, frm=40, to=50)
    d = _wave("d", {"x"}, deps={"d"}, frm=40, to=50)
    assert assess_pair(c, d, (0, 30)).temporal is False  # together, but outside the window


def test_a8_magnitude_on_base_bands():
    lo = Wave(
        size(inp(problem_id="lo", root_cause=RootCause.STRUCTURAL, impact_pct=3, time_hours=30)),
        0,
        30,
        frozenset({"x"}),
        dependencies=frozenset({"d"}),
    )
    other = _wave("o", {"x"}, deps={"d"})
    assert lo.sizing.effective_band >= 3 and assess_pair(lo, other, (0, 30)).magnitude is False


def test_watch_co_occurrence_and_clusters():
    assert (
        assess_pair(
            _wave("a", {"x"}, peri={"z"}, deps={"d"}), _wave("b", {"y"}, peri={"z"}, deps={"d"}), (0, 30)
        ).outcome
        is Outcome.WATCH
    )
    assert (
        assess_pair(_wave("a", {"x"}, deps={"d1"}), _wave("b", {"x"}, deps={"d2"}), (0, 30)).outcome
        is Outcome.CO_OCCURRENCE
    )
    ws = [_wave(p, {"hand-off"}) for p in "abc"]
    assert find_clusters(ws) == [{"parents": ["a", "b", "c"], "shared_elements": ["hand-off"]}]
    assert len(assess_all(ws, (0, 30))) == 3


def test_collision_input_errors():
    a = _wave("a", {"x"})
    with pytest.raises(ValidationError):
        assess_pair(a, a, (0, 30))
    with pytest.raises(ValidationError):
        assess_all([a, a], (0, 30))
    with pytest.raises(ValidationError):
        _wave("z", {"x"}, frm=10, to=1)


# ---- hybrid ----
def _collision():
    return assess_pair(_wave("a", {"x"}, deps={"d"}), _wave("b", {"x"}, deps={"d"}), (0, 30))


def test_hybrid_rules():
    with pytest.raises(RuleViolation):
        open_hybrid(
            "h", _collision(), Interference.CONSTRUCTIVE, " ", PreventionAnswer.INDIVIDUAL_KNOWLEDGE_OR_SKILL_GAP, inp()
        )
    with pytest.raises(RuleViolation):
        open_hybrid(
            "h",
            _collision(),
            Interference.DESTRUCTIVE,
            "Ana",
            PreventionAnswer.INDIVIDUAL_KNOWLEDGE_OR_SKILL_GAP,
            inp(),
        )
    with pytest.raises(ValidationError):
        open_hybrid(
            "a",
            _collision(),
            Interference.CONSTRUCTIVE,
            "Ana",
            PreventionAnswer.INDIVIDUAL_KNOWLEDGE_OR_SKILL_GAP,
            inp(),
        )
    co = assess_pair(_wave("a", {"x"}, deps={"d1"}), _wave("b", {"x"}, deps={"d2"}), (0, 30))
    with pytest.raises(RuleViolation):
        open_hybrid(
            "h", co, Interference.CONSTRUCTIVE, "Ana", PreventionAnswer.INDIVIDUAL_KNOWLEDGE_OR_SKILL_GAP, inp()
        )


def test_hybrid_root_cause_from_prevention_question_not_from_intake():
    h = open_hybrid(
        "h",
        _collision(),
        Interference.CONSTRUCTIVE,
        "Ana",
        PreventionAnswer.AUTHORITY_REPORTING_OR_GOVERNANCE_DESIGN,
        inp(root_cause=RootCause.HUMAN),
    )
    assert h.root_cause is RootCause.STRUCTURAL and h.sizing.root_cause is RootCause.STRUCTURAL
    assert reclassify(PreventionAnswer.INTERFACE_DATAFLOW_OR_DEPENDENCY_UNTESTED) is RootCause.TECHNICAL


# ---- modes and override ----
def test_override_rules():
    r = size(inp())
    with pytest.raises(OverrideNotAuthorized):
        override(r, Mode.LIGHT, Mode.DEEP, "analyst", "judgment")
    e = override(r, Mode.LIGHT, Mode.DEEP, "analyst", "judgment", sponsor="director")
    assert e.contradicts and e.approved_by == "director"
    crit = size(inp(criticality=Criticality.CRITICAL_PROCESS))
    with pytest.raises(OverrideNotAuthorized):
        override(crit, Mode.DEEP, Mode.LIGHT, "analyst", "busy", sponsor="director")


def test_light_summary():
    s = light_summary(size(inp(impact_pct=25, additional_units=4)))
    assert s["flag"] == "Escalate to Deep Mode" and s["effective"]["light"] == "red"


# ---- monitoring (A9, A10) ----
def test_trigger_rules_and_a9_equal_to_median_breaks_run():
    cat = Catalyst("x", "s", "o", baseline_median=10, measure=M.TIME, cadence="weekly", layer="meso")
    assert trigger(cat, [10, 100], H).rule.startswith("a:")
    assert trigger(cat, [11, 12, 11, 12, 11, 12], H).rule.startswith("c:")
    assert trigger(cat, [11, 12, 10, 12, 11, 12], H).fired is False
    assert trigger(cat, [], H, declared_event="CEO change").rule.startswith("d:")
    assert trigger(replace(cat, baseline_median=None), [100], H).fired is False


def test_a10_rhythm_minimum_sample():
    assert rhythm([7, 7, 7, 7, 7, 7]) == "rhythmic"
    assert rhythm([1, 20, 3, 40, 2, 9]) == "disruptive"
    assert rhythm([7, 7]) == "insufficient data"
