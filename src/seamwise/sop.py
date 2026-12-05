# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Standard Operating Procedures (document v1.2, Annex A) as controlled, machine-readable data.

The same pack produces the Annex of the document and drives the guided runs of the software, so
procedure text and executable steps cannot drift apart. The shipped pack is pinned by SHA-256
(the same integrity model as the rule set)."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from typing import Any

from .errors import RulesetIntegrityError, ValidationError
from .ruleset import checked_digest

PACK_FILE = "sop-pack-1.2.json"
PACK_SHA256 = "c19dc5bf53ec61beffc96316ea010cae3c2f4cd6c410479ec495b3c8cbf4aff1"
LANGS = ("en", "es")
ACTIONS = frozenset(
    {
        "register_catalyst",
        "monitor",
        "recognize",
        "provisional_size",
        "intake",
        "size",
        "calibrate",
        "collide",
        "open_hybrid",
        "matrices",
        "mode",
        "respond",
        "close",
        "history",
        "screen",
        "pilot",
    }
)
CONDITIONS = frozenset({"calibration_available", "override_requested"})
# Steps point at other procedures in their prose ("continue with SOP-04"), not in a field, so
# nothing structural held those references to the pack's own identifiers.
_SOP_REF = re.compile(r"SOP-\d+")


@dataclass(frozen=True)
class SopPack:
    data: Mapping[str, Any]
    sha256: str
    canonical: bool

    @property
    def sops(self) -> list[Mapping[str, Any]]:
        sops: list[Mapping[str, Any]] = self.data["sops"]
        return sops

    def get(self, sop_id: str) -> Mapping[str, Any]:
        if not isinstance(sop_id, str):  # `sop_id.upper()` is the first thing this reads
            raise ValidationError(f"SOP id must be a string, got {type(sop_id).__name__}")
        for s in self.sops:
            if s["id"] == sop_id.upper():
                return s
        raise ValidationError(f"unknown SOP {sop_id!r}; use one of {', '.join(s['id'] for s in self.sops)}")

    def role(self, key: str, lang: str) -> str:
        try:
            label: str = self.data["roles"][key][lang]
        except (KeyError, TypeError) as exc:
            raise ValidationError(f"unknown role {key!r} or language {lang!r}") from exc
        return label


def _validate(data: Mapping[str, Any]) -> None:
    try:
        roles = set(data["roles"])
        ids = [s["id"] for s in data["sops"]]
        if ids != [f"SOP-{i:02d}" for i in range(1, len(ids) + 1)]:
            raise RulesetIntegrityError("SOP identifiers must be SOP-01..SOP-NN in order")
        for s in data["sops"]:
            for key in ("title", "purpose", "scope", "trigger", "time_limits", "running_case"):
                if set(s[key]) != set(LANGS):
                    raise RulesetIntegrityError(f"{s['id']}.{key} must exist in {LANGS}")
            for key in ("inputs", "outputs", "controls"):
                if len(s[key]["en"]) != len(s[key]["es"]):
                    raise RulesetIntegrityError(f"{s['id']}.{key}: EN and ES lists differ in length")
            for letter, keys in s["raci"].items():
                if letter not in "RACI" or not set(keys) <= roles:
                    raise RulesetIntegrityError(f"{s['id']}: invalid RACI entry {letter}")
            numbers = [st["n"] for st in s["steps"]]
            if numbers != list(range(1, len(numbers) + 1)):
                raise RulesetIntegrityError(f"{s['id']}: steps must be numbered 1..n")
            for st in s["steps"]:
                if st.get("action") and st["action"] not in ACTIONS:
                    raise RulesetIntegrityError(f"{s['id']}.{st['n']}: unknown action {st['action']}")
                if st.get("checkpoint") and st["checkpoint"] not in roles:
                    raise RulesetIntegrityError(f"{s['id']}.{st['n']}: unknown checkpoint role")
                if st.get("checkpoint_if") and st["checkpoint_if"] not in CONDITIONS:
                    raise RulesetIntegrityError(f"{s['id']}.{st['n']}: unknown checkpoint condition")
                for field in ("text", "decision"):
                    for prose in (st.get(field) or {}).values():
                        for ref in _SOP_REF.findall(prose):
                            if ref not in set(ids):
                                raise RulesetIntegrityError(
                                    f"{s['id']}.{st['n']}: {field} refers to {ref}, which this pack does not define"
                                )
    except (AttributeError, KeyError, TypeError) as exc:
        # `AttributeError` because `s["raci"].items()` needs a mapping: a RACI block parsed as a
        # list, a string or null has no `.items`, and that escaped the two classes caught here.
        raise RulesetIntegrityError(f"malformed SOP pack: {exc}") from exc


