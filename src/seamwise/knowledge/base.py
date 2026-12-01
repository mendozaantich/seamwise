# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Lessons and their life cycle: capture, review, approval, confirmation, revision, retirement, sharing."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any

from ..errors import AccessDenied, ValidationError
from ..security.governance import Profile, Registry

# Controlled vocabulary: the framework's own categories, so lessons are comparable across cases.
TAXONOMY: dict[str, tuple[str, ...]] = {
    "archetype": ("steady_state", "crisis_recovery", "high_change", "startup"),
    "root_cause": ("technical", "human", "process", "structural"),
    "interference": ("constructive", "destructive", "neutral", "none"),
    "layer": ("micro", "meso", "macro", "macro_socioeconomic", "macro_political"),
    "stage": ("1", "2", "3", "4", "5", "6", "7", "8"),
    "measure": ("time", "cost", "impact", "reach", "reversibility"),
}
REQUIRED_TAGS = ("archetype", "root_cause", "interference")
REVIEW_CYCLE_DAYS = 365  # illustrative default, like every number in the framework
SHARE_MIN_CONFIRMATIONS = 3  # a lesson leaves its organization only once it is no longer tied to one case


class Status(str, Enum):
    DRAFT = "draft"
    REVIEWED = "reviewed"
    APPROVED = "approved"
    RETIRED = "retired"


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class Lesson:
    lesson_id: str
    version: int
    tenant: str
    title: str
    pattern: str  # what happens, in the framework's terms
    what_worked: tuple[str, ...]  # responses that resolved it
    tags: tuple[tuple[str, str], ...]  # (facet, value) from TAXONOMY
    source_records: tuple[str, ...]
    predicted_band: int | None = None
    realized_band: int | None = None
    dependencies: tuple[str, ...] = ()  # shared resources, decisions, interfaces, hand-offs
    evidence: tuple[str, ...] = ()  # references: SOP records, documents, panel sheets
    status: Status = Status.DRAFT
    proposed_by: str = ""
    reviewed_by: str = ""
    approved_by: str = ""
    approved_at: datetime | None = None
    confirmations: int = 0  # later cases where the lesson held
    contradictions: int = 0  # later cases where it did not
    retired_reason: str = ""

    @property
    def key(self) -> str:
        return f"{self.lesson_id}@v{self.version}"

    def tag_values(self, facet: str) -> set[str]:
        return {v for f, v in self.tags if f == facet}

    @property
    def confidence(self) -> str:
        """Grows with confirmed recurrence; contradictions pull it down."""
        net = self.confirmations - self.contradictions
        return "high" if net >= 5 else "medium" if net >= 2 else "low"

    @property
    def needs_review(self) -> bool:
        return self.contradictions > 0 and self.contradictions >= self.confirmations

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["status"] = self.status.value
        d["approved_at"] = self.approved_at.isoformat() if self.approved_at else None
        d["tags"] = [list(t) for t in self.tags]
        d["confidence"] = self.confidence
        return d


def _validate_tags(tags: dict[str, Any]) -> tuple[tuple[str, str], ...]:
    out: list[tuple[str, str]] = []
    for facet, values in tags.items():
        if facet not in TAXONOMY:
            raise ValidationError(f"unknown taxonomy facet {facet!r}")
        for v in values if isinstance(values, (list, tuple, set)) else [values]:
            if str(v) not in TAXONOMY[facet]:
                raise ValidationError(f"{facet}: {v!r} is not in the taxonomy")
            out.append((facet, str(v)))
    missing = [f for f in REQUIRED_TAGS if f not in tags]
    if missing:
        raise ValidationError(f"a lesson needs the facets {', '.join(missing)}")
    return tuple(sorted(set(out)))


