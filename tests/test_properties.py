# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Property-based tests: invariants that must hold for EVERY valid input, not just chosen examples."""

from dataclasses import replace

from hypothesis import given, settings
from hypothesis import strategies as st

from seamwise import Archetype, Criticality, Measure, RootCause, SizingInput, size

finite = st.floats(min_value=0, max_value=10_000, allow_nan=False, allow_infinity=False)
pct = st.floats(min_value=0, max_value=100, allow_nan=False, allow_infinity=False)

inputs = st.builds(
    SizingInput,
    problem_id=st.just("P"),
    archetype=st.sampled_from(list(Archetype)),
    root_cause=st.sampled_from(list(RootCause)),
    time_hours=finite,
    cost_pct=finite,
    impact_pct=pct,
    additional_units=st.integers(0, 20),
    external_parties=st.integers(0, 5),
    enterprise_wide=st.booleans(),
    reversibility_band=st.integers(1, 5),
    escalation_test_met=st.booleans(),
    authority_change_across_units=st.booleans(),
    criticality=st.sampled_from(list(Criticality)),
)


@settings(max_examples=400)
@given(inputs)
def test_bands_in_range_and_effective_not_below_composite(x):
    r = size(x)
    assert all(1 <= b <= 5 for b in r.base_bands.values())
    assert r.composite_base_band == max(r.base_bands.values())
    assert r.composite_base_band <= r.effective_band <= 5
    if x.criticality is Criticality.CRITICAL_PROCESS:
        assert r.effective_band >= 4 and r.deep_mode_mandatory
    if x.criticality is Criticality.SAFETY_HARM:
        assert r.effective_band == 5


@settings(max_examples=400)
@given(
    inputs,
    st.sampled_from(["time_hours", "cost_pct", "impact_pct", "additional_units", "reversibility_band"]),
    st.floats(min_value=1.0, max_value=4.0),
)
def test_monotonic_worse_input_never_lowers_effective_band(x, field, factor):
    """Making any single measure worse must never make the problem look less severe."""
    current = getattr(x, field)
    if field == "reversibility_band":
        worse = min(5, current + 1)
    elif field == "additional_units":
        worse = current + 1
    elif field == "impact_pct":
        worse = min(100.0, current * factor + 1)
    else:
        worse = current * factor + 1
    assert size(replace(x, **{field: worse})).effective_band >= size(x).effective_band


@settings(max_examples=200)
@given(inputs)
def test_deterministic(x):
    assert size(x) == size(x)


@given(inputs)
def test_human_root_cause_never_escalates(x):
    r = size(replace(x, root_cause=RootCause.HUMAN))
    assert r.escalation_step == 0
    assert r.base_bands[Measure.REACH] >= 1
