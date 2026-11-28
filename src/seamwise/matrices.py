# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Phase 3 matrices (Section 4): Cause-Effect ranking, Impact Matrix decay and wave state."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from .errors import ValidationError

ALLOWED = frozenset({0, 1, 3, 9})
ZONES = ("direct", "adjacent", "peripheral")


def cause_effect_rank(
    matrix: Mapping[str, Sequence[int]],
    weights: Sequence[float] | None = None,
    controllability: Mapping[str, float] | None = None,
) -> list[tuple[str, float]]:
    """Rows: suspected causes; columns: observed effects scored 0/1/3/9. Ties broken by controllability."""
    if not matrix:
        raise ValidationError("cause-effect matrix is empty")
    widths = {len(v) for v in matrix.values()}
    if len(widths) != 1:
        raise ValidationError("every cause must score the same effects")
    w = list(weights) if weights is not None else [1.0] * widths.pop()
    ctl = controllability or {}
    ranked = []
    for cause, scores in matrix.items():
        if any(s not in ALLOWED for s in scores):
            raise ValidationError(f"{cause}: scores must be 0, 1, 3 or 9")
        if len(scores) != len(w):
            raise ValidationError("one weight per effect")
        ranked.append((cause, float(sum(s * x for s, x in zip(scores, w, strict=False)))))
    return sorted(ranked, key=lambda r: (-r[1], -ctl.get(r[0], 0.0), r[0]))


def impact_decays(impact_matrix: Mapping[str, Mapping[str, int]]) -> dict[str, object]:
    """Non-increasing band from direct to peripheral, per measure (Table 4.1)."""
    if set(impact_matrix) != set(ZONES):
        raise ValidationError(f"impact matrix needs exactly the zones {ZONES}")
    measures = list(impact_matrix[ZONES[0]])
    per_measure = {
        m: all(impact_matrix[ZONES[i]][m] >= impact_matrix[ZONES[i + 1]][m] for i in range(2)) for m in measures
    }
    return {"decays": all(per_measure.values()), "per_measure": per_measure}


def wave_state(impact_matrix: Mapping[str, Mapping[str, int]], new_unit_or_external_joined: bool) -> str:
    """'contained' only if amplitude decays outward and no new unit or external party joined."""
    return "contained" if impact_decays(impact_matrix)["decays"] and not new_unit_or_external_joined else "resonating"