def load_pack(data: Mapping[str, Any] | None = None) -> SopPack:
    if data is None:
        return canonical_pack()
    _validate(data)
    sha = checked_digest(data, "SOP pack")
    return SopPack(data, sha, sha == PACK_SHA256)


@lru_cache(maxsize=1)
def canonical_pack() -> SopPack:
    raw = resources.files("seamwise.sops").joinpath(PACK_FILE).read_text(encoding="utf-8")
    data = json.loads(raw)
    _validate(data)
    sha = checked_digest(data, "SOP pack")
    if sha != PACK_SHA256:
        raise RulesetIntegrityError(f"SOP pack digest mismatch: expected {PACK_SHA256}, got {sha}")
    return SopPack(data, sha, True)


# ---- rendering ---------------------------------------------------------------------------------
_HEAD = {
    "en": {
        "purpose": "Purpose",
        "scope": "Scope",
        "trigger": "Trigger",
        "raci": "Roles (RACI)",
        "inputs": "Inputs",
        "steps": "Procedure",
        "decision": "Decision",
        "checkpoint": "Sign-off",
        "due": "Time limit",
        "outputs": "Outputs and records",
        "time_limits": "Time limits",
        "controls": "Controls and indicators",
        "case": "Running case",
        "command": "Software",
        "sections": "Framework sections",
        "hours": "h",
    },
    "es": {
        "purpose": "Propósito",
        "scope": "Alcance",
        "trigger": "Disparador",
        "raci": "Roles (RACI)",
        "inputs": "Entradas",
        "steps": "Procedimiento",
        "decision": "Decisión",
        "checkpoint": "Firma",
        "due": "Plazo",
        "outputs": "Salidas y registros",
        "time_limits": "Plazos",
        "controls": "Controles e indicadores",
        "case": "Caso guía",
        "command": "Software",
        "sections": "Secciones del marco",
        "hours": "h",
    },
}


def raci_text(pack: SopPack, sop: Mapping[str, Any], lang: str) -> str:
    parts = []
    for letter in "RACI":
        keys = sop["raci"].get(letter, [])
        if keys:
            parts.append(f"{letter}: " + ", ".join(pack.role(k, lang) for k in keys))
    return " · ".join(parts)


def render_markdown(pack: SopPack, sop_id: str, lang: str = "en") -> str:
    if lang not in LANGS:
        raise ValidationError(f"lang must be one of {LANGS}")
    s = pack.get(sop_id)
    h = _HEAD[lang]
    out = [
        f"## {s['id']} — {s['title'][lang]}",
        "",
        f"**{h['sections']}:** {', '.join(s['sections'])} · **{h['command']}:** `seamwise sop run {s['id']}`",
        "",
        f"**{h['purpose']}.** {s['purpose'][lang]}",
        "",
        f"**{h['scope']}.** {s['scope'][lang]}",
        "",
        f"**{h['trigger']}.** {s['trigger'][lang]}",
        "",
        f"**{h['raci']}.** {raci_text(pack, s, lang)}",
        "",
        f"**{h['inputs']}.**",
        *[f"- {x}" for x in s["inputs"][lang]],
        "",
        f"**{h['steps']}.**",
    ]
    for st in s["steps"]:
        line = f"{st['n']}. {st['text'][lang]}"
        if st.get("decision"):
            line += f" **{h['decision']}:** {st['decision'][lang]}"
        if st.get("checkpoint"):
            line += f" **{h['checkpoint']}:** {pack.role(st['checkpoint'], lang)}."
        if st.get("due_hours") is not None:
            line += f" **{h['due']}:** {st['due_hours']} {h['hours']}."
        out.append(line)
    out += [
        "",
        f"**{h['outputs']}.**",
        *[f"- {x}" for x in s["outputs"][lang]],
        "",
        f"**{h['time_limits']}.** {s['time_limits'][lang]}",
        "",
        f"**{h['controls']}.**",
        *[f"- {x}" for x in s["controls"][lang]],
        "",
        f"*{h['case']}: {s['running_case'][lang]}*",
        "",
    ]
    return "\n".join(out)


def export_markdown(pack: SopPack, lang: str = "en") -> str:
    return "\n".join(render_markdown(pack, s["id"], lang) for s in pack.sops)
