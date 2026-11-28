# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Sizing Matrix (document v1.1, Section 3): base bands, worst-of composite, escalation
(Table 3.10), Primary Convergence Modifier (Table 3.11) and criticality floor.

Pure functions: no I/O, no global state, deterministic. Safe to run concurrently and to scale
horizontally (one call per problem)."""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Mapping, Sequence

from .calibration import CalibratedTable
from .errors import ValidationError
from .model import PRIMARY, SECONDARY, Criticality, Measure, RootCause, SizingInput, SizingResult
from .ruleset import Ruleset, canonical
from .serialization import input_digest


def band_from_boundaries(value: float, lower_bounds: Sequence[float]) -> int:
    """Lower-inclusive banding (v1.1, Section 3.2): Band = 1 + number of boundaries <= value."""
    if value < 0:
        raise ValidationError("raw values must be non-negative")
    return 1 + bisect_right(list(lower_bounds), value)


def reach_band(
    additional_units: int, external_parties: int = 0, enterprise_wide: bool = False, ruleset: Ruleset | None = None
) -> int:
    """Table 3.5 (v1.1): the band is the highest condition met; Band 5 = two or more externals."""
    r = (ruleset or canonical()).section("reach")
    if enterprise_wide or external_parties >= r["b5_external"]:
        return 5
    if additional_units >= r["b4_units"] or external_parties >= r["b4_external"]:
        return 4
    if additional_units >= r["b3_units"]:
        return 3
    if additional_units >= r["b2_units"]:
        return 2
    return 1


def escalation_step(
    root: RootCause, test_met: bool, authority_change: bool, reach: int, ruleset: Ruleset | None = None
) -> int:
    """Table 3.10."""
    if root is RootCause.HUMAN:
        return 0
    if root in (RootCause.PROCESS, RootCause.TECHNICAL):
        return 1 if test_met else 0
    plus2_reach = (ruleset or canonical()).section("escalation")["structural_plus2_reach_band"]
    return 2 if (authority_change and reach >= plus2_reach) else 1


def size(
    inp: SizingInput, *, ruleset: Ruleset | None = None, calibrated: Mapping[Measure, CalibratedTable] | None = None
) -> SizingResult:
    """Size one problem. `calibrated` maps TIME / COST to tables that replace the archetype table
    once the organization has >= `min_sample` routine observations (Section 3.3)."""
    rs = ruleset or canonical()
    calibrated = calibrated or {}
    trace: list[str] = []
    bands: dict[Measure, int] = {}

    raw = {Measure.TIME: inp.time_hours, Measure.COST: inp.cost_pct, Measure.IMPACT: inp.impact_pct}
    for m, value in raw.items():
        if m in inp.band_overrides:
            bands[m] = inp.band_overrides[m]
            trace.append(f"{m.value}: B{bands[m]} (analyst override, no raw value)")
        elif value is None:
            raise ValidationError(f"{inp.problem_id}: missing raw value for {m.value}")
        elif m in calibrated:
            bands[m] = calibrated[m].band(value)
            trace.append(f"{m.value}: {value:g} -> B{bands[m]} (calibrated table, n={calibrated[m].n})")
        else:
            bands[m] = band_from_boundaries(value, rs.boundaries(m, inp.archetype))
            trace.append(f"{m.value}: {value:g} -> B{bands[m]} (archetype {inp.archetype.value})")

    if Measure.REACH in inp.band_overrides:
        bands[Measure.REACH] = inp.band_overrides[Measure.REACH]
        trace.append(f"reach: B{bands[Measure.REACH]} (analyst override)")
    elif inp.additional_units is None:
        raise ValidationError(f"{inp.problem_id}: missing reach (additional_units)")
    else:
        bands[Measure.REACH] = reach_band(inp.additional_units, inp.external_parties, inp.enterprise_wide, rs)
        trace.append(f"reach: {inp.additional_units} units, {inp.external_parties} external -> B{bands[Measure.REACH]}")

    rev = inp.band_overrides.get(Measure.REVERSIBILITY, inp.reversibility_band)
    if rev is None:
        raise ValidationError(f"{inp.problem_id}: missing reversibility rubric band")
    bands[Measure.REVERSIBILITY] = rev
    trace.append(f"reversibility: rubric -> B{rev}")

    composite = max(bands.values())
    driven_by_primary = any(bands[m] == composite for m in PRIMARY)
    trace.append(
        f"composite base band = {composite} (worst-of); driven by "
        f"{'a Primary measure' if driven_by_primary else 'Secondary measures only'}"
    )

    step, deferred = 0, False
    if composite >= rs.section("escalation")["min_composite"]:
        candidate = escalation_step(
            inp.root_cause, inp.escalation_test_met, inp.authority_change_across_units, bands[Measure.REACH], rs
        )
        if driven_by_primary:
            step = candidate
            trace.append(f"escalation step +{step} ({inp.root_cause.value}, Table 3.10)")
        else:
            deferred = True
            trace.append(f"escalation step +{candidate} deferred: Secondary-only driver, re-verify at 48 h")
    else:
        trace.append("escalation step not applied (composite base band below threshold)")

    conv = rs.section("convergence")
    at_band = [m.value for m in PRIMARY if bands[m] >= conv["band"]]
    convergence = 1 if len(at_band) >= conv["count"] else 0
    trace.append(f"primary convergence +{convergence} (Primary measures at B{conv['band']}+: {at_band or 'none'})")

    uncapped = composite + step + convergence
    effective = min(5, uncapped)
    crit = rs.section("criticality")
    floor_applied = deep_mandatory = False
    if inp.criticality is Criticality.SAFETY_HARM:
        floor_applied, deep_mandatory = effective < crit["safety_harm_band"], True
        effective = max(effective, crit["safety_harm_band"])
        trace.append("criticality: safety event with potential for harm -> Band 5, Deep Mode mandatory")
    elif inp.criticality is Criticality.CRITICAL_PROCESS:
        floor_applied, deep_mandatory = effective < crit["critical_process_floor"], True
        effective = max(effective, crit["critical_process_floor"])
        trace.append("criticality floor applied: effective band >= 4, Deep Mode mandatory")
    trace.append(f"effective band = {effective}{' (capped at 5)' if uncapped > 5 else ''}")

    return SizingResult(
        inp.problem_id,
        inp.archetype,
        inp.root_cause,
        dict(bands),
        composite,
        driven_by_primary,
        step,
        deferred,
        convergence,
        floor_applied,
        effective,
        deep_mandatory,
        tuple(trace),
        rs.ruleset_id,
        rs.sha256,
        rs.canonical,
        input_digest(inp),
    )


def magnitude_ok(result: SizingResult, ruleset: Ruleset | None = None) -> bool:
    """Collision criterion 3 (v1.1): on base bands, Primary >= 3 or Secondary >= 4."""
    c = (ruleset or canonical()).section("collision")
    b = result.base_bands
    return any(b[m] >= c["primary_min_band"] for m in PRIMARY) or any(
        b[m] >= c["secondary_min_band"] for m in SECONDARY
    )