def capture(closure: dict[str, Any], tenant: str, proposed_by: str) -> Lesson:
    """Externalize what a closed case taught. `closure` holds the analyst's statement of the pattern and of what
    worked, the taxonomy tags and the case links; bands come from the case record (Table 9.1)."""
    for k in ("records", "title", "pattern", "what_worked", "tags"):
        if not closure.get(k):
            raise ValidationError(f"a lesson needs {k!r}")
    if not proposed_by.strip():
        raise ValidationError("a lesson has an author")
    records = tuple(str(r) for r in closure["records"])
    body = json.dumps([tenant, records, closure["title"]], ensure_ascii=False)
    for band in ("predicted_band", "realized_band"):
        b = closure.get(band)
        if b is not None and not (isinstance(b, int) and 1 <= b <= 5):
            raise ValidationError(f"{band} must be a band 1..5")
    return Lesson(
        lesson_id="L-" + hashlib.sha256(body.encode("utf-8")).hexdigest()[:10],
        version=1,
        tenant=tenant,
        title=str(closure["title"]).strip(),
        pattern=str(closure["pattern"]).strip(),
        what_worked=tuple(str(x) for x in closure["what_worked"]),
        tags=_validate_tags(closure["tags"]),
        source_records=records,
        predicted_band=closure.get("predicted_band"),
        realized_band=closure.get("realized_band"),
        dependencies=tuple(sorted(str(x) for x in closure.get("dependencies", []))),
        evidence=tuple(str(x) for x in closure.get("evidence", [])),
        proposed_by=proposed_by,
    )


