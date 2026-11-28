# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Fictional training scenario for guided SOP runs: “Harbor Point Rail Depot”.

Everything here is invented for training. It reproduces the document's running case (CMMS migration
A + shift reorganization B = hybrid C) and adds names, dates and narration so that a new user can
rehearse every SOP before touching real data. No real organization, person or event is described."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from . import running_case as rc
from .calibration import calibrate
from .collision import Interference, Wave, assess_pair
from .hybrid import PreventionAnswer, open_hybrid
from .matrices import cause_effect_rank, wave_state
from .model import Measure
from .monitoring import trigger
from .pilot import precision_recall, weighted_kappa, within_one_band
from .response import congruence, light_summary, select_mode
from .sizing import band_from_boundaries, size

DISCLAIMER = {
    "en": "Training scenario. Harbor Point Rail Depot and every person, date and figure in it are fictional.",
    "es": "Escenario de formación. Harbor Point Rail Depot y todas sus personas, fechas y cifras son ficticias.",
}

PEOPLE = {
    "analyst": "Maya Torres",
    "unit_owner": "Daniel Reyes",
    "sponsor": "Laura Chen",
    "data_steward": "Priya Nair",
    "reviewer": "Samuel Okafor",
    "governance_officer": "Elena Ruiz",
}

START = datetime(2026, 3, 2, 8, 0)
SOP_DAY = {
    "SOP-11": -21,
    "SOP-01": 14,
    "SOP-02": 15,
    "SOP-03": 16,
    "SOP-04": 17,
    "SOP-05": 17,
    "SOP-06": 18,
    "SOP-07": 19,
    "SOP-08": 19,
    "SOP-09": 20,
    "SOP-10": 45,
    "SOP-12": 120,
}

NARRATION = {
    "SOP-11": {
        "en": "Rewind to three weeks before go-live, when the CMMS cutover (A) and the shift reorganization "
        "(B) were on the approval board. Had this SOP been run then, would C ever have happened?",
        "es": "Retrocedamos a tres semanas antes de la puesta en marcha, cuando el paso al CMMS (A) y la "
        "reorganización de turnos (B) estaban en el comité de aprobación. Si se hubiera ejecutado este "
        "SOP entonces, ¿habría existido C?",
    },
    "SOP-01": {
        "en": "Monday, week 3 after go-live. Planning supervisor Daniel Reyes notices work orders waiting for parts.",
        "es": "Lunes, semana 3 tras la puesta en marcha. El supervisor de planificación Daniel Reyes nota "
        "órdenes de trabajo esperando repuestos.",
    },
    "SOP-02": {
        "en": "The trigger has fired. Maya Torres, the analyst, opens the case.",
        "es": "La activación se ha disparado. Maya Torres, la analista, abre el caso.",
    },
    "SOP-03": {
        "en": "Maya completes the intake; Samuel Okafor, a maintenance engineer outside the migration team, "
        "reviews it.",
        "es": "Maya completa la admisión; Samuel Okafor, ingeniero de mantenimiento ajeno al equipo de "
        "migración, la revisa.",
    },
    "SOP-04": {
        "en": "With confirmed intakes, both problems are sized by the rules alone.",
        "es": "Con las admisiones confirmadas, ambos problemas se dimensionan solo con las reglas.",
    },
    "SOP-05": {
        "en": "Can the depot use its own bands yet? The data steward checks the routine history.",
        "es": "¿Puede el depósito usar ya sus propias bandas? La custodia de datos revisa el historial rutinario.",
    },
    "SOP-06": {
        "en": "Both waves are live in the same weeks and touch the same desk. Is this one problem, two, or three?",
        "es": "Ambas ondas están activas las mismas semanas y tocan el mismo puesto. ¿Es un problema, dos o tres?",
    },
    "SOP-07": {
        "en": "The fleet operator calls: trains are being held. How far has the wave travelled?",
        "es": "Llama el operador de la flota: hay trenes retenidos. ¿Hasta dónde ha llegado la onda?",
    },
    "SOP-08": {"en": "How much analysis does each problem deserve?", "es": "¿Cuánto análisis merece cada problema?"},
    "SOP-09": {
        "en": "C has been handled as routine by the planning supervisor. Is that enough?",
        "es": "C se ha gestionado como rutina por el supervisor de planificación. ¿Es suficiente?",
    },
    "SOP-10": {
        "en": "Six weeks later, the cases are closed. What does the depot learn?",
        "es": "Seis semanas después, los casos están cerrados. ¿Qué aprende el depósito?",
    },
    "SOP-12": {
        "en": "Four months later, Laura Chen asks for evidence before adopting the framework across the region.",
        "es": "Cuatro meses después, Laura Chen pide evidencia antes de adoptar el marco en toda la región.",
    },
}

