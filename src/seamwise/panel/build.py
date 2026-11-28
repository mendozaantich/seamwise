# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Turn rule-set results into panel data. The panel never decides anything: every band, lamp and
verdict shown is copied from a SizingResult, CollisionAssessment, TriggerResult or Congruence."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from .. import __version__
from .. import running_case as rc
from ..collision import CollisionAssessment, Wave, assess_pair
from ..model import Archetype, Measure, SizingResult
from ..monitoring import Catalyst, trigger
from ..response import congruence, select_mode
from ..ruleset import Ruleset, canonical
from ..sizing import band_from_boundaries
from .state import CatalystTrace, GateView, Gauge, PanelState, Recognition, ResponseView, Scenario, WaveView

_M = {
    Measure.TIME: "time",
    Measure.COST: "cost",
    Measure.IMPACT: "impact",
    Measure.REACH: "reach",
    Measure.REVERSIBILITY: "reversibility",
}
_TABLE = {Measure.TIME: "time_hours", Measure.COST: "cost_pct", Measure.IMPACT: "impact_pct"}

ZONE_ES = {
    "parts release": "liberación de repuestos",
    "work-order approval": "aprobación de órdenes de trabajo",
    "planning": "planificación",
    "fleet availability": "disponibilidad de flota",
    "shift supervision": "supervisión de turno",
    "parts-release approval hand-off": "traspaso de aprobación de liberación de repuestos",
    "CMMS routing": "enrutamiento del CMMS",
    "approval role": "rol de aprobación",
    "cleaning schedule": "programa de limpieza",
    "cleaning contract": "contrato de limpieza",
    "vehicle access windows": "ventanas de acceso a vehículos",
    "contract-labor scheduling": "programación de personal contratado",
    "HR administration": "administración de RR. HH.",
    "contract-labor pool": "bolsa de personal contratado",
}
REASON_ES = {
    "effective band": "banda efectiva",
    "Reach base band >= 4": "Alcance base ≥ 4",
    "Reversibility base band >= 4": "Reversibilidad base ≥ 4",
    "criticality flag": "marca de criticidad",
    "collision detected": "colisión detectada",
}
LABELS = {
    "A": ("CMMS migration", "Migración del CMMS"),
    "B": ("Shift reorganization", "Reorganización de turnos"),
    "C": ("Parts-release approvals", "Aprobación de repuestos"),
    "D": ("Cleaning-contract renewal", "Renovación del contrato de limpieza"),
    "E": ("Contract-labor transfer", "Traspaso de personal contratado"),
}


def _tr(s: str, lang: str) -> str:
    return ZONE_ES.get(s, s) if lang == "es" else s


def _reason(s: str, lang: str) -> str:
    if lang != "es":
        return s.replace(">=", "≥")
    for k, v in REASON_ES.items():
        if s.startswith(k):
            return v + s[len(k) :]
    return s


def label(pid: str, lang: str) -> str:
    en, es = LABELS.get(pid, (pid, pid))
    return en if lang == "en" else es


def gauge(
    result: SizingResult, lang: str, *, hybrid: bool = False, parents: Sequence[str] = (), provisional: bool = False
) -> Gauge:
    return Gauge(
        problem_id=result.problem_id,
        label=label(result.problem_id, lang),
        root_cause=result.root_cause.value,
        base_bands={_M[m]: b for m, b in result.base_bands.items()},
        composite=result.composite_base_band,
        driven_by_primary=result.driven_by_primary,
        escalation_step=result.escalation_step,
        escalation_deferred=result.escalation_deferred,
        convergence=result.primary_convergence,
        floor_applied=result.criticality_floor_applied,
        effective=result.effective_band,
        hybrid=hybrid,
        parents=tuple(parents),
        provisional=provisional,
    )


def wave_view(w: Wave, lang: str) -> WaveView:
    def zs(items: frozenset[str]) -> tuple[str, ...]:
        return tuple(sorted(_tr(z, lang) for z in items))

    return WaveView(w.id, label(w.id, lang), zs(w.direct), zs(w.adjacent), zs(w.peripheral))


def gate_view(c: CollisionAssessment, lang: str, hybrid_id: str | None = None) -> GateView:
    return GateView(
        pair=(c.wave_a, c.wave_b),
        lamps=(c.temporal, c.spatial, c.magnitude, c.interaction),
        outcome=c.outcome.value,
        shared_zone=tuple(sorted(_tr(z, lang) for z in c.shared_near_zone)),
        shared_dependencies=tuple(sorted(_tr(z, lang) for z in c.shared_dependencies)),
        hybrid_id=hybrid_id,
    )


