# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pilot metrics (document Section 13, Table 13.1): weighted kappa, band calibration, precision, recall."""

from __future__ import annotations

from collections.abc import Sequence

from .errors import ValidationError


def weighted_kappa(a: Sequence[int], b: Sequence[int], categories: int = 5, weights: str = "quadratic") -> float:
    """Cohen's weighted kappa for two raters on ordinal bands 1..categories."""
    if len(a) != len(b) or not a:
        raise ValidationError("both raters must score the same, non-empty set of cases")
    if any(not 1 <= x <= categories for x in [*a, *b]):
        raise ValidationError(f"ratings must be bands 1..{categories}")
    if weights not in ("quadratic", "linear"):
        raise ValidationError("weights must be 'quadratic' or 'linear'")
    k, n = categories, len(a)
    obs = [[0.0] * k for _ in range(k)]
    for x, y in zip(a, b, strict=True):
        obs[x - 1][y - 1] += 1
    ra = [sum(row) for row in obs]
    rb = [sum(obs[i][j] for i in range(k)) for j in range(k)]
    p = 2 if weights == "quadratic" else 1
    w = [[(abs(i - j) / (k - 1)) ** p for j in range(k)] for i in range(k)]
    observed = sum(w[i][j] * obs[i][j] for i in range(k) for j in range(k)) / n
    expected = sum(w[i][j] * ra[i] * rb[j] for i in range(k) for j in range(k)) / (n * n)
    if expected == 0:
        return 1.0
    return 1 - observed / expected


def within_one_band(predicted: Sequence[int], realized: Sequence[int]) -> float:
    if len(predicted) != len(realized) or not predicted:
        raise ValidationError("predicted and realized must be non-empty and of equal length")
    return sum(abs(p - r) <= 1 for p, r in zip(predicted, realized, strict=True)) / len(predicted)


def precision_recall(flagged: set[str], confirmed: set[str]) -> tuple[float, float]:
    """flagged: collisions the framework flagged; confirmed: hybrids confirmed by blind expert review."""
    tp = len(flagged & confirmed)
    precision = tp / len(flagged) if flagged else 0.0
    recall = tp / len(confirmed) if confirmed else 0.0
    return precision, recall
