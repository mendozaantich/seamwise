# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""SOP pack integrity, rendering, guided runs, pause/resume, audit chain, pilot metrics and CLI."""

import copy
import importlib.util
import json
from pathlib import Path

import pytest

from seamwise import RulesetIntegrityError, ValidationError, precision_recall, weighted_kappa, within_one_band
from seamwise.audit import verify
from seamwise.cli import main as cli
from seamwise.guide import ScriptedIO, run
from seamwise.scenario import HANDLERS
from seamwise.sop import ACTIONS, PACK_SHA256, canonical_pack, export_markdown, load_pack, render_markdown

ROOT = Path(__file__).resolve().parents[1]
TOTAL_STEPS = sum(len(s["steps"]) for s in canonical_pack().sops)


def _authoring_module():
    spec = importlib.util.spec_from_file_location("build_sop_pack", ROOT / "tools" / "build_sop_pack.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---- single source of truth ----
def test_shipped_json_equals_authoring_source():
    shipped = (ROOT / "src/seamwise/sops/sop-pack-1.2.json").read_text(encoding="utf-8")
    assert shipped == _authoring_module().build(), "run: python tools/build_sop_pack.py"


def test_pack_is_canonical_and_complete():
    pack = canonical_pack()
    assert pack.canonical and pack.sha256 == PACK_SHA256
    assert [s["id"] for s in pack.sops] == [f"SOP-{i:02d}" for i in range(1, 16)]
    used = {st["action"] for s in pack.sops for st in s["steps"] if st.get("action")}
    assert used <= ACTIONS and used <= set(HANDLERS)


def test_tampered_or_malformed_pack():
    data = copy.deepcopy(canonical_pack().data)
    data = json.loads(json.dumps(data))
    data["sops"][3]["steps"][0]["text"]["en"] = "Guess the band."
    assert load_pack(data).canonical is False
    bad = json.loads(json.dumps(canonical_pack().data))
    bad["sops"][0]["steps"][0]["action"] = "rm_rf"
    with pytest.raises(RulesetIntegrityError):
        load_pack(bad)
    bad = json.loads(json.dumps(canonical_pack().data))
    bad["sops"][0]["purpose"].pop("es")
    with pytest.raises(RulesetIntegrityError):
        load_pack(bad)


@pytest.mark.parametrize("lang", ["en", "es"])
def test_rendering_contains_every_step(lang):
    pack = canonical_pack()
    md = export_markdown(pack, lang)
    for s in pack.sops:
        assert f"## {s['id']} — {s['title'][lang]}" in md
        assert f"{len(s['steps'])}. " in render_markdown(pack, s["id"], lang)
    with pytest.raises(ValidationError):
        render_markdown(pack, "SOP-99", lang)


# ---- guided runs ----
def test_full_auto_run_reproduces_the_running_case(tmp_path):
    io = ScriptedIO()
    r = run(["all"], tmp_path / "s", io=io)
    assert r.status == "completed" and r.steps_done == TOTAL_STEPS
    o = r.outputs
    assert o["SOP-01.monitor"]["rule"].startswith("b:")
    assert o["SOP-04.size"] == {"A": 4, "B": 4}
    assert o["SOP-06.collide"]["outcome"] == "collision"
    assert o["SOP-06.open_hybrid"] == {"record": "C", "root_cause": "process", "effective_band": 5}
    assert o["SOP-07.matrices"]["wave_state"] == "resonating"
    assert o["SOP-08.mode"] == {"A": "deep", "B": "deep", "C": "deep"}
    assert o["SOP-09.respond"]["verdict"] == "under-reaction"
    assert o["SOP-09.close"]["within_one"] is True
    assert o["SOP-11.screen"]["interaction_review"] is True
    assert o["SOP-12.pilot"]["kappa"] >= 0.6
    ok, n, _ = verify(tmp_path / "s" / "audit.jsonl")
    assert ok and n == TOTAL_STEPS + 2  # start + steps + end
    assert any("Signed by: Laura Chen" in line for line in io.lines)
    assert any("fictional" in line for line in io.lines)


def test_spanish_run(tmp_path):
    io = ScriptedIO()
    run(["SOP-06"], tmp_path / "s", io=io, lang="es")
    text = "\n".join(io.lines)
    assert "Prueba de colisión" in text and "colisión" in text and "Firmado por: Laura Chen" in text
    assert "Not met" not in text and "Met" not in text.replace("Matriz", "")


def test_pause_and_resume(tmp_path):
    session = tmp_path / "s"
    first = run(["SOP-01", "SOP-02"], session, io=ScriptedIO(answers=["p"]))
    assert first.status == "paused" and first.steps_done == 1
    second = run(["SOP-01", "SOP-02"], session, io=ScriptedIO())
    assert second.status == "completed" and second.steps_done == 13
    assert verify(session / "audit.jsonl")[0]
    events = [json.loads(x)["event"] for x in (session / "audit.jsonl").read_text().splitlines()]
    assert events.count("paused") == 1 and events[0] == "session_start" and events[-1] == "session_end"


def test_named_signer_is_recorded(tmp_path):
    session = tmp_path / "s"
    # SOP-02: step 1 prompt, step 2 signer then prompt ...
    run(["SOP-02"], session, io=ScriptedIO(answers=["", "J. Doe"]))
    entries = [json.loads(x) for x in (session / "audit.jsonl").read_text().splitlines()]
    signed = [e for e in entries if e["detail"].get("signed_by")]
    assert signed[0]["detail"]["signed_by"] == "J. Doe" and signed[0]["actor"] == "J. Doe"


def test_conditional_checkpoints_are_skipped_and_logged(tmp_path):
    run(["SOP-05", "SOP-08"], tmp_path / "s", io=ScriptedIO())
    entries = [json.loads(x) for x in (tmp_path / "s" / "audit.jsonl").read_text().splitlines()]
    assert sum(e["detail"].get("checkpoint") == "not_required" for e in entries) == 2


def test_audit_tampering_detected(tmp_path):
    run(["SOP-04"], tmp_path / "s", io=ScriptedIO())
    log = tmp_path / "s" / "audit.jsonl"
    lines = log.read_text().splitlines()
    edited = json.loads(lines[2])
    edited["actor"] = "Someone else"
    log.write_text("\n".join([*lines[:2], json.dumps(edited), *lines[3:]]) + "\n")
    assert verify(log)[0] is False
    log.write_text("\n".join([lines[0], *lines[2:]]) + "\n")  # deleted line
    assert verify(log)[0] is False
    log.write_text(lines[0] + "\n{broken\n")
    assert verify(log)[0] is False


def test_run_input_errors(tmp_path):
    with pytest.raises(ValidationError):
        run(["SOP-77"], tmp_path / "s", io=ScriptedIO())
    with pytest.raises(ValidationError):
        run(["all"], tmp_path / "s", io=ScriptedIO(), lang="fr")


# ---- pilot metrics ----
def test_weighted_kappa():
    assert weighted_kappa([1, 2, 3, 4, 5], [1, 2, 3, 4, 5]) == pytest.approx(1.0)
    assert weighted_kappa([1, 2, 3, 4, 5], [5, 4, 3, 2, 1]) == pytest.approx(-1.0)
    assert 0 < weighted_kappa([1, 2, 3, 4, 5, 3], [1, 2, 4, 4, 5, 2], weights="linear") < 1
    for bad in (([], []), ([1, 2], [1]), ([0, 2], [1, 2])):
        with pytest.raises(ValidationError):
            weighted_kappa(*bad)
    with pytest.raises(ValidationError):
        weighted_kappa([1], [1], weights="cubic")


def test_within_one_and_precision_recall():
    assert within_one_band([3, 4, 5], [3, 2, 4]) == pytest.approx(2 / 3)
    assert precision_recall({"a", "b"}, {"b", "c", "d"}) == (0.5, pytest.approx(1 / 3))
    assert precision_recall(set(), set()) == (0.0, 0.0)
    with pytest.raises(ValidationError):
        within_one_band([], [])


# ---- CLI ----
def test_cli_sop_commands(tmp_path, capsys):
    assert cli(["sop", "list", "--lang", "es"]) == 0
    assert "SOP-12" in capsys.readouterr().out
    assert cli(["sop", "show", "SOP-06"]) == 0
    assert "Collision test" in capsys.readouterr().out
    assert cli(["sop", "export", "--lang", "es"]) == 0
    assert capsys.readouterr().out.count("## SOP-") == 15
    session = str(tmp_path / "s")
    assert cli(["sop", "run", "SOP-04", "--session", session, "--auto"]) == 0
    assert "effective 4" in capsys.readouterr().out
    assert cli(["sop", "verify", session]) == 0
    log = Path(session) / "audit.jsonl"
    log.write_text(log.read_text().replace("Maya Torres", "M. Torres", 1))
    assert cli(["sop", "verify", session]) == 5
    assert cli(["sop", "show", "SOP-99"]) == 2


def test_a_session_refuses_to_resume_under_a_different_sop_pack(tmp_path):
    """A session is bound to the procedure it opened under. Steps are keyed by SOP and step number,
    so resuming against an edited pack would mark as done a step that is no longer the same step.
    The digests were already recorded at session_start; this is the check that reads them back."""
    session = tmp_path / "s"
    first = run(["SOP-01", "SOP-02"], session, io=ScriptedIO(answers=["p"]))
    assert first.status == "paused"

    edited = json.loads(json.dumps(canonical_pack().data))
    edited["sops"][3]["steps"][0]["text"]["en"] = "Guess the band."
    other = load_pack(edited)
    assert other.sha256 != PACK_SHA256

    with pytest.raises(RulesetIntegrityError, match="different SOP pack"):
        run(["SOP-01", "SOP-02"], session, io=ScriptedIO(), pack=other)

    # the canonical pack still resumes cleanly: the refusal is about the change, not the resume
    second = run(["SOP-01", "SOP-02"], session, io=ScriptedIO())
    assert second.status == "completed"


def test_a_crash_between_the_log_entry_and_the_state_file_does_not_replay_a_step(tmp_path):
    """The step is written to the audit log first and state.json second. A process that dies between
    the two used to resume with the step missing from `completed`, run it again and leave the record
    showing it executed twice — possibly with a different signer, and with nothing marking either
    entry as the repeat. The log is the evidence, so it is what says which steps are done."""
    session = tmp_path / "s"
    run(["SOP-01"], session, io=ScriptedIO(answers=["p"]))
    state_path, log_path = session / "state.json", session / "audit.jsonl"

    completed = json.loads(state_path.read_text())["completed"]
    assert completed, "the paused session recorded at least one step"
    # exactly the window: the log entry landed, the state file had not caught up
    state_path.write_text(json.dumps({"completed": completed[:-1], "version": "test"}))

    run(["SOP-01"], session, io=ScriptedIO())

    steps = [
        f"{e['sop']}:{e['step']}"
        for e in (json.loads(x) for x in log_path.read_text().splitlines() if x.strip())
        if e["event"] == "step"
    ]
    assert len(steps) == len(set(steps)), f"a step was recorded twice: {steps}"
    assert verify(log_path)[0]