def response_view(
    result: SizingResult, lang: str, *, collision: bool, actual_tier: int | None = None, ruleset: Ruleset | None = None
) -> ResponseView:
    mode, reasons = select_mode(result, collision_detected=collision, ruleset=ruleset)
    req = act = None
    verdict = None
    if actual_tier is not None:
        g = congruence(result, actual_tier, ruleset)
        req, act, verdict = g.required_tier, g.actual_tier, g.verdict
    return ResponseView(result.problem_id, mode.value, tuple(_reason(r, lang) for r in reasons), req, act, verdict)


def catalyst_trace(
    cat: Catalyst,
    observations: Sequence[float],
    archetype: Archetype,
    lang: str,
    *,
    indicator: str | None = None,
    unit: str = "h",
    ruleset: Ruleset | None = None,
) -> CatalystTrace:
    rs = ruleset or canonical()
    bounds = tuple(float(x) for x in rs.section("archetype_tables")[_TABLE[cat.measure]][archetype.value])
    bands = tuple(band_from_boundaries(v, bounds) for v in observations)
    fired_at = rule = None
    for k in range(1, len(observations) + 1):
        res = trigger(cat, list(observations[:k]), archetype, ruleset=rs)
        if res.fired:
            fired_at, rule = k - 1, (res.rule or "")[:1]
            break
    name = indicator or (cat.indicator if lang == "en" else "mediana de cierre de órdenes de trabajo")
    return CatalystTrace(
        name,
        unit,
        float(cat.baseline_median or 0.0),
        tuple(float(o) for o in observations),
        bounds,
        bands,
        rule,
        fired_at,
    )


def _base(lang: str, stage: int, rs: Ruleset) -> PanelState:
    return PanelState(
        case_id="RC-1",
        title=(
            "Running case — fleet maintenance depot"
            if lang == "en"
            else "Caso guía — depósito de mantenimiento de flota"
        ),
        lang=lang,
        stage=stage,
        period=("days 0–60" if lang == "en" else "días 0–60"),
        archetype=("high-change / transformation" if lang == "en" else "alto cambio / transformación"),
        ruleset_id=rs.ruleset_id,
        ruleset_sha256=rs.sha256,
        ruleset_canonical=rs.canonical,
        software=__version__,
    )


RECOGNITION_TEXT = {
    "A": {
        "en": (
            "Planning and systems",
            "CMMS project lead",
            "freeze CMMS configuration changes; review the routing table",
            "planning and stores",
            "a test of the parts-release interface",
        ),
        "es": (
            "Planificación y sistemas",
            "responsable del proyecto CMMS",
            "congelar los cambios de configuración del CMMS; revisar la tabla de enrutamiento",
            "planificación y almacén",
            "una prueba de la interfaz de liberación de repuestos",
        ),
    },
    "B": {
        "en": (
            "Depot operations",
            "depot operations manager",
            "confirm the approval roles in force after the reorganization",
            "shift supervision and HR",
            "a map of approval roles after the reorganization",
        ),
        "es": (
            "Operaciones del depósito",
            "jefe de operaciones del depósito",
            "confirmar los roles de aprobación vigentes tras la reorganización",
            "supervisión de turno y RR. HH.",
            "un mapa de los roles de aprobación posterior a la reorganización",
        ),
    },
}


def recognition(pid: str, lang: str, ruleset: Ruleset | None = None) -> Recognition:
    """Stage 2 card: bands of the minimum, likely and maximum raw values, each sized by the rule set."""
    from ..sizing import size

    rs = ruleset or canonical()
    low, likely, high = (size(i, ruleset=rs) for i in rc.PROVISIONAL[pid])
    ranges = {_M[m]: (low.base_bands[m], likely.base_bands[m], high.base_bands[m]) for m in likely.base_bands}
    unit, owner, actions, involvement, missing = RECOGNITION_TEXT[pid][lang]
    return Recognition(
        problem_id=pid,
        label=LABELS[pid][0 if lang == "en" else 1],
        unit=unit,
        layer=rc.CATALYST.layer,
        owner=owner,
        owner_signed=True,
        hypothesis=likely.root_cause.value,
        ranges=ranges,
        composite=(low.composite_base_band, likely.composite_base_band, high.composite_base_band),
        actions=actions,
        involvement=involvement,
        missing=missing,
        critical=False,
    )


