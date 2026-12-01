# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""v1.0.0 knowledge management: capture, review and approval under segregation of duties, evolution by
confirmed recurrence, versioning, retirement, de-identified sharing, transparent retrieval and indicators."""

import json
from datetime import datetime, timedelta, timezone

import pytest

from seamwise.ai.assist import validate_output
from seamwise.ai.policy import AiState
from seamwise.audit import AuditLog
from seamwise.audit import verify as verify_log
from seamwise.cli import main as cli
from seamwise.errors import AccessDenied, ValidationError
from seamwise.knowledge import base, demo, retrieve
from seamwise.knowledge.base import KnowledgeBase, Status, capture
from seamwise.security.governance import Grant, Profile, Registry
from seamwise.viewer import build_view, render_html

T0 = datetime.now(timezone.utc) - timedelta(minutes=1)


@pytest.fixture
def kb(tmp_path):
    reg = Registry()
    for u, p in (("officer", Profile.GOVERNANCE_OFFICER), ("sponsor", Profile.SPONSOR)):
        reg.bootstrap(Grant(u, "T", p, frozenset({"*"}), "platform", "legal", T0, T0 + timedelta(days=90), True, "ref"))
    reg.grant(
        Grant(
            "steward",
            "T",
            Profile.DATA_STEWARD,
            frozenset({"*"}),
            "officer",
            "sponsor",
            T0,
            T0 + timedelta(days=90),
            True,
        )
    )
    return KnowledgeBase(reg, "T", audit_log=AuditLog(tmp_path / "audit.jsonl"))


def _approved(kb, closure=None):
    lsn = kb.add(capture(closure or demo.CLOSURES[0], "T", "analyst"))
    kb.review(lsn.lesson_id, "steward")
    return kb.approve(lsn.lesson_id, "sponsor")


def test_capture_validates_taxonomy_and_content():
    with pytest.raises(ValidationError):
        capture(
            {**demo.CLOSURES[0], "tags": {"archetype": "high_change", "root_cause": "bad", "interference": "none"}},
            "T",
            "a",
        )
    with pytest.raises(ValidationError):
        capture({**demo.CLOSURES[0], "tags": {"archetype": "high_change"}}, "T", "a")  # required facets
    with pytest.raises(ValidationError):
        capture({**demo.CLOSURES[0], "what_worked": []}, "T", "a")
    with pytest.raises(ValidationError):
        capture({**demo.CLOSURES[0], "predicted_band": 7}, "T", "a")
    lsn = capture(demo.CLOSURES[0], "T", "analyst")
    assert lsn.status is Status.DRAFT and lsn.tag_values("root_cause") == {"process"} and lsn.version == 1


def test_review_and_approval_segregation(kb):
    lsn = kb.add(capture(demo.CLOSURES[0], "T", "steward"))  # the steward authored it
    with pytest.raises(AccessDenied):
        kb.review(lsn.lesson_id, "steward")
    with pytest.raises(AccessDenied):
        kb.review(lsn.lesson_id, "sponsor")  # reviewing is the data steward's role
    with pytest.raises(ValidationError):
        kb.approve(lsn.lesson_id, "sponsor")  # not reviewed yet
    lsn2 = kb.add(capture(demo.CLOSURES[1], "T", "analyst"))
    kb.review(lsn2.lesson_id, "steward")
    with pytest.raises(AccessDenied):
        kb.approve(lsn2.lesson_id, "officer")
    assert kb.approve(lsn2.lesson_id, "sponsor").status is Status.APPROVED
    events = [json.loads(x)["event"] for x in kb.audit_log.path.read_text().splitlines()]
    assert events[-3:] == ["lesson_captured", "lesson_reviewed", "lesson_approved"]
    assert verify_log(kb.audit_log.path)[0]


def test_review_needs_evidence(kb):
    lsn = kb.add(capture({**demo.CLOSURES[0], "evidence": []}, "T", "analyst"))
    with pytest.raises(ValidationError):
        kb.review(lsn.lesson_id, "steward")


def test_confidence_grows_with_confirmed_recurrence_and_contradiction_flags_review(kb):
    lsn = _approved(kb)
    assert lsn.confidence == "low"
    for r in ("F", "G"):
        lsn = kb.confirm(lsn.lesson_id, r, "analyst")
    assert lsn.confidence == "medium"
    for r in ("H", "I", "J"):
        lsn = kb.confirm(lsn.lesson_id, r, "analyst")
    assert lsn.confidence == "high" and not lsn.needs_review
    for r in ("K", "L", "M", "N", "O"):
        lsn = kb.confirm(lsn.lesson_id, r, "analyst", held=False)
    assert lsn.needs_review and lsn in kb.due_for_review()


def test_review_cycle(kb):
    lsn = _approved(kb)
    assert kb.due_for_review(at=T0 + timedelta(days=30)) == []
    assert kb.due_for_review(at=lsn.approved_at + timedelta(days=base.REVIEW_CYCLE_DAYS + 1)) == [lsn]


def test_revision_keeps_history_and_restarts_approval(kb):
    lsn = _approved(kb)
    new = kb.revise(lsn.lesson_id, "analyst", what_worked=["Interim approval rule from day 1"])
    assert new.version == 2 and new.status is Status.DRAFT and len(kb.versions[lsn.lesson_id]) == 2
    assert kb.versions[lsn.lesson_id][0].status is Status.APPROVED and kb.approved() == []
    with pytest.raises(ValidationError):
        kb.revise(lsn.lesson_id, "analyst", source_records=["X"])


def test_retire(kb):
    lsn = _approved(kb)
    with pytest.raises(ValidationError):
        kb.retire(lsn.lesson_id, "sponsor", "")
    with pytest.raises(AccessDenied):
        kb.retire(lsn.lesson_id, "analyst", "obsolete")
    assert kb.retire(lsn.lesson_id, "steward", "process redesigned").status is Status.RETIRED
    with pytest.raises(ValidationError):
        kb.revise(lsn.lesson_id, "analyst", title="x")


def test_shareable_export_is_deidentified_and_needs_recurrence(kb):
    lsn = _approved(kb)
    assert kb.shareable() == []  # one case only: could identify the organization
    for r in ("F", "G", "H"):
        kb.confirm(lsn.lesson_id, r, "analyst")
    out = kb.shareable()
    text = json.dumps(out)
    assert len(out) == 1 and "CMMS still routes" not in text and '"C"' not in text and "T" not in out[0]


def test_similar_lessons_with_reasons(kb):
    for c in demo.CLOSURES:
        _approved(kb, c)
    ms = retrieve.similar(kb, demo.NEW_CASE_F)
    assert ms[0].lesson.title.startswith("Approval role removed")
    assert any(r.startswith("shared dependency: approval role") for r in ms[0].reasons)
    assert all(m.score >= 0.15 for m in ms) and ms == sorted(ms, key=lambda m: -m.score)
    assert retrieve.similar(kb, {"text": "unrelated catering menu"}) == []
    with pytest.raises(ValidationError):
        retrieve.similar(kb, {"tags": {"colour": "red"}})
    with pytest.raises(ValidationError):
        retrieve.similar(kb, {"tags": {"root_cause": "luck"}})
    assert "pattern" not in ms[0].to_dict(shareable_only=True)


def test_drafts_are_never_retrieved(kb):
    kb.add(capture(demo.CLOSURES[0], "T", "analyst"))
    assert retrieve.similar(kb, demo.NEW_CASE_F) == []


def test_export_and_load_round_trip(kb):
    lsn = _approved(kb)
    kb.revise(lsn.lesson_id, "analyst", title="Revised title")
    other = base.load(KnowledgeBase(kb.governance, "T"), json.loads(json.dumps(kb.export())))
    assert [x.to_dict() for x in other.versions[lsn.lesson_id]] == [x.to_dict() for x in kb.versions[lsn.lesson_id]]
    with pytest.raises(ValidationError):
        base.load(KnowledgeBase(kb.governance, "OTHER"), kb.export())


_VALID_EXPORT = {
    "lesson_id": "L1",
    "version": 1,
    "tenant": "T",
    "title": "t",
    "pattern": "p",
    "what_worked": ["a"],
    "tags": [["archetype", "startup"], ["root_cause", "human"], ["interference", "none"]],
    "source_records": ["r1"],
    "status": "draft",
}


@pytest.mark.parametrize(
    "mutation",
    [
        pytest.param({"lesson_id": None}, id="lesson_id missing"),
        pytest.param({"tags": None}, id="tags missing"),
        pytest.param({"version": "uno"}, id="version not a number"),
        pytest.param({"version": None}, id="version null"),
        pytest.param({"version": True}, id="version boolean"),
        pytest.param({"status": "aprobadisima"}, id="status outside the enum"),
        pytest.param({"tags": "archetype"}, id="tags a bare string"),
        pytest.param({"tags": [["archetype"]]}, id="tags not pairs"),
        pytest.param({"tags": [["invented", "x"]]}, id="tags off the taxonomy"),
        pytest.param({"what_worked": "abc"}, id="what_worked a bare string"),
        pytest.param({"source_records": 3}, id="source_records not a list"),
        pytest.param({"dependencies": "L9"}, id="dependencies a bare string"),
        pytest.param({"evidence": "doc"}, id="evidence a bare string"),
        pytest.param({"approved_at": "manana"}, id="approved_at not a timestamp"),
        pytest.param({"confirmations": "muchas"}, id="confirmations not a number"),
        pytest.param({"predicted_band": "alto"}, id="predicted_band not a number"),
    ],
)
def test_a_malformed_export_is_refused_as_a_validation_error(mutation):
    """An export may come from another organization's repository, so `lesson_from_dict` is a boundary.
    Two things are being pinned here. Every malformation is a ValidationError naming the field, not
    whatever KeyError or TypeError the construction happened to raise -- a caller has to be able to
    tell a malformed export from a bug in this code. And a bare string where a list belongs is
    refused rather than exploded: `tuple("abc")` is `('a', 'b', 'c')`, so accepting it would store
    another organization's lesson wrong and raise nothing, which is worse than a crash."""
    d = {k: v for k, v in {**_VALID_EXPORT, **mutation}.items() if v is not None}
    with pytest.raises(ValidationError):
        base.lesson_from_dict(d)


