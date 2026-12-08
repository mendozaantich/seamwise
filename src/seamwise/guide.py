# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Guided SOP runs: step-by-step execution with sign-off checkpoints, time limits, pause/resume and a
hash-chained audit log. Uses the fictional training scenario (scenario.py)."""

from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Any, Protocol

from . import __version__
from .audit import AuditLog, read_entries
from .errors import RulesetIntegrityError, ValidationError
from .ruleset import canonical
from .scenario import CONDITION_LABEL, DISCLAIMER, HANDLERS, NARRATION, PEOPLE, Context, sim_time
from .sop import LANGS, SopPack, canonical_pack, raci_text

UI = {
    "en": {
        "step": "Step",
        "decision": "Decision",
        "signoff": "Sign-off required",
        "due": "Due by",
        "skip_cp": "Sign-off not required in this situation",
        "prompt": "[Enter] continue · [p] pause",
        "signer": "Name of the person signing (Enter = {name})",
        "paused": "Paused. Resume with the same command.",
        "done": "Run complete.",
        "resumed": "Resuming session: {n} steps already done.",
        "result": "Result",
        "purpose": "Purpose",
        "roles": "Roles",
        "records": "Audit log",
        "signed": "Signed by",
    },
    "es": {
        "step": "Paso",
        "decision": "Decisión",
        "signoff": "Firma requerida",
        "due": "Vence",
        "skip_cp": "No se requiere firma en esta situación",
        "prompt": "[Enter] continuar · [p] pausar",
        "signer": "Nombre de quien firma (Enter = {name})",
        "paused": "En pausa. Reanude con el mismo comando.",
        "done": "Ejecución completa.",
        "resumed": "Reanudando la sesión: {n} pasos ya realizados.",
        "result": "Resultado",
        "purpose": "Propósito",
        "roles": "Roles",
        "records": "Bitácora de auditoría",
        "signed": "Firmado por",
    },
}


class IO(Protocol):
    def say(self, text: str = "") -> None: ...

    def ask(self, prompt: str, default: str = "") -> str: ...


class ConsoleIO:
    def say(self, text: str = "") -> None:
        print(text)

    def ask(self, prompt: str, default: str = "") -> str:
        try:
            answer = input(f"{prompt} ").strip()
        except EOFError:
            return default
        return answer or default


@dataclass
class ScriptedIO:
    """Non-interactive IO for --auto runs and tests: answers come from a queue, else the default."""

    answers: list[str] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)

    def say(self, text: str = "") -> None:
        self.lines.append(text)

    def ask(self, prompt: str, default: str = "") -> str:
        self.lines.append(prompt)
        return self.answers.pop(0) if self.answers else default


@dataclass(frozen=True)
class RunResult:
    status: str  # "completed" | "paused"
    steps_done: int
    session: Path
    outputs: dict[str, Any]


def _load_state(path: Path) -> dict[str, Any]:
    """The convenience cache of completed steps, judged. The log remains the evidence.

    A file this package wrote, but one a person can edit and one that is read back to decide which
    steps a resumed run skips, so it is judged like any other file read from disk. `completed` has
    to be a list of strings and not merely iterable: `set("SOP-01:1")` is a set of seven
    characters, which is the same comparison-that-converts that accepted `tuple("abc")` as three
    lessons on 2 December and `sorted("12345")` as five response tiers on 5 December.
    """
    if not path.exists():
        return {"completed": [], "version": __version__}
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        # `UnicodeDecodeError` and the bare `ValueError` from an over-long integer literal are
        # both `ValueError`; a missing parent or a directory in the way is the `OSError`.
        raise ValidationError(f"cannot read session state {path}: {exc}") from exc
    except RecursionError as exc:
        raise ValidationError(f"session state {path} is nested too deeply to read") from exc
    if not isinstance(state, dict):
        raise ValidationError(f"session state {path} is {type(state).__name__}, not an object")
    done = state.get("completed", [])
    if not isinstance(done, list) or not all(isinstance(x, str) for x in done):
        raise ValidationError(f"session state {path}: completed is not a list of step keys")
    state["completed"] = done
    return state


def _read_log(log_path: Path) -> tuple[dict[str, Any] | None, set[str]]:
    """One pass over the audit log: what the session recorded when it opened, and which steps it has
    already recorded. Both come from the hash-chained log rather than from state.json, because the log
    is the evidence and the state file is a convenience cache that can fall behind it."""
    started: dict[str, Any] | None = None
    steps: set[str] = set()
    if not log_path.exists():
        return None, steps
    for entry in read_entries(log_path):
        event = entry.get("event")
        if event == "session_start" and started is None:
            detail = entry.get("detail", {})
            if not isinstance(detail, dict):
                # `_refuse_if_procedure_changed` reads the recorded digests off this, so a detail
                # that is not an object became an `AttributeError` there instead of being refused.
                raise ValidationError(
                    f"audit log {log_path}: session_start detail is {type(detail).__name__}, not an object"
                )
            started = detail
        elif event == "step":
            sop, step = entry.get("sop"), entry.get("step")
            # A bool is an int in Python, so `True` would otherwise pass as step number 1.
            if not isinstance(sop, str) or not isinstance(step, int) or isinstance(step, bool):
                raise ValidationError(
                    f"audit log {log_path}: a step entry has no usable sop and step number to key it by"
                )
            steps.add(f"{sop}:{step}")
    return started, steps


def _refuse_if_procedure_changed(started: dict[str, Any] | None, pack: SopPack, ruleset_sha: str) -> None:
    """A session is bound to the procedure it started under. Steps are keyed by SOP and step number,
    so resuming against a different pack would mark as done a step that is no longer the same step —
    which is exactly the silent substitution the digests exist to prevent (12.1)."""
    if started is None:  # no session_start on record: nothing to compare against
        return
    for label, recorded, current in (
        ("SOP pack", started.get("sop_pack_sha256"), pack.sha256),
        ("rule set", started.get("ruleset_sha256"), ruleset_sha),
    ):
        if recorded and recorded != current:
            raise RulesetIntegrityError(
                f"this session started under a different {label}: it recorded {recorded[:16]}… and the "
                f"one in force now is {current[:16]}…. Steps are keyed by SOP and step number, so the "
                f"completed steps no longer refer to the same procedure. Start a new session, or restore "
                f"the {label} the session was opened with."
            )


def _save_state(path: Path, state: dict[str, Any]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=1), encoding="utf-8")
    tmp.replace(path)  # atomic on POSIX and Windows


def run(
    sop_ids: Sequence[str], session: str | Path, *, io: IO | None = None, lang: str = "en", pack: SopPack | None = None
) -> RunResult:
    if lang not in LANGS:
        raise ValidationError(f"lang must be one of {LANGS}")
    io = io or ConsoleIO()
    pack = pack or canonical_pack()
    ui = UI[lang]
    ids = (
        [s["id"] for s in pack.sops]
        if not sop_ids or [x.lower() for x in sop_ids] == ["all"]
        else [pack.get(x)["id"] for x in sop_ids]
    )
    sdir = Path(session)
    sdir.mkdir(parents=True, exist_ok=True)
    state_path, log = sdir / "state.json", AuditLog(sdir / "audit.jsonl")
    state = _load_state(state_path)
    started_with, recorded_steps = _read_log(log.path)
    # A step the log already carries is done, whatever state.json says. The state file is written
    # after the log entry, so a process that dies between the two would otherwise replay the step and
    # leave the record showing it executed twice, possibly with a different signer, and nothing
    # marking either entry as the repeat.
    done: set[str] = set(state["completed"]) | recorded_steps
    ctx = Context(lang=lang)
    outputs: dict[str, Any] = {}

    if not done:
        rs = canonical()
        log.append(
            "session_start",
            actor=PEOPLE["analyst"],
            detail={
                "software": f"seamwise {__version__}",
                "sop_pack": pack.data["pack_id"],
                "sop_pack_sha256": pack.sha256,
                "sop_pack_canonical": pack.canonical,
                "ruleset": rs.ruleset_id,
                "ruleset_sha256": rs.sha256,
                "scenario": "Harbor Point Rail Depot (fictional)",
                "lang": lang,
            },
        )
        io.say(DISCLAIMER[lang])
    else:
        _refuse_if_procedure_changed(started_with, pack, canonical().sha256)
        io.say(ui["resumed"].format(n=len(done)))

    for sid in ids:
        sop = pack.get(sid)
        header_shown = False
        for st in sop["steps"]:
            key = f"{sid}:{st['n']}"
            action = st.get("action")
            if key in done:  # replay silently to rebuild context
                if action:
                    _, outputs[f"{sid}.{action}"] = HANDLERS[action](ctx)
                continue
            if not header_shown:
                io.say("")
                io.say(f"═══ {sid} — {sop['title'][lang]} ═══")
                io.say(NARRATION.get(sid, {}).get(lang, ""))
                io.say(f"{ui['purpose']}: {sop['purpose'][lang]}")
                io.say(f"{ui['roles']}: {raci_text(pack, sop, lang)}")
                header_shown = True
            when = sim_time(sid, st["n"])
            io.say("")
            io.say(f"{ui['step']} {st['n']}. {st['text'][lang]}")
            detail: dict[str, Any] = {}
            if action:
                lines, data = HANDLERS[action](ctx)
                outputs[f"{sid}.{action}"] = data
                detail["result"] = data
                io.say(f"  {ui['result']}:")
                for line in lines:
                    io.say(f"    {line}")
            if st.get("decision"):
                io.say(f"  ◆ {ui['decision']}: {st['decision'][lang]}")
            if st.get("due_hours") is not None:
                due = when + timedelta(hours=st["due_hours"])
                detail["due"] = due.isoformat()
                io.say(f"  ⏱ {ui['due']}: {due:%Y-%m-%d %H:%M}")
            actor = PEOPLE[sop["raci"]["R"][0]]
            if st.get("checkpoint"):
                role = st["checkpoint"]
                cond = st.get("checkpoint_if")
                if cond and not ctx.flags.get(cond, False):
                    io.say(f"  ✓ {ui['skip_cp']}: {CONDITION_LABEL[cond][lang]}.")
                    detail["checkpoint"] = "not_required"
                else:
                    default = PEOPLE[role]
                    io.say(f"  ✎ {ui['signoff']}: {pack.role(role, lang)}")
                    signer = io.ask(f"  {ui['signer'].format(name=default)}", default).strip() or default
                    detail["signed_by"], detail["signed_role"] = signer, role
                    actor = signer
                    io.say(f"  ✓ {ui['signed']}: {signer} ({pack.role(role, lang)}) · {when:%Y-%m-%d %H:%M}")
            log.append("step", sop=sid, step=st["n"], actor=actor, sim_time=when.isoformat(), detail=detail)
            done.add(key)
            state["completed"] = sorted(done)
            _save_state(state_path, state)
            if io.ask(f"  {ui['prompt']}", "").strip().lower() == "p":
                log.append("paused", sop=sid, step=st["n"], actor=actor, sim_time=when.isoformat())
                io.say(ui["paused"])
                return RunResult("paused", len(done), sdir, outputs)
    log.append("session_end", actor=PEOPLE["analyst"], detail={"steps_done": len(done)})
    io.say("")
    io.say(f"{ui['done']} {ui['records']}: {sdir / 'audit.jsonl'}")
    return RunResult("completed", len(done), sdir, outputs)


def main_run(sop_ids: Sequence[str], session: str, lang: str, auto: bool) -> int:
    io: IO = ScriptedIO() if auto else ConsoleIO()
    result = run(sop_ids, session, io=io, lang=lang)
    if auto and isinstance(io, ScriptedIO):
        sys.stdout.write(
            "\n".join(line for line in io.lines if not line.strip().startswith(("[Enter]", "Name of", "Nombre de")))
            + "\n"
        )
    return 0 if result.status in ("completed", "paused") else 1