@dataclass
class KnowledgeBase:
    """The organization's lessons, every version kept. Events go to the hash-chained audit log when given."""

    governance: Registry
    tenant: str
    audit_log: Any = None
    versions: dict[str, list[Lesson]] = field(default_factory=dict)
    uses: list[tuple[str, str, bool]] = field(default_factory=list)  # (lesson key, record, used)

    # -- helpers
    def _log(self, event: str, lesson: Lesson, actor: str, **extra: Any) -> None:
        if self.audit_log is not None:
            self.audit_log.append(
                event, actor=actor, detail={"lesson": lesson.key, "status": lesson.status.value, **extra}
            )

    def current(self, lesson_id: str) -> Lesson:
        if lesson_id not in self.versions:
            raise ValidationError(f"unknown lesson {lesson_id}")
        return self.versions[lesson_id][-1]

    def _replace(self, new: Lesson) -> Lesson:
        self.versions[new.lesson_id][-1] = new
        return new

    def _holds(self, user: str, profile: Profile, at: datetime | None) -> bool:
        return user in self.governance.holders(self.tenant, profile, at)

    # -- life cycle
    def add(self, lesson: Lesson) -> Lesson:
        if lesson.tenant != self.tenant:
            raise ValidationError("lesson belongs to another organization")
        if lesson.lesson_id in self.versions:
            raise ValidationError("lesson already captured; revise it instead")
        self.versions[lesson.lesson_id] = [lesson]
        self._log("lesson_captured", lesson, lesson.proposed_by)
        return lesson

    def review(self, lesson_id: str, by: str, at: datetime | None = None) -> Lesson:
        """Quality review by the data steward (taxonomy, evidence, no personal data in the text)."""
        lesson = self.current(lesson_id)
        if lesson.status is not Status.DRAFT:
            raise ValidationError("only a draft can be reviewed")
        if not self._holds(by, Profile.DATA_STEWARD, at):
            raise AccessDenied("lessons are reviewed by the data steward")
        if by == lesson.proposed_by:
            raise AccessDenied("the author cannot review their own lesson")
        if not lesson.evidence:
            raise ValidationError("a lesson needs at least one piece of evidence before review")
        new = self._replace(replace(lesson, status=Status.REVIEWED, reviewed_by=by))
        self._log("lesson_reviewed", new, by)
        return new

    def approve(self, lesson_id: str, by: str, at: datetime | None = None) -> Lesson:
        lesson = self.current(lesson_id)
        if lesson.status is not Status.REVIEWED:
            raise ValidationError("a lesson is approved after review")
        if not self._holds(by, Profile.SPONSOR, at):
            raise AccessDenied("lessons are approved by the sponsor")
        if by in (lesson.proposed_by, lesson.reviewed_by):
            raise AccessDenied("approver must differ from author and reviewer")
        new = self._replace(replace(lesson, status=Status.APPROVED, approved_by=by, approved_at=at or _now()))
        self._log("lesson_approved", new, by)
        return new

    def confirm(self, lesson_id: str, record: str, by: str, held: bool = True) -> Lesson:
        """A later case where the lesson applied: it held (confirmation) or it did not (contradiction)."""
        lesson = self.current(lesson_id)
        if lesson.status is not Status.APPROVED:
            raise ValidationError("only approved lessons accumulate evidence")
        new = self._replace(
            replace(
                lesson,
                confirmations=lesson.confirmations + int(held),
                contradictions=lesson.contradictions + int(not held),
                source_records=(*lesson.source_records, record),
            )
        )
        self._log("lesson_confirmed" if held else "lesson_contradicted", new, by, record=record)
        return new

    def revise(self, lesson_id: str, by: str, **changes: Any) -> Lesson:
        """A new version (draft again); earlier versions stay readable. Taxonomy is re-validated."""
        lesson = self.current(lesson_id)
        if lesson.status is Status.RETIRED:
            raise ValidationError("a retired lesson is not revised; capture a new one")
        allowed = {"title", "pattern", "what_worked", "tags", "dependencies", "evidence"}
        bad = set(changes) - allowed
        if bad:
            raise ValidationError(f"cannot revise {', '.join(sorted(bad))}")
        if "tags" in changes:
            changes["tags"] = _validate_tags(changes["tags"])
        for k in ("what_worked", "dependencies", "evidence"):
            if k in changes:
                changes[k] = tuple(changes[k])
        new = replace(
            lesson,
            **changes,
            version=lesson.version + 1,
            status=Status.DRAFT,
            proposed_by=by,
            reviewed_by="",
            approved_by="",
            approved_at=None,
        )
        self.versions[lesson_id].append(new)
        self._log("lesson_revised", new, by)
        return new

    def retire(self, lesson_id: str, by: str, reason: str, at: datetime | None = None) -> Lesson:
        if not reason.strip():
            raise ValidationError("retiring a lesson needs a reason")
        if not (self._holds(by, Profile.SPONSOR, at) or self._holds(by, Profile.DATA_STEWARD, at)):
            raise AccessDenied("lessons are retired by the sponsor or the data steward")
        new = self._replace(replace(self.current(lesson_id), status=Status.RETIRED, retired_reason=reason))
        self._log("lesson_retired", new, by, reason=reason)
        return new

    # -- queries
    def approved(self) -> list[Lesson]:
        return [v[-1] for v in self.versions.values() if v[-1].status is Status.APPROVED]

    def due_for_review(self, at: datetime | None = None) -> list[Lesson]:
        t = at or _now()
        return [
            lsn
            for lsn in self.approved()
            if lsn.needs_review or (lsn.approved_at and t - lsn.approved_at > timedelta(days=REVIEW_CYCLE_DAYS))
        ]

    def record_use(self, lesson_key: str, record: str, used: bool) -> None:
        """Whether a retrieved lesson was actually used on a case (reuse indicator)."""
        self.uses.append((lesson_key, record, used))

    def shareable(self) -> list[dict[str, Any]]:
        """De-identified export for the common repository: taxonomy, band shift, what worked and confidence;
        no organization, record, free-text pattern or evidence; only lessons confirmed in several cases."""
        out = []
        for lsn in self.approved():
            if lsn.confirmations < SHARE_MIN_CONFIRMATIONS or lsn.needs_review:
                continue
            out.append(
                {
                    "tags": [list(t) for t in lsn.tags],
                    "what_worked": list(lsn.what_worked),
                    "band_shift": (lsn.realized_band - lsn.predicted_band)
                    if lsn.realized_band and lsn.predicted_band
                    else None,
                    "confirmations": lsn.confirmations,
                    "confidence": lsn.confidence,
                }
            )
        return out

    def metrics(self, closed_records: int) -> dict[str, Any]:
        """Knowledge indicators: coverage of closed cases, reuse of retrieved lessons, evidence and backlog."""
        approved = self.approved()
        covered = {r for lsn in approved for r in lsn.source_records}
        shown = len(self.uses)
        return {
            "lessons_approved": len(approved),
            "lessons_draft": sum(1 for v in self.versions.values() if v[-1].status in (Status.DRAFT, Status.REVIEWED)),
            "coverage_of_closed_cases": round(len(covered) / closed_records, 3) if closed_records else None,
            "reuse_rate": round(sum(1 for _, _, u in self.uses if u) / shown, 3) if shown else None,
            "high_confidence": sum(1 for lsn in approved if lsn.confidence == "high"),
            "flagged_by_contradiction": sum(1 for lsn in approved if lsn.needs_review),
            "review_backlog": len(self.due_for_review()),
        }

    def export(self) -> list[dict[str, Any]]:
        return [lsn.to_dict() for v in self.versions.values() for lsn in v]