ROUTINE_WEEKLY_HOURS = rc.ROUTINE_WEEKLY_HOURS
VERDICT_ES = {
    "under-reaction": "REACCIÓN INSUFICIENTE",
    "over-reaction": "REACCIÓN EXCESIVA",
    "congruent": "CONGRUENTE",
}
INTAKE: dict[str, dict[str, Any]] = {
    "A": {
        "evidence": {
            "en": "documented (migration defect log)",
            "es": "documentada (registro de defectos de la migración)",
        },
        "assumption": {
            "en": "the parts-release interface was tested — it was not",
            "es": "la interfaz de liberación de repuestos se probó — no se probó",
        },
        "criticality": False,
    },
    "B": {
        "evidence": {"en": "documented (reorganization memo)", "es": "documentada (memorando de reorganización)"},
        "assumption": {
            "en": "every approval moved with the role that held it — one did not",
            "es": "cada aprobación se trasladó con el rol que la tenía — una no",
        },
        "criticality": False,
    },
}
MEASURE_LABEL = {
    "en": {"time": "Time", "cost": "Cost", "impact": "Impact", "reach": "Reach", "reversibility": "Reversibility"},
    "es": {
        "time": "Tiempo",
        "cost": "Costo",
        "impact": "Impacto",
        "reach": "Alcance",
        "reversibility": "Reversibilidad",
    },
}
RULE_ES = {
    "a": "a: una observación en Banda 4 o superior",
    "b": "b: dos observaciones consecutivas en Banda 3 o superior",
    "c": "c: seis observaciones consecutivas del mismo lado de la mediana",
    "d": "d: evento declarado",
}
REASON_ES = {
    "effective band": "banda efectiva",
    "Reach base band >= 4": "banda base de Alcance >= 4",
    "Reversibility base band >= 4": "banda base de Reversibilidad >= 4",
    "criticality flag": "marca de criticidad",
    "collision detected": "colisión detectada",
}
TIER_ES = {
    1: ("Responsable local en el flujo rutinario; solo registrar", "Ninguna aparte de la rutinaria"),
    2: (
        "Responsable local; líder del equipo informado; corregir dentro del ciclo normal",
        "Siguiente revisión rutinaria",
    ),
    3: ("Responsable designado; plan correctivo con plazo; basta el Modo Light", "Semanal"),
    4: (
        "Equipo de respuesta multifuncional; evaluación en Modo Deep; patrocinador de nivel director",
        "Dos veces por semana",
    ),
    5: (
        "Patrocinador ejecutivo; grupo de trabajo dedicado; plan de control de resonancia",
        "Diaria hasta que la banda efectiva baje de 3",
    ),
}
TERM_ES = {
    "parts-release approval hand-off": "traspaso de aprobación de liberación de repuestos",
    "parts release": "liberación de repuestos",
    "work-order approval": "aprobación de órdenes de trabajo",
    "No interim approval rule during the transition": "No hay regla provisional de aprobación durante la transición",
    "Approval role eliminated by the reorganization": "Rol de aprobación eliminado por la reorganización",
    "CMMS routing rule points to the eliminated role": "La regla de enrutamiento del CMMS apunta al rol eliminado",
    "Approver training gap": "Brecha de formación de los aprobadores",
    "green": "VERDE",
    "amber": "ÁMBAR",
    "red": "ROJO",
}
CONDITION_LABEL = {
    "calibration_available": {"en": "no calibrated table to adopt", "es": "no hay tabla calibrada que adoptar"},
    "override_requested": {"en": "no override was requested", "es": "no se solicitó ninguna anulación"},
}


def tr(c: Context, term: str) -> str:
    return TERM_ES.get(term, term) if c.lang == "es" else term


