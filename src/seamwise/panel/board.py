# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Kanban view of the framework (framework v1.7, Section 11.4).

Columns are the eight stages of the Epicenter Panel, grouped by macro-phase. Cards are case records.
Each column's exit policy is the rule or sign-off of the controlled SOP that governs that stage, and
the people on a card come from that SOP's RACI: R and A are the directly involved, C and I the
indirectly involved. The board shows decisions; it never makes them: a card moves only when the rule
is met. The export is read-only (CSV or JSON) for tools such as Jira, Planner or Trello."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import asdict, dataclass

from ..sop import canonical_pack
from .build import counterexample_states, running_case_states
from .i18n import STAGE_PHASE, stage_name

# Stage -> governing SOP and exit policy (bilingual). Stage 7 is the transition between Phases 3 and 4.
STAGE_SOP: dict[int, tuple[str, str, str]] = {
    1: ("SOP-01", "Trigger rule met (2.3)", "Regla de activación cumplida (2.3)"),
    2: ("SOP-02", "Owner named, signed", "Responsable designado, con firma"),
    3: ("SOP-04", "Intake confirmed; effective band recorded", "Admisión confirmada; banda efectiva registrada"),
    4: ("SOP-07", "Zones mapped; wave status recorded", "Zonas mapeadas; estado de la onda registrado"),
    5: ("SOP-06", "Four criteria assessed", "Cuatro criterios evaluados"),
    6: ("SOP-06", "Hybrid owner named, signed", "Responsable del híbrido designado, con firma"),
    7: ("SOP-09", "Closure approved, signed", "Cierre aprobado, con firma"),
    8: ("SOP-10", "Record archived and linked, signed", "Registro archivado y vinculado, con firma"),
}


@dataclass(frozen=True)
class Card:
    record: str
    title: str
    stage: int
    stage_name: str
    phase: str
    effective_band: int
    hybrid: bool
    parents: str
    governing_sop: str
    exit_policy: str
    responsible: str
    accountable: str
    consulted: str
    informed: str


def _roles(sop_id: str, lang: str) -> dict[str, str]:
    pack = canonical_pack().data
    names = pack["roles"]
    sop = next(s for s in pack["sops"] if s["id"] == sop_id)
    return {k: ", ".join(names[r][lang] for r in sop["raci"].get(k, [])) for k in "RACI"}


def running_case_board(lang: str = "en") -> list[Card]:
    """The running case seen at stage 6 (hybrid C just opened), plus counterexample D (co-occurrence).

    A and B wait in the collision test while C is owned. D was sized (effective band 3) and its pair with A
    was logged as co-occurrence at the gate, so it continues its own route to mode and response (stage 7);
    a non-collision never returns a sized record to monitoring. The positions are an illustration of how
    records move; bands come from the rule set."""
    st6 = running_case_states(lang)[5]
    d = next(g for g in counterexample_states(lang)["D"].gauges if g.problem_id == "D")
    where = {"A": 5, "B": 5, "C": 6}
    cards: list[Card] = []
    for g, stage in [*((g, where[g.problem_id]) for g in st6.gauges), (d, 7)]:
        sop, en, es = STAGE_SOP[stage]
        r = _roles(sop, lang)
        cards.append(
            Card(
                record=g.problem_id,
                title=g.label,
                stage=stage,
                stage_name=stage_name(stage, lang),
                phase="/".join(map(str, STAGE_PHASE[stage])),
                effective_band=g.effective,
                hybrid=g.hybrid,
                parents="+".join(g.parents),
                governing_sop=sop,
                exit_policy=en if lang == "en" else es,
                responsible=r["R"],
                accountable=r["A"],
                consulted=r["C"],
                informed=r["I"],
            )
        )
    return cards


def export(cards: list[Card], fmt: str = "csv") -> str:
    rows = [asdict(c) for c in cards]
    if fmt == "json":
        return json.dumps(rows, ensure_ascii=False, indent=2)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


__all__ = ["STAGE_SOP", "Card", "export", "running_case_board"]