def test_a_lesson_that_is_not_an_object_is_refused():
    with pytest.raises(ValidationError):
        base.lesson_from_dict("soy una cadena")  # type: ignore[arg-type]


def test_a_well_formed_export_still_loads():
    lsn = base.lesson_from_dict(_VALID_EXPORT)
    assert lsn.what_worked == ("a",) and lsn.status is Status.DRAFT
    assert base.lesson_from_dict(lsn.to_dict()) == lsn  # the round trip stays stable


def test_metrics(kb):
    lsn = _approved(kb)
    kb.record_use(lsn.key, "F", used=True)
    kb.record_use(lsn.key, "G", used=False)
    m = kb.metrics(closed_records=6)
    assert m["lessons_approved"] == 1 and m["reuse_rate"] == 0.5 and m["coverage_of_closed_cases"] == 0.5


def test_lessons_in_phone_views(kb):
    for c in demo.CLOSURES:
        _approved(kb, c)
    ms = [m.to_dict() for m in retrieve.similar(kb, demo.NEW_CASE_F)]
    staff = build_view("staff", "es", lessons=ms)
    assert staff["content"]["lessons"][0]["title"].startswith(
        "Approval role"
    ) and "Lecciones aprendidas" in render_html(staff)
    consultant = build_view("consultant", "en", lessons=ms)
    assert "title" not in consultant["content"]["lessons"][0] and "reasons" not in consultant["content"]["lessons"][0]