CATALYST_ES = {
    "indicator": "mediana del tiempo de cierre de órdenes de trabajo (h)",
    "source": "sistema de mantenimiento",
    "owner": "supervisor de planificación",
    "cadence": "semanal",
    "layer": "meso",
}
REALIZED_C = {"time_hours": 6 * 24.0, "cost_pct": 4.2}
# Synthetic pilot sample (illustrative only, not evidence)
PILOT_ANALYST_1 = (2, 3, 4, 4, 5, 3, 2, 4, 5, 3, 4, 1)
PILOT_ANALYST_2 = (2, 3, 4, 3, 5, 3, 2, 4, 4, 3, 4, 1)
PILOT_REALIZED = (2, 3, 3, 4, 5, 4, 2, 4, 5, 2, 4, 2)
PILOT_FLAGGED = {"P03+P04", "P08+P09", "P05+P11"}
PILOT_CONFIRMED = {"P03+P04", "P08+P09", "P06+P07"}


@dataclass
class Context:
    lang: str = "en"
    flags: dict[str, bool] = field(
        default_factory=lambda: {"calibration_available": False, "override_requested": False}
    )
    results: dict[str, Any] = field(default_factory=dict)

    def t(self, en: str, es: str) -> str:
        return es if self.lang == "es" else en


Handler = Callable[[Context], tuple[list[str], dict[str, Any]]]


def _register_catalyst(c: Context) -> tuple[list[str], dict[str, Any]]:
    k = rc.CATALYST
    return (
        [
            c.t(
                f"Catalyst registered: {k.indicator} · source {k.source_system} · owner {k.owner} · baseline "
                f"{k.baseline_median:g} h · cadence {k.cadence} · layer {k.layer}.",
                f"Catalizador registrado: {CATALYST_ES['indicator']} · origen {CATALYST_ES['source']} · responsable "
                f"{CATALYST_ES['owner']} · línea base {k.baseline_median:g} h · cadencia {CATALYST_ES['cadence']} · "
                f"capa {CATALYST_ES['layer']}.",
            )
        ],
        {"indicator": k.indicator, "baseline_median": k.baseline_median},
    )


def _monitor(c: Context) -> tuple[list[str], dict[str, Any]]:
    t = trigger(rc.CATALYST, rc.CATALYST_OBS, rc.ARCH)
    obs = ", ".join(f"{v:g} h" for v in rc.CATALYST_OBS)
    return (
        [
            c.t(
                f"Weekly readings: {obs}. Trigger: {t.rule if t.fired else 'none'}.",
                f"Lecturas semanales: {obs}. Activación: {RULE_ES[t.rule[0]] if t.rule else 'ninguna'}.",
            )
        ],
        {"fired": t.fired, "rule": t.rule},
    )


def _recognize(c: Context) -> tuple[list[str], dict[str, Any]]:
    return (
        [
            c.t(
                "Epicenter A opened: CMMS migration (hypothesis: technical).",
                "Epicentro A abierto: migración del CMMS (hipótesis: técnica).",
            ),
            c.t(
                "Epicenter B opened: shift and supervision reorganization (hypothesis: structural).",
                "Epicentro B abierto: reorganización de turnos y supervisión (hipótesis: estructural).",
            ),
        ],
        {"epicenters": ["A", "B"]},
    )


def _provisional(c: Context) -> tuple[list[str], dict[str, Any]]:
    a, b = size(rc.A), size(rc.B)
    return (
        [
            c.t(
                f"Provisional effective bands: A = {a.effective_band}, B = {b.effective_band} "
                "(all values known, so no ranges are needed).",
                f"Bandas efectivas provisionales: A = {a.effective_band}, B = {b.effective_band} "
                "(todos los valores se conocen, no hacen falta rangos).",
            )
        ],
        {"A": a.effective_band, "B": b.effective_band},
    )


def _intake(c: Context) -> tuple[list[str], dict[str, Any]]:
    lines = []
    for pid, d in INTAKE.items():
        lines.append(
            c.t(
                f"Intake {pid}: evidence {d['evidence']['en']}; assumption to verify: "
                f"{d['assumption']['en']}; criticality: {'yes' if d['criticality'] else 'no'}.",
                f"Admisión {pid}: evidencia {d['evidence']['es']}; supuesto por verificar: "
                f"{d['assumption']['es']}; criticidad: {'sí' if d['criticality'] else 'no'}.",
            )
        )
    return lines, {"intakes": sorted(INTAKE)}


