# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Bilingual labels of the Epicenter Panel. Terms follow the Glossary of both editions."""

from __future__ import annotations

S: dict[str, dict[str, str]] = {
    "brand": {"en": "SEAMWISE · EPICENTER PANEL", "es": "SEAMWISE · PANEL DE EPICENTRO"},
    "stage": {"en": "Stage", "es": "Etapa"},
    "of": {"en": "of", "es": "de"},
    "period": {"en": "Period", "es": "Periodo"},
    "archetype": {"en": "Archetype", "es": "Arquetipo"},
    "snapshot": {"en": "Snapshot", "es": "Instantánea"},
    "prev": {"en": "prev", "es": "ant."},
    "r_catalyst": {"en": "Catalyst and trigger", "es": "Catalizador y activación"},
    "r_sizing": {"en": "Sizing gauges", "es": "Medidores de dimensionamiento"},
    "r_waves": {"en": "Wave map", "es": "Mapa de ondas"},
    "r_gate": {"en": "Collision gate", "es": "Compuerta de colisión"},
    "r_response": {"en": "Mode and response", "es": "Modo y respuesta"},
    "r_project": {"en": "Projection and learning", "es": "Proyección y aprendizaje"},
    "r_ext": {
        "en": "Extensions (read-only, outside the rule set)",
        "es": "Extensiones (solo lectura, fuera del conjunto de reglas)",
    },
    "done": {"en": "DONE", "es": "COMPLETAS"},
    "next": {"en": "NEXT", "es": "PRÓXIMAS"},
    "hyb_chip": {
        "en": "Hybrid problem · only if a collision is confirmed · stage 6",
        "es": "Problema híbrido · solo si se confirma una colisión · etapa 6",
    },
    "no_ext": {"en": "none loaded", "es": "ninguna cargada"},
    "pending": {"en": "filled at stage", "es": "se completa en la etapa"},
    "hyb_slot1": {"en": "Hybrid problem", "es": "Problema híbrido"},
    "hyb_slot2": {"en": "only if a collision is", "es": "solo si se confirma"},
    "hyb_slot3": {"en": "confirmed (stage 6)", "es": "una colisión (etapa 6)"},
    "composite": {"en": "Composite", "es": "Compuesta"},
    "effective": {"en": "Effective", "es": "Efectiva"},
    "max": {"en": "max", "es": "máx."},
    "secondary": {"en": "SECONDARY", "es": "SECUNDARIAS"},
    "primary": {"en": "PRIMARY", "es": "PRIMARIAS"},
    "root": {"en": "root cause", "es": "causa raíz"},
    "esc": {"en": "root cause", "es": "causa raíz"},
    "conv": {"en": "convergence", "es": "convergencia"},
    "floor": {"en": "criticality floor", "es": "piso de criticidad"},
    "deferred": {"en": "deferred 48 h", "es": "diferida 48 h"},
    "cap": {"en": "cap", "es": "tope"},
    "provisional": {"en": "provisional sizing", "es": "dimensionamiento provisional"},
    "phase": {"en": "PHASE", "es": "FASE"},
    "rc_layer": {"en": "layer", "es": "capa"},
    "rc_owner": {"en": "Owner", "es": "Responsable"},
    "rc_signed": {"en": "signed · 24 h", "es": "firmado · 24 h"},
    "rc_hyp": {"en": "Hypothesis", "es": "Hipótesis"},
    "rc_confirm": {
        "en": "confirmed at stage 3 by an independent reviewer",
        "es": "se confirma en la etapa 3 (revisor independiente)",
    },
    "rc_measured": {"en": "measured", "es": "medido"},
    "rc_effective": {
        "en": "effective band: after the root cause is confirmed (stage 3)",
        "es": "banda efectiva: tras confirmar la causa raíz (etapa 3)",
    },
    "rc_actions": {"en": "Actions", "es": "Acciones"},
    "rc_involv": {"en": "involving", "es": "implica a"},
    "rc_missing": {"en": "Missing to perceive it fully", "es": "Falta para percibirlo"},
    "rc_crit_no": {"en": "Criticality: no · floor does not apply", "es": "Criticidad: no · el piso no aplica"},
    "rc_crit_yes": {"en": "Criticality: yes · floor 4, Deep review", "es": "Criticidad: sí · piso 4, revisión Deep"},
    "rc_range": {"en": "min–likely–max", "es": "mín.–probable–máx."},
    "hybrid": {"en": "hybrid", "es": "híbrido"},
    "parents": {"en": "parents", "es": "origen"},
    "direct": {"en": "direct", "es": "directa"},
    "adjacent": {"en": "adjacent", "es": "adyacente"},
    "peripheral": {"en": "peripheral", "es": "periférica"},
    "shared_zone": {"en": "Shared zone", "es": "Zona compartida"},
    "shared_dep": {"en": "Shared dependency", "es": "Dependencia compartida"},
    "none": {"en": "none", "es": "ninguna"},
    "c1": {"en": "1 Temporal", "es": "1 Temporal"},
    "c2": {"en": "2 Spatial", "es": "2 Espacial"},
    "c3": {"en": "3 Magnitude", "es": "3 Magnitud"},
    "c4": {"en": "4 Interaction", "es": "4 Interacción"},
    "o_collision": {"en": "Collision", "es": "Colisión"},
    "o_watch": {"en": "Watch", "es": "Vigilar"},
    "o_co_occurrence": {"en": "Co-occurrence", "es": "Coocurrencia"},
    "o_no_collision": {"en": "No collision", "es": "Sin colisión"},
    "opens": {"en": "opens hybrid", "es": "abre el híbrido"},
    "mode": {"en": "Mode", "es": "Modo"},
    "required": {"en": "required", "es": "requerido"},
    "actual": {"en": "actual", "es": "actual"},
    "tier": {"en": "Response tier", "es": "Nivel de respuesta"},
    "v_under-reaction": {"en": "Under-reaction", "es": "Subreacción"},
    "v_over-reaction": {"en": "Over-reaction", "es": "Sobrerreacción"},
    "v_congruent": {"en": "Congruent", "es": "Congruente"},
    "baseline": {"en": "baseline", "es": "línea base"},
    "obs": {"en": "observation", "es": "observación"},
    "fired": {"en": "rule fires", "es": "se cumple la regla"},
    "log": {"en": "log scale", "es": "escala log."},
    "scenario": {"en": "Scenario", "es": "Escenario"},
    "records": {"en": "Linked records", "es": "Registros vinculados"},
    "legend_bands": {"en": "Bands", "es": "Bandas"},
    "legend_sec": {"en": "Secondary (hatched)", "es": "Secundaria (rayada)"},
    "legend_pri": {"en": "Primary (solid)", "es": "Primaria (sólida)"},
    "met": {"en": "met", "es": "se cumple"},
    "not_met": {"en": "not met", "es": "no se cumple"},
    "pend": {"en": "pending", "es": "pendiente"},
    "attention": {"en": "attention / hybrid", "es": "atención / híbrido"},
    "generated": {"en": "Generated by Seamwise", "es": "Generado por Seamwise"},
    "ruleset": {"en": "rule set", "es": "conjunto de reglas"},
    "noncanon": {"en": "NON-CANONICAL", "es": "NO CANÓNICO"},
    "fiction": {
        "en": "Hypothetical running case — describes no real organization",
        "es": "Caso guía hipotético — no describe ninguna organización real",
    },
}

