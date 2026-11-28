# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The document's hypothetical running case (Sections 1.4-13): CMMS migration (A) + shift
reorganization (B) produce the parts-release approval problem (C). Describes no real organization."""

from __future__ import annotations

from dataclasses import replace

from .collision import Wave
from .model import Archetype, Measure, RootCause, SizingInput
from .monitoring import Catalyst
from .sizing import size

ARCH = Archetype.HIGH_CHANGE
DAY = 24.0
WINDOW = (0, 60)  # two monthly cycles, in day numbers

A = SizingInput(
    "A",
    ARCH,
    RootCause.TECHNICAL,
    time_hours=2 * DAY,
    cost_pct=1.5,
    impact_pct=10,
    additional_units=2,
    reversibility_band=2,
    escalation_test_met=True,
)
B = SizingInput(
    "B",
    ARCH,
    RootCause.STRUCTURAL,
    time_hours=1.5 * DAY,
    cost_pct=0.8,
    impact_pct=12,
    additional_units=3,
    reversibility_band=3,
    authority_change_across_units=True,
)
C = SizingInput(
    "C",
    ARCH,
    RootCause.PROCESS,
    time_hours=5 * DAY,
    cost_pct=3.5,
    impact_pct=25,
    additional_units=4,
    external_parties=1,
    reversibility_band=2,
    escalation_test_met=True,
)


# Stage 2 (Section 2.5): provisional sizing. Values still unknown are recorded as a range of raw values
# (minimum, likely); the likely case is the value later confirmed in Phase 3, so each range contains the
# band confirmed at stage 3. Time is measured (the catalyst), so it is a point, not a range.
PROVISIONAL = {
    "A": (
        replace(A, cost_pct=0.8, impact_pct=6, additional_units=1, reversibility_band=1),
        A,
        replace(A, cost_pct=3.0, impact_pct=20, additional_units=3, reversibility_band=2),
    ),
    "B": (
        replace(B, cost_pct=0.4, impact_pct=6, additional_units=2, reversibility_band=2),
        B,
        replace(B, cost_pct=1.5, impact_pct=25, additional_units=5, reversibility_band=3),
    ),
}


def waves() -> tuple[Wave, Wave]:
    wa = Wave(
        size(A),
        0,
        90,
        direct=frozenset({"parts release", "work-order approval"}),
        adjacent=frozenset({"planning"}),
        peripheral=frozenset({"fleet availability"}),
        dependencies=frozenset({"parts-release approval hand-off", "CMMS routing"}),
    )
    wb = Wave(
        size(B),
        5,
        90,
        direct=frozenset({"parts release", "work-order approval"}),
        adjacent=frozenset({"shift supervision", "planning"}),
        peripheral=frozenset({"fleet availability"}),
        dependencies=frozenset({"parts-release approval hand-off", "approval role"}),
    )
    return wa, wb


CATALYST = Catalyst(
    "median work-order closing time (h)",
    "maintenance system",
    "planning supervisor",
    baseline_median=0.5 * DAY,
    measure=Measure.TIME,
    cadence="weekly",
    layer="meso",
)
CATALYST_OBS = (12.0, 12.0, 48.0, 48.0)
# Routine weekly medians of the catalyst over the last 90 days (13 weeks), as stated in the running case
# (Section 2.3): their median is the 0.5-day baseline, and 13 < 30 keeps the archetype table governing (3.3).
ROUTINE_WEEKLY_HOURS = (11.5, 12.0, 14.0, 10.5, 12.0, 11.0, 13.5, 12.0, 11.0, 12.5, 13.0, 11.5, 12.0)

CAUSE_EFFECT_C = {
    "No interim approval rule during the transition": (9, 9, 9),
    "Approval role eliminated by the reorganization": (9, 9, 3),
    "CMMS routing rule points to the eliminated role": (9, 3, 3),
    "Approver training gap": (1, 1, 0),
}

IMPACT_MATRIX_C = {
    "direct": {"time": 4, "cost": 3, "impact": 4},
    "adjacent": {"time": 4, "cost": 3, "impact": 3},
    "peripheral": {"time": 3, "cost": 2, "impact": 2},
}


# ---------------------------------------------------------------------------------------------
# Counterexamples (document Section 10, Table 10.2; introduced in v1.3). They show where the collision gate
# correctly says "no", and where it fails because the wave map omits a shared dependency.
# ---------------------------------------------------------------------------------------------

D = SizingInput(  # renewal of the depot's cleaning-services contract
    "D",
    ARCH,
    RootCause.TECHNICAL,
    time_hours=1 * DAY,
    cost_pct=0.6,
    impact_pct=8,
    additional_units=1,
    reversibility_band=1,
)
E = SizingInput(  # transfer of the contract-labor pool to a new staffing vendor
    "E",
    ARCH,
    RootCause.STRUCTURAL,
    time_hours=1 * DAY,
    cost_pct=0.9,
    impact_pct=10,
    additional_units=2,
    reversibility_band=2,
)


def wave_d() -> Wave:
    """Shares the planning office with A, but no resource, decision, interface or hand-off:
    criteria 1-3 are met, criterion 4 is not -> co-occurrence, no hybrid record."""
    return Wave(
        size(D),
        10,
        40,
        direct=frozenset({"cleaning schedule"}),
        adjacent=frozenset({"planning"}),
        peripheral=frozenset({"fleet availability"}),
        dependencies=frozenset({"cleaning contract", "vehicle access windows"}),
    )


def wave_e() -> Wave:
    return Wave(
        size(E),
        20,
        60,
        direct=frozenset({"contract-labor scheduling"}),
        adjacent=frozenset({"HR administration"}),
        dependencies=frozenset({"contract-labor pool"}),
    )


def wave_b_corrected() -> Wave:
    """B as it should have been mapped: the new shift pattern relies on contract labor to cover
    night shifts. With the dependency recorded, the gate flags B x E as a collision."""
    _, wb = waves()
    return Wave(
        wb.sizing,
        wb.active_from,
        wb.active_to,
        direct=wb.direct,
        adjacent=wb.adjacent | {"contract-labor scheduling"},
        peripheral=wb.peripheral,
        dependencies=wb.dependencies | {"contract-labor pool"},
    )
