# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The document's running case, reproduced end to end (Figure 3 / Section 10). If any of these
tests fails, the code no longer matches the published text."""

from seamwise import (
    Interference,
    Mode,
    Outcome,
    PreventionAnswer,
    RootCause,
    assess_pair,
    cause_effect_rank,
    congruence,
    impact_decays,
    open_hybrid,
    select_mode,
    size,
    trigger,
    wave_state,
)
from seamwise import Measure as M
from seamwise import running_case as rc


def test_step1_monitoring_rule_b_fires():
    t = trigger(rc.CATALYST, rc.CATALYST_OBS, rc.ARCH)
    assert t.fired and t.rule is not None and t.rule.startswith("b:")


def test_step2_size_A_table_3_5_1():
    r = size(rc.A)
    assert dict(r.base_bands) == {M.TIME: 3, M.COST: 3, M.IMPACT: 3, M.REACH: 3, M.REVERSIBILITY: 2}
    assert (r.composite_base_band, r.escalation_step, r.primary_convergence, r.effective_band) == (3, 1, 0, 4)


def test_step3_size_B_table_3_5_1():
    r = size(rc.B)
    assert dict(r.base_bands) == {M.TIME: 3, M.COST: 2, M.IMPACT: 3, M.REACH: 3, M.REVERSIBILITY: 3}
    assert (r.escalation_step, r.primary_convergence, r.effective_band) == (1, 0, 4)  # +2 not used: Reach B3


def test_step5_collision_table_4_4_2():
    wa, wb = rc.waves()
    c = assess_pair(wa, wb, rc.WINDOW)
    assert (c.temporal, c.spatial, c.magnitude, c.interaction) == (True, True, True, True)
    assert c.outcome is Outcome.COLLISION and "parts release" in c.shared_near_zone


def test_step6_hybrid_C_table_4_4_3():
    wa, wb = rc.waves()
    h = open_hybrid(
        "C",
        assess_pair(wa, wb, rc.WINDOW),
        Interference.CONSTRUCTIVE,
        "Planning supervisor (interim)",
        PreventionAnswer.NO_OWNER_HANDOFF_SEQUENCING_OR_RULE,
        rc.C,
    )
    assert h.parents == ("A", "B") and h.root_cause is RootCause.PROCESS
    s = h.sizing
    assert dict(s.base_bands) == {M.TIME: 4, M.COST: 4, M.IMPACT: 4, M.REACH: 4, M.REVERSIBILITY: 2}
    assert (s.composite_base_band, s.escalation_step, s.primary_convergence, s.effective_band) == (4, 1, 1, 5)
    assert s.effective_band > max(wa.sizing.effective_band, wb.sizing.effective_band)


def test_step7_mode_and_congruence():
    a, b, c = size(rc.A), size(rc.B), size(rc.C)
    assert select_mode(a)[0] is Mode.DEEP and select_mode(b)[0] is Mode.DEEP
    mode, reasons = select_mode(c, collision_detected=True)
    assert mode is Mode.DEEP and "collision detected" in reasons
    g = congruence(c, actual_tier=2)
    assert (g.required_tier, g.verdict) == (5, "under-reaction")


def test_matrices_and_propagation_for_C():
    assert [t for _, t in cause_effect_rank(rc.CAUSE_EFFECT_C)] == [27, 21, 15, 2]
    assert impact_decays(rc.IMPACT_MATRIX_C)["decays"] is True
    assert wave_state(rc.IMPACT_MATRIX_C, new_unit_or_external_joined=True) == "resonating"


def test_results_carry_canonical_provenance():
    r = size(rc.A)
    assert r.ruleset_id == "wpc-1.1" and r.ruleset_canonical and len(r.input_sha256) == 64
