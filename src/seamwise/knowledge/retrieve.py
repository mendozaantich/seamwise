# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Find approved lessons similar to a case, with the reasons for each match (no black box).

Similarity is transparent and deterministic: overlap of taxonomy facets, of dependencies and of words in the
description; root cause and dependencies weigh most (WEIGHTS). Each result lists what matched, so the analyst
judges relevance; the score orders the list, it decides nothing."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from ..errors import ValidationError
from .base import TAXONOMY, KnowledgeBase, Lesson

WEIGHTS = {
    "root_cause": 3.0,
    "interference": 2.0,
    "dependencies": 3.0,
    "words": 2.0,
    "archetype": 1.0,
    "stage": 1.0,
    "measure": 1.0,
    "layer": 0.5,
}
STOP = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "in",
        "into",
        "is",
        "it",
        "of",
        "on",
        "or",
        "that",
        "the",
        "this",
        "to",
        "was",
        "were",
        "with",
        "without",
        "el",
        "la",
        "los",
        "las",
        "un",
        "una",
        "y",
        "o",
        "de",
        "del",
        "en",
        "por",
        "para",
        "con",
        "sin",
        "que",
        "se",
        "al",
        "lo",
    }
)


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-záéíóúñü0-9-]{3,}", text.lower()) if w not in STOP}


def _jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


@dataclass(frozen=True)
class Match:
    lesson: Lesson
    score: float
    reasons: tuple[str, ...]

    def to_dict(self, shareable_only: bool = False) -> dict[str, Any]:
        d: dict[str, Any] = {
            "lesson": self.lesson.key,
            "score": self.score,
            "confidence": self.lesson.confidence,
            "reasons": list(self.reasons),
            "what_worked": list(self.lesson.what_worked),
        }
        if not shareable_only:
            d.update({"title": self.lesson.title, "pattern": self.lesson.pattern})
        return d


def similar(kb: KnowledgeBase, query: dict[str, Any], k: int = 3, min_score: float = 0.15) -> list[Match]:
    """`query`: {"tags": {facet: value(s)}, "dependencies": [...], "text": "..."} for the case at hand."""
    q_facets: dict[str, set[str]] = {}
    for facet, values in query.get("tags", {}).items():
        if facet not in TAXONOMY:
            raise ValidationError(f"unknown taxonomy facet {facet!r}")
        vals = {str(v) for v in (values if isinstance(values, (list, tuple, set)) else [values])}
        if vals - set(TAXONOMY[facet]):
            raise ValidationError(f"{facet}: {sorted(vals - set(TAXONOMY[facet]))} not in the taxonomy")
        q_facets[facet] = vals
    q_deps = {d.lower() for d in query.get("dependencies", [])}
    q_words = _words(str(query.get("text", "")))
    total = sum(WEIGHTS.values())
    out: list[Match] = []
    for lsn in kb.approved():
        score, reasons = 0.0, []
        for facet, wanted in q_facets.items():
            have = lsn.tag_values(facet)
            j = _jaccard(wanted, have)
            if j:
                score += WEIGHTS.get(facet, 0) * j
                reasons.append(f"same {facet.replace('_', ' ')}: {', '.join(sorted(wanted & have))}")
        deps = {d.lower() for d in lsn.dependencies}
        if q_deps & deps:
            score += WEIGHTS["dependencies"] * _jaccard(q_deps, deps)
            reasons.append(f"shared dependency: {', '.join(sorted(q_deps & deps))}")
        words = _words(f"{lsn.title} {lsn.pattern}")
        common = q_words & words
        if common:
            score += WEIGHTS["words"] * _jaccard(q_words, words)
            reasons.append(f"common terms: {', '.join(sorted(common)[:6])}")
        s = round(score / total, 3)
        if s >= min_score:
            out.append(Match(lsn, s, tuple(reasons)))
    order = {"high": 0, "medium": 1, "low": 2}
    out.sort(key=lambda m: (-m.score, order[m.lesson.confidence], m.lesson.lesson_id))
    return out[:k]