def _size(c: Context) -> tuple[list[str], dict[str, Any]]:
    lines, out = [], {}
    for inp in (rc.A, rc.B):
        r = size(inp)
        c.results[f"size_{inp.problem_id}"] = r
        bands = ", ".join(f"{MEASURE_LABEL[c.lang][m.value]} B{r.base_bands[m]}" for m in Measure)
        lines.append(
            c.t(
                f"{inp.problem_id}: bands {bands} → composite {r.composite_base_band}, escalation "
                f"+{r.escalation_step}, convergence +{r.primary_convergence} → effective {r.effective_band} "
                f"({r.label}).",
                f"{inp.problem_id}: bandas {bands} → compuesta {r.composite_base_band}, escalación "
                f"+{r.escalation_step}, convergencia +{r.primary_convergence} → efectiva {r.effective_band}.",
            )
        )
        out[inp.problem_id] = r.effective_band
    return lines, out


def _calibrate(c: Context) -> tuple[list[str], dict[str, Any]]:
    table = calibrate(ROUTINE_WEEKLY_HOURS, Measure.TIME, rc.ARCH)
    n = len(ROUTINE_WEEKLY_HOURS)
    c.flags["calibration_available"] = table is not None
    if table is None:
        return (
            [
                c.t(
                    f"{n} routine weekly observations (< 30): the high-change archetype table keeps governing.",
                    f"{n} observaciones semanales rutinarias (< 30): sigue rigiendo la tabla del arquetipo de alto "
                    "cambio.",
                )
            ],
            {"n": n, "calibrated": False},
        )
    return (
        [
            c.t(
                f"Calibrated with n = {table.n}; drift alert: {table.drift_alert}.",
                f"Calibrado con n = {table.n}; alerta de deriva: {table.drift_alert}.",
            )
        ],
        {"n": table.n, "calibrated": True},
    )


def _collide(c: Context) -> tuple[list[str], dict[str, Any]]:
    wa, wb = rc.waves()
    a = assess_pair(wa, wb, rc.WINDOW)
    c.results["collision"] = a
    es = {
        "Met": "Cumplido",
        "Not met": "No cumplido",
        "collision": "colisión",
        "watch": "vigilancia",
        "co_occurrence": "coocurrencia",
        "no_collision": "sin colisión",
        "1 Temporal": "1 Temporal",
        "2 Spatial": "2 Espacial",
        "3 Magnitude": "3 Magnitud",
        "4 Interaction": "4 Interacción",
        "Outcome": "Resultado",
    }
    lines = [f"  {c.t(name, es[name]):<14} {c.t(verdict, es[verdict])}" for name, verdict in a.table()]
    shared = ", ".join(tr(c, d) for d in sorted(a.shared_dependencies))
    lines.append(c.t(f"Shared hand-off: {shared}.", f"Traspaso compartido: {shared}."))
    return lines, {"outcome": a.outcome.value}


def _open_hybrid(c: Context) -> tuple[list[str], dict[str, Any]]:
    h = open_hybrid(
        "C",
        c.results["collision"],
        Interference.CONSTRUCTIVE,
        PEOPLE["unit_owner"] + " (interim)",
        PreventionAnswer.NO_OWNER_HANDOFF_SEQUENCING_OR_RULE,
        rc.C,
        now=START + timedelta(days=18),
    )
    c.results["hybrid"] = h
    s = h.sizing
    return (
        [
            c.t(
                "Hybrid C opened. Question: what absence would have made the overlap harmless? Answer: an owner "
                "and an interim approval rule → root cause reclassified as PROCESS.",
                "Híbrido C abierto. Pregunta: ¿qué ausencia habría hecho inofensivo el solapamiento? Respuesta: un "
                "responsable y una regla provisional de aprobación → causa raíz reclasificada como PROCESO.",
            ),
            c.t(
                f"C sized independently: composite {s.composite_base_band}, escalation +{s.escalation_step}, "
                f"convergence +{s.primary_convergence} → effective {s.effective_band} ({s.label}). "
                "More severe than either parent.",
                f"C dimensionado de forma independiente: compuesta {s.composite_base_band}, escalación "
                f"+{s.escalation_step}, convergencia +{s.primary_convergence} → efectiva {s.effective_band}. "
                "Más grave que cualquiera de sus problemas de origen.",
            ),
        ],
        {"record": "C", "root_cause": h.root_cause.value, "effective_band": s.effective_band},
    )