def test_ai_may_draft_a_lesson_but_tags_are_checked():
    ok, v = validate_output(
        "lesson",
        json.dumps({"lesson_title": "t", "lesson_what_worked": ["x"], "lesson_tags": {"root_cause": "process"}}),
        AiState.ASSISTED,
    )
    assert v == [] and ok["lesson_tags"] == {"root_cause": "process"}
    _, v = validate_output(
        "lesson", json.dumps({"lesson_tags": {"root_cause": "fate"}, "approve": True}), AiState.ASSISTED
    )
    assert "invalid value: lesson_tags" in v and "attempted decision: approve" in v


def test_knowledge_cli(tmp_path, kb, capsys):
    assert cli(["knowledge", "demo"]) == 0
    assert json.loads(capsys.readouterr().out)["similar_lessons"][0]["score"] > 0.3
    for c in demo.CLOSURES:
        _approved(kb, c)
    (tmp_path / "kb.json").write_text(json.dumps(kb.export()))
    (tmp_path / "case.json").write_text(json.dumps(demo.NEW_CASE_F))
    assert (
        cli(
            ["knowledge", "search", "--kb", str(tmp_path / "kb.json"), "--case", str(tmp_path / "case.json"), "-k", "1"]
        )
        == 0
    )
    assert len(json.loads(capsys.readouterr().out)) == 1