MEASURES: dict[str, dict[str, str]] = {
    "time": {"en": "Time", "es": "Tiempo"},
    "cost": {"en": "Cost", "es": "Costo"},
    "impact": {"en": "Impact", "es": "Impacto"},
    "reach": {"en": "Reach", "es": "Alcance"},
    "reversibility": {"en": "Reversib.", "es": "Reversib."},
}

BANDS: dict[str, tuple[str, ...]] = {
    "en": ("normal variation", "slightly elevated", "notable deviation", "major deviation", "extreme"),
    "es": ("variación normal", "ligeramente elevada", "desviación notable", "desviación mayor", "extrema"),
}

ROOT: dict[str, dict[str, str]] = {
    "technical": {"en": "Technical", "es": "Técnica"},
    "human": {"en": "Human", "es": "Humana"},
    "process": {"en": "Process", "es": "De proceso"},
    "structural": {"en": "Structural", "es": "Estructural"},
}

MODES: dict[str, dict[str, str]] = {"light": {"en": "Light", "es": "Light"}, "deep": {"en": "Deep", "es": "Deep"}}

# The eight stations of the instrument and the sections that define each one, as in document Table 1.2.
STAGES: tuple[tuple[str, str, str], ...] = (
    ("Monitor", "Monitorear", "2.1–2.4"),
    ("Recognize", "Reconocer", "2.5"),
    ("Size", "Dimensionar", "3"),
    ("Map waves", "Mapear ondas", "4.1"),
    ("Collision test", "Prueba de colisión", "5.2"),
    ("Hybrid", "Híbrido", "5.3–5.4"),
    ("Mode & response", "Modo y respuesta", "4.2 · 6 · 8"),
    ("Learn", "Aprender", "9"),
)

# Macro-phase of each stage (1.2). Stage 7 is a transition: mode selection belongs to Phase 3 and the
# response to Phase 4, so the phase boundary of the stage track passes through its centre.
STAGE_PHASE: dict[int, tuple[int, ...]] = {1: (1,), 2: (2,), 3: (3,), 4: (3,), 5: (3,), 6: (3,), 7: (3, 4), 8: (4,)}

# First stage at which each region carries data; before it the region is drawn as a pending frame.
REGION_STAGE: dict[str, int] = {"catalyst": 1, "sizing": 2, "waves": 4, "gate": 5, "response": 7, "project": 8}

# Phase colour of each region badge: the phase of the stage at which the region is first filled (Table 1.4).
# R7 (extensions) is outside the rule set, so it has no phase and is drawn grey.
_REGION_KEY = {"R1": "catalyst", "R2": "sizing", "R3": "waves", "R4": "gate", "R5": "response", "R6": "project"}
REGION_PHASE: dict[str, tuple[int, ...]] = {
    **{r: STAGE_PHASE[REGION_STAGE[k]] for r, k in _REGION_KEY.items()},
    "R7": (),
}


def t(key: str, lang: str) -> str:
    return S[key][lang]


def stage_name(i: int, lang: str) -> str:
    en, es, _ = STAGES[i - 1]
    return en if lang == "en" else es