def _matrices(c: Context) -> tuple[list[str], dict[str, Any]]:
    state = wave_state(rc.IMPACT_MATRIX_C, new_unit_or_external_joined=True)
    ranked = cause_effect_rank(rc.CAUSE_EFFECT_C)
    lines = [
        c.t(
            f"Wave state of C: {state} (an external party, the fleet operator, joined).",
            f"Estado de la onda C: {'en resonancia' if state == 'resonating' else 'contenida'} (se sumó una "
            "parte externa, el operador de la flota).",
        )
    ]
    lines += [f"  {score:>4.0f}  {tr(c, cause)}" for cause, score in ranked]
    return lines, {"wave_state": state, "top_cause": ranked[0][0]}


def _mode(c: Context) -> tuple[list[str], dict[str, Any]]:
    out, lines = {}, []
    for key, collided in (("size_A", False), ("size_B", False)):
        r = c.results.get(key) or size(rc.A if key.endswith("A") else rc.B)
        mode, why = select_mode(r, collided)
        out[r.problem_id] = mode.value
        lines.append(f"{r.problem_id}: {mode.value.upper()} — {_reasons(c, why)}")
    hc = c.results["hybrid"].sizing if "hybrid" in c.results else size(rc.C)
    mode, why = select_mode(hc, True)
    out["C"] = mode.value
    lines.append(f"C: {mode.value.upper()} — {_reasons(c, why)}")
    dash = light_summary(hc, True)
    lines.append(
        c.t(
            f"Light Mode dashboard for C: {dash['effective']['light'].upper()} · {dash['flag']}",
            f"Tablero del Modo Light para C: {tr(c, dash['effective']['light'])} · Escalar al Modo Deep",
        )
    )
    return lines, out


def _reasons(c: Context, why: tuple[str, ...]) -> str:
    if c.lang != "es":
        return "; ".join(why)
    out = []
    for w in why:
        key = "effective band" if w.startswith("effective band") else w
        out.append(REASON_ES[key] + (w[len("effective band") :] if key == "effective band" else ""))
    return "; ".join(out)


def _respond(c: Context) -> tuple[list[str], dict[str, Any]]:
    hc = c.results["hybrid"].sizing if "hybrid" in c.results else size(rc.C)
    g = congruence(hc, actual_tier=2)
    return (
        [
            c.t(
                f"Required tier {g.required_tier}: {g.required_response} (review: {g.review_cadence}).",
                f"Nivel requerido {g.required_tier}: {TIER_ES[g.required_tier][0]} (revisión: "
                f"{TIER_ES[g.required_tier][1]}).",
            ),
            c.t(
                f"Actual tier {g.actual_tier} → {g.verdict.upper()}. Escalate to Laura Chen today.",
                f"Nivel actual {g.actual_tier} → {VERDICT_ES[g.verdict]}. Escalar hoy a Laura Chen.",
            ),
        ],
        {"verdict": g.verdict, "required_tier": g.required_tier},
    )


def _close(c: Context) -> tuple[list[str], dict[str, Any]]:
    hc = c.results["hybrid"].sizing if "hybrid" in c.results else size(rc.C)
    from .ruleset import canonical

    rs = canonical()
    implied = max(
        band_from_boundaries(REALIZED_C["time_hours"], rs.boundaries(Measure.TIME, rc.ARCH)),
        band_from_boundaries(REALIZED_C["cost_pct"], rs.boundaries(Measure.COST, rc.ARCH)),
    )
    ok = abs(hc.effective_band - implied) <= 1
    return (
        [
            c.t(
                f"Realized: {REALIZED_C['time_hours'] / 24:g} days of disruption, {REALIZED_C['cost_pct']:g} % of "
                f"budget → implied band {implied}. Predicted {hc.effective_band}: "
                f"{'within one band' if ok else 'outside one band'}.",
                f"Real: {REALIZED_C['time_hours'] / 24:g} días de disrupción, {REALIZED_C['cost_pct']:g} % del "
                f"presupuesto → banda implícita {implied}. Predicha {hc.effective_band}: "
                f"{'a una banda o menos' if ok else 'a más de una banda'}.",
            )
        ],
        {"predicted": hc.effective_band, "implied": implied, "within_one": ok},
    )