def _as_int(value: Any, field: str) -> int:
    """An exported count or band arrives as a number. A bool is not one: `int(True)` is 1, which would
    silently turn `"version": true` into version 1."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValidationError(f"{field} is a whole number")
    try:
        return int(value)
    except ValueError as exc:
        raise ValidationError(f"{field} is a whole number, not {value!r}") from exc


def _as_optional_int(value: Any, field: str) -> int | None:
    return None if value is None else _as_int(value, field)


def _as_status(value: Any) -> Status:
    try:
        return Status(value)
    except ValueError as exc:
        raise ValidationError(f"status {value!r} is not one of {', '.join(s.value for s in Status)}") from exc


def _as_datetime(value: Any, field: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value))
    except ValueError as exc:
        raise ValidationError(f"{field} is an ISO-8601 timestamp, not {value!r}") from exc


def _as_tags(value: Any) -> tuple[tuple[str, str], ...]:
    """`to_dict` writes the tags as a list of (facet, value) pairs. Anything else -- a bare string, a
    pair with one element -- is a malformed export, not a crash in the unpacking."""
    if isinstance(value, (str, bytes)) or not isinstance(value, (list, tuple)):
        raise ValidationError("tags is a list of (facet, value) pairs")
    pairs: list[tuple[str, str]] = []
    for item in value:
        if isinstance(item, (str, bytes)) or not isinstance(item, (list, tuple)) or len(item) != 2:
            raise ValidationError(f"tags: {item!r} is not a (facet, value) pair")
        pairs.append((str(item[0]), str(item[1])))
    return _validate_tags({f: [v for ff, v in pairs if ff == f] for f in {ff for ff, _ in pairs}})


def _as_sequence(value: Any, field: str) -> tuple[str, ...]:
    """A list of strings, never a string. `tuple("abc")` is `('a', 'b', 'c')`, so a lesson arriving with
    a bare string where a list belongs would be accepted and stored as single letters — knowledge from
    another organization corrupted on the way in, with nothing raised to say so."""
    if isinstance(value, (str, bytes)):
        raise ValidationError(f"{field} is a list of strings, not a string")
    try:
        return tuple(str(v) for v in value)
    except TypeError as exc:
        raise ValidationError(f"{field} is a list of strings") from exc


def lesson_from_dict(d: dict[str, Any]) -> Lesson:
    """Rebuild a lesson from its exported form. The export may come from another organization's
    repository (12.6), so anything malformed is a `ValidationError` naming the field rather than
    whatever KeyError or TypeError the construction happened to raise: a caller has to be able to tell
    a malformed export from a bug in this code."""
    if not isinstance(d, Mapping):
        raise ValidationError("a lesson is an object")
    try:
        return _lesson_from_dict(d)
    except ValidationError:
        raise
    except (KeyError, TypeError, ValueError) as exc:
        field = exc.args[0] if isinstance(exc, KeyError) else None
        raise ValidationError(f"malformed lesson: missing {field!r}" if field else f"malformed lesson: {exc}") from exc


def _lesson_from_dict(d: Mapping[str, Any]) -> Lesson:
    return Lesson(
        lesson_id=str(d["lesson_id"]),
        version=_as_int(d["version"], "version"),
        tenant=str(d["tenant"]),
        title=str(d["title"]),
        pattern=str(d["pattern"]),
        what_worked=_as_sequence(d["what_worked"], "what_worked"),
        tags=_as_tags(d["tags"]),
        source_records=_as_sequence(d["source_records"], "source_records"),
        predicted_band=_as_optional_int(d.get("predicted_band"), "predicted_band"),
        realized_band=_as_optional_int(d.get("realized_band"), "realized_band"),
        dependencies=_as_sequence(d.get("dependencies", ()), "dependencies"),
        evidence=_as_sequence(d.get("evidence", ()), "evidence"),
        status=_as_status(d["status"]),
        proposed_by=d.get("proposed_by", ""),
        reviewed_by=d.get("reviewed_by", ""),
        approved_by=d.get("approved_by", ""),
        approved_at=_as_datetime(d.get("approved_at"), "approved_at"),
        confirmations=_as_int(d.get("confirmations", 0), "confirmations"),
        contradictions=_as_int(d.get("contradictions", 0), "contradictions"),
        retired_reason=d.get("retired_reason", ""),
    )


def load(kb: KnowledgeBase, exported: list[dict[str, Any]]) -> KnowledgeBase:
    """Rebuild a knowledge base from `KnowledgeBase.export()` (every version, in order)."""
    for d in sorted(exported, key=lambda x: (x["lesson_id"], x["version"])):
        lsn = lesson_from_dict(d)
        if lsn.tenant != kb.tenant:
            raise ValidationError("export belongs to another organization")
        kb.versions.setdefault(lsn.lesson_id, []).append(lsn)
    return kb
