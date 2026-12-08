# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""JSON interchange (schema_version 1). Plain JSON in and out makes the engine usable from any
language or platform: REST, message queues, serverless functions, spreadsheets, BI tools."""

from __future__ import annotations

from collections.abc import Mapping
from enum import Enum
from typing import Any

from .errors import ValidationError
from .model import Archetype, Criticality, Measure, RootCause, SizingInput, SizingResult
from .ruleset import digest

SCHEMA_VERSION = 1
_INPUT_FIELDS = {
    "schema_version",
    "problem_id",
    "archetype",
    "root_cause",
    "time_hours",
    "cost_pct",
    "impact_pct",
    "additional_units",
    "external_parties",
    "enterprise_wide",
    "reversibility_band",
    "escalation_test_met",
    "authority_change_across_units",
    "criticality",
    "band_overrides",
}


def encodable(value: str) -> bool:
    """Whether a string this package has parsed can actually be written back out.

    `json.loads` accepts a lone surrogate escape, and the Python string it produces cannot be encoded
    as UTF-8: it cannot be hashed, written to the audit log, or printed. Every boundary that parses
    somebody else's JSON needs this same question answered, so it is asked in one place rather than
    reimplemented per module -- two copies of a four-line predicate is how the copies drift apart."""
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def find_unencodable(node: Any, where: str = "") -> tuple[str, str] | None:
    """Where the first string in a parsed structure that cannot be written back out sits, or None.

    Returns `(what, where)`: `what` is `"text"` or `"a key"`, and `where` locates it relative to the
    label passed in. `encodable` answers the question for one string; this answers it for a whole
    document, and it lives here for the same reason: two boundaries now need the walk, and two
    copies of it is how the copies drift apart.

    The walk is iterative. What it walks is a structure parsed from somebody else's file, and
    recursing through that is itself the defect guarded at every one of these boundaries.
    """
    stack: list[tuple[str, Any]] = [(where, node)]
    while stack:
        at, cur = stack.pop()
        if isinstance(cur, str):
            if not encodable(cur):
                return "text", at
        elif isinstance(cur, dict):
            for k, v in cur.items():
                if isinstance(k, str) and not encodable(k):
                    return "a key", at
                stack.append((f"{at}, column {k!r}" if at else f"column {k!r}", v))
        elif isinstance(cur, list):
            stack.extend((f"{at}[{j}]", v) for j, v in enumerate(cur))
    return None


def _enum(enum: type[Enum], value: Any, name: str) -> Any:
    try:
        return enum(value)
    except ValueError as exc:
        allowed = ", ".join(e.value for e in enum)
        raise ValidationError(f"{name}: {value!r} is not one of: {allowed}") from exc


def input_from_dict(data: Mapping[str, Any]) -> SizingInput:
    if not isinstance(data, Mapping):
        raise ValidationError("input must be a JSON object")
    unknown = set(data) - _INPUT_FIELDS
    if unknown:
        raise ValidationError(f"unknown fields: {sorted(unknown)}")  # reject, never ignore silently
    if data.get("schema_version", SCHEMA_VERSION) != SCHEMA_VERSION:
        raise ValidationError(f"unsupported schema_version {data.get('schema_version')!r}")
    for req in ("problem_id", "archetype", "root_cause"):
        if req not in data:
            raise ValidationError(f"missing required field {req!r}")
    overrides = data.get("band_overrides") or {}
    if not isinstance(overrides, Mapping):
        raise ValidationError("band_overrides must be an object")
    return SizingInput(
        problem_id=data["problem_id"],
        archetype=_enum(Archetype, data["archetype"], "archetype"),
        root_cause=_enum(RootCause, data["root_cause"], "root_cause"),
        time_hours=data.get("time_hours"),
        cost_pct=data.get("cost_pct"),
        impact_pct=data.get("impact_pct"),
        additional_units=data.get("additional_units"),
        external_parties=data.get("external_parties", 0),
        enterprise_wide=data.get("enterprise_wide", False),
        reversibility_band=data.get("reversibility_band"),
        escalation_test_met=data.get("escalation_test_met", False),
        authority_change_across_units=data.get("authority_change_across_units", False),
        criticality=_enum(Criticality, data.get("criticality", "none"), "criticality"),
        band_overrides={_enum(Measure, k, "band_overrides key"): v for k, v in overrides.items()},
    )


def input_to_dict(inp: SizingInput) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "problem_id": inp.problem_id,
        "archetype": inp.archetype.value,
        "root_cause": inp.root_cause.value,
        "time_hours": inp.time_hours,
        "cost_pct": inp.cost_pct,
        "impact_pct": inp.impact_pct,
        "additional_units": inp.additional_units,
        "external_parties": inp.external_parties,
        "enterprise_wide": inp.enterprise_wide,
        "reversibility_band": inp.reversibility_band,
        "escalation_test_met": inp.escalation_test_met,
        "authority_change_across_units": inp.authority_change_across_units,
        "criticality": inp.criticality.value,
        "band_overrides": {k.value: v for k, v in sorted(inp.band_overrides.items(), key=lambda kv: kv[0].value)},
    }


def input_digest(inp: SizingInput) -> str:
    return digest(input_to_dict(inp))


def result_to_dict(r: SizingResult) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "problem_id": r.problem_id,
        "archetype": r.archetype.value,
        "root_cause": r.root_cause.value,
        "base_bands": {m.value: r.base_bands[m] for m in Measure},
        "composite_base_band": r.composite_base_band,
        "driven_by_primary": r.driven_by_primary,
        "escalation_step": r.escalation_step,
        "escalation_deferred": r.escalation_deferred,
        "primary_convergence": r.primary_convergence,
        "criticality_floor_applied": r.criticality_floor_applied,
        "effective_band": r.effective_band,
        "label": r.label,
        "traffic_light": r.light,
        "deep_mode_mandatory": r.deep_mode_mandatory,
        "trace": list(r.trace),
        "provenance": {
            "ruleset_id": r.ruleset_id,
            "ruleset_sha256": r.ruleset_sha256,
            "ruleset_canonical": r.ruleset_canonical,
            "input_sha256": r.input_sha256,
        },
    }