def _history(c: Context) -> tuple[list[str], dict[str, Any]]:
    closed = 3
    return (
        [
            c.t(
                "Archived: A, B and C (C linked to parents A and B, typed constructive interference).",
                "Archivados: A, B y C (C vinculado a sus problemas de origen A y B, tipificado como interferencia "
                "constructiva).",
            ),
            c.t(
                f"Closed events for this archetype: {closed} (< 30) → no recalibration allowed yet.",
                f"Eventos cerrados para este arquetipo: {closed} (< 30) → aún no se permite recalibrar.",
            ),
        ],
        {"archived": ["A", "B", "C"], "recalibration_allowed": False},
    )


def _screen(c: Context) -> tuple[list[str], dict[str, Any]]:
    wa, wb = rc.waves()
    planned_a = Wave(wa.sizing, -21, 90, wa.direct, wa.adjacent, wa.peripheral, wa.dependencies)
    planned_b = Wave(wb.sizing, -21, 90, wb.direct, wb.adjacent, wb.peripheral, wb.dependencies)
    a = assess_pair(planned_a, planned_b, (-21, 90))
    review = a.spatial and a.interaction
    return (
        [
            c.t(
                f"Criterion 2 (shared zone): {'met' if a.spatial else 'not met'} — "
                f"{', '.join(sorted(a.shared_near_zone))}.",
                f"Criterio 2 (zona compartida): {'cumplido' if a.spatial else 'no cumplido'} — "
                f"{', '.join(tr(c, z) for z in sorted(a.shared_near_zone))}.",
            ),
            c.t(
                f"Criterion 4 (interaction): {'met' if a.interaction else 'not met'} — "
                f"{', '.join(sorted(a.shared_dependencies))}.",
                f"Criterio 4 (interacción): {'cumplido' if a.interaction else 'no cumplido'} — "
                f"{', '.join(tr(c, d) for d in sorted(a.shared_dependencies))}.",
            ),
            c.t(
                "Interaction review REQUIRED before go-live." if review else "Standard change control.",
                "Revisión de interacción OBLIGATORIA antes de la puesta en marcha."
                if review
                else "Control de cambios estándar.",
            ),
        ],
        {"interaction_review": review},
    )


def _pilot(c: Context) -> tuple[list[str], dict[str, Any]]:
    k = weighted_kappa(PILOT_ANALYST_1, PILOT_ANALYST_2)
    w = within_one_band(PILOT_ANALYST_1, PILOT_REALIZED)
    p, r = precision_recall(PILOT_FLAGGED, PILOT_CONFIRMED)
    lines = [
        c.t(
            "Synthetic sample of 12 cases (illustrative, not evidence):",
            "Muestra sintética de 12 casos (ilustrativa, no es evidencia):",
        ),
        f"  {c.t('weighted kappa', 'kappa ponderado')} = {k:.2f}  {'✓' if k >= 0.6 else '✗'} (≥ 0.6)",
        f"  {c.t('within one band', 'a una banda o menos')} = {w:.0%}  {'✓' if w >= 0.8 else '✗'} (≥ 80 %)",
        f"  {c.t('precision / recall', 'precisión / exhaustividad')} = {p:.2f} / {r:.2f}  "
        f"{'✓' if p >= 0.6 else '✗'} / {'✓' if r >= 0.7 else '✗'}",
    ]
    met = k >= 0.6 and w >= 0.8 and p >= 0.6 and r >= 0.7
    lines.append(
        c.t(
            "Suggested decision: ADOPT."
            if met
            else "Suggested decision: REVISE — collision recall is below target; "
            "review missed hybrids before adopting.",
            "Decisión sugerida: ADOPTAR."
            if met
            else "Decisión sugerida: REVISAR — la exhaustividad de colisiones está bajo la meta; analizar los "
            "híbridos no detectados antes de adoptar.",
        )
    )
    return lines, {"kappa": round(k, 4), "within_one": w, "precision": p, "recall": r}


HANDLERS: dict[str, Handler] = {
    "register_catalyst": _register_catalyst,
    "monitor": _monitor,
    "recognize": _recognize,
    "provisional_size": _provisional,
    "intake": _intake,
    "size": _size,
    "calibrate": _calibrate,
    "collide": _collide,
    "open_hybrid": _open_hybrid,
    "matrices": _matrices,
    "mode": _mode,
    "respond": _respond,
    "close": _close,
    "history": _history,
    "screen": _screen,
    "pilot": _pilot,
}


def sim_time(sop_id: str, step_n: int) -> datetime:
    return START + timedelta(days=SOP_DAY.get(sop_id, 0), minutes=15 * step_n)
