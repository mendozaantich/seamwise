# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Counterexamples (document Section 10, Table 10.2; introduced in v1.3).

The running case shows the gate saying "yes". These tests show that it can also say "no" for the
right reason, and that it can miss a real hybrid when the wave map is incomplete. A test suite that
only reproduces the author's own positive case proves internal consistency, not discrimination."""

from seamwise import Outcome, assess_pair, precision_recall
from seamwise import running_case as rc


def test_D_co_occurrence_is_not_a_collision():
    wa, _ = rc.waves()
    c = assess_pair(wa, rc.wave_d(), rc.WINDOW)
    assert (c.temporal, c.spatial, c.magnitude, c.interaction) == (True, True, True, False)
    assert c.shared_near_zone == frozenset({"planning"}) and not c.shared_dependencies
    assert c.outcome is Outcome.CO_OCCURRENCE  # logged; no hybrid record is opened


def test_D_effective_band_is_3_without_escalation():
    assert rc.wave_d().sizing.effective_band == 3


def test_E_miss_when_the_shared_dependency_is_not_mapped():
    _, wb = rc.waves()
    c = assess_pair(wb, rc.wave_e(), rc.WINDOW)
    assert c.temporal and c.magnitude
    assert not c.spatial and not c.interaction
    assert c.outcome is Outcome.NO_COLLISION  # false negative: the hybrid appears later


def test_E_flagged_once_the_dependency_is_recorded():
    c = assess_pair(rc.wave_b_corrected(), rc.wave_e(), rc.WINDOW)
    assert c.outcome is Outcome.COLLISION
    assert c.shared_dependencies == frozenset({"contract-labor pool"})


def test_the_miss_counts_against_recall():
    """Scored as in the pilot (13.2): flagged {A x B}; true hybrids {A x B, B x E}."""
    precision, recall = precision_recall({"A-B"}, {"A-B", "B-E"})
    assert precision == 1.0 and recall == 0.5