def running_case_states(lang: str = "en", ruleset: Ruleset | None = None) -> list[PanelState]:
    """The eight snapshots of the running case, chained by digest (Stage 1 … Stage 8)."""
    from ..collision import Interference
    from ..hybrid import PreventionAnswer, open_hybrid

    rs = ruleset or canonical()
    wa, wb = rc.waves()
    pair = assess_pair(wa, wb, rc.WINDOW, ruleset=rs)
    hyb = open_hybrid(
        "C",
        pair,
        Interference.CONSTRUCTIVE,
        "planning supervisor (interim)",
        PreventionAnswer.NO_OWNER_HANDOFF_SEQUENCING_OR_RULE,
        rc.C,
        ruleset=rs,
    )
    c = hyb.sizing
    cat = catalyst_trace(rc.CATALYST, rc.CATALYST_OBS, rc.ARCH, lang, ruleset=rs)
    g_a, g_b = gauge(wa.sizing, lang), gauge(wb.sizing, lang)
    g_c = gauge(c, lang, hybrid=True, parents=("A", "B"))
    waves = (wave_view(wa, lang), wave_view(wb, lang))
    gate = gate_view(pair, lang, hybrid_id="C")
    resp = (
        response_view(wa.sizing, lang, collision=True, ruleset=rs),
        response_view(wb.sizing, lang, collision=True, ruleset=rs),
        response_view(c, lang, collision=True, actual_tier=2, ruleset=rs),
    )
    if lang == "en":
        scen = (
            Scenario("Expected", 2, "interim approval rule on day 2; Time back to B2 in about 10 days"),
            Scenario("Worst", 5, "rule delayed and the operator escalates; C stays at B5"),
            Scenario("Best", None, "not stated in the case"),
        )
        recs = (
            "A · technical · effective 4",
            "B · structural · effective 4",
            "C · process · effective 5 · parents A, B · constructive",
        )
    else:
        scen = (
            Scenario("Esperado", 2, "regla provisional el día 2; Tiempo vuelve a B2 en unos 10 días"),
            Scenario("Peor", 5, "la regla se retrasa y el operador eleva su reclamación; C sigue en B5"),
            Scenario("Mejor", None, "no se indica en el caso"),
        )
        recs = (
            "A · técnica · efectiva 4",
            "B · estructural · efectiva 4",
            "C · de proceso · efectiva 5 · origen A, B · constructiva",
        )

    plan: list[dict[str, object]] = [
        {"catalyst": cat},
        {"catalyst": cat, "recognition": (recognition("A", lang, rs), recognition("B", lang, rs))},
        {"catalyst": cat, "gauges": (g_a, g_b)},
        {"catalyst": cat, "gauges": (g_a, g_b), "waves": waves},
        {"catalyst": cat, "gauges": (g_a, g_b), "waves": waves, "gates": (replace(gate, hybrid_id=None),)},
        {"catalyst": cat, "gauges": (g_a, g_b, g_c), "waves": waves, "gates": (gate,)},
        {"catalyst": cat, "gauges": (g_a, g_b, g_c), "waves": waves, "gates": (gate,), "responses": resp},
        {
            "catalyst": cat,
            "gauges": (g_a, g_b, g_c),
            "waves": waves,
            "gates": (gate,),
            "responses": resp,
            "scenarios": scen,
            "records": recs,
        },
    ]
    out: list[PanelState] = []
    prev = "0" * 64
    for i, fields in enumerate(plan, start=1):
        st = replace(_base(lang, i, rs), prev_digest=prev, **fields)  # type: ignore[arg-type]
        out.append(st)
        prev = st.digest
    return out


def counterexample_states(lang: str = "en", ruleset: Ruleset | None = None) -> dict[str, PanelState]:
    """Section 10, Table 10.2: D (co-occurrence) and E (miss, then corrected)."""
    rs = ruleset or canonical()
    wa, wb = rc.waves()
    wd, we, wb2 = rc.wave_d(), rc.wave_e(), rc.wave_b_corrected()
    out: dict[str, PanelState] = {}
    for key, (w1, w2) in {"D": (wa, wd), "E": (wb, we), "E*": (wb2, we)}.items():
        a = assess_pair(w1, w2, rc.WINDOW, ruleset=rs)
        st = replace(
            _base(lang, 5, rs),
            case_id=f"RC-1/{key}",
            gauges=(gauge(w1.sizing, lang), gauge(w2.sizing, lang)),
            waves=(wave_view(w1, lang), wave_view(w2, lang)),
            gates=(gate_view(a, lang),),
        )
        out[key] = st
    return out
