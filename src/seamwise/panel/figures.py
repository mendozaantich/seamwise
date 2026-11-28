# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Figures of the document (v1.7), drawn in the same visual language as the Epicenter Panel and,
where they show data, generated from the rule set through the same functions as the panel.

    seamwise figures --lang es --out figures/

Each function returns an SVG string."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from typing import Any

from .. import running_case as rc
from ..response import select_mode
from .build import counterexample_states, running_case_states
from .i18n import STAGES, stage_name
from .render import _gate, _waves, render_focus
from .svg import Canvas
from .theme import VIEW_H, VIEW_W, Theme

L = dict[str, str]


def _t(d: L, lang: str) -> str:
    return d[lang]


# --------------------------------------------------------------------------- drawing helpers
def box(
    c: Canvas,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    body: str = "",
    *,
    kind: str = "box",
    size: float = 14,
) -> None:
    p = c.p
    if kind == "accent":
        c.rect(x, y, w, h, fill=p.paper, stroke=p.accent, sw=2.2, rx=8)
        col = p.accent
    elif kind == "ink":
        c.rect(x, y, w, h, fill=p.ink, stroke=p.ink, rx=8)
        col = p.paper
    elif kind == "soft":
        c.rect(x, y, w, h, fill=p.panel, stroke=p.rule, sw=1.2, rx=8, dash="5 4")
        col = p.muted
    else:
        c.rect(x, y, w, h, fill=p.panel, stroke=p.ink, sw=1.4, rx=8)
        col = p.ink
    lines_t = len(title.split("\n"))
    ty = y + (h - (lines_t * size * 1.2 + (len(body) > 0) * 30)) / 2 + size
    for i, ln in enumerate(title.split("\n")):
        c.text(x + w / 2, ty + i * size * 1.2, ln, size=size, weight=700, anchor="middle", fill=col)
    if body:
        yy = ty + lines_t * size * 1.2 - 2
        from .svg import wrap

        for i, ln in enumerate(wrap(body, w - 18, 11.5)[:4]):
            c.text(x + w / 2, yy + i * 14, ln, size=11.5, anchor="middle", fill=p.paper if kind == "ink" else p.muted)


def decision(c: Canvas, cx: float, cy: float, w: float, h: float, text: str, size: float = 12.5) -> None:
    p = c.p
    c.path(
        f"M{cx},{cy - h / 2} L{cx + w / 2},{cy} L{cx},{cy + h / 2} L{cx - w / 2},{cy} Z",
        fill=p.paper,
        stroke=p.ink,
        sw=1.6,
    )
    lines = text.split("\n")
    for i, ln in enumerate(lines):
        c.text(cx, cy + 4 + (i - (len(lines) - 1) / 2) * size * 1.15, ln, size=size, weight=600, anchor="middle")


def arrow(
    c: Canvas,
    pts: Sequence[tuple[float, float]],
    label: str = "",
    *,
    accent: bool = False,
    dash: str | None = None,
    lx: float = 0,
    ly: float = 0,
) -> None:
    p = c.p
    d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    c.path(d, stroke=p.accent if accent else p.ink, sw=1.6, dash=dash, marker="arrowA" if accent else "arrow")
    if label:
        mx, my = (
            pts[len(pts) // 2 - 1] if len(pts) > 2 else ((pts[0][0] + pts[-1][0]) / 2, (pts[0][1] + pts[-1][1]) / 2)
        )
        c.text(mx + lx, my + ly, label, size=12, weight=700, anchor="middle", fill=p.accent if accent else p.ink)


def station(c: Canvas, x: float, y: float, n: int, *, filled: bool = True, r: float = 11) -> None:
    """A stage: numbered circle (ink fill for contrast) with a ring in its phase colour, split at stage 7."""
    from .i18n import STAGE_PHASE

    p = c.p
    c.phase_ring(x, y, r + 4.5, STAGE_PHASE[n], sw=2.6)
    c.circle(x, y, r, fill=p.ink if filled else p.paper, stroke=p.ink, sw=1.3)
    c.text(x, y + 4.5, str(n), size=12, weight=700, anchor="middle", fill=p.paper if filled else p.ink)


def _canvas(theme: Theme, w: float, h: float, title: str) -> Canvas:
    return Canvas(theme, w, h, title=title)


# --------------------------------------------------------------------------- reading routes
PARTS: tuple[tuple[str, str], ...] = (
    ("Executive\nsummary", "Resumen\nejecutivo"),
    ("Preamble\nIntroduction", "Preámbulo\nIntroducción"),
    ("Sec. 1\nArchitecture", "Secc. 1\nArquitectura"),
    ("Secs. 2–3\nMeasures", "Secc. 2–3\nMedición"),
    ("Secs. 4–5\nCollisions", "Secc. 4–5\nColisiones"),
    ("Secs. 6–9\nModes · Phase 4", "Secc. 6–9\nModos · Fase 4"),
    ("Sec. 10\nCase", "Secc. 10\nCaso"),
    ("Sec. 11\nRoles", "Secc. 11\nRoles"),
    ("Sec. 12\nData · AI", "Secc. 12\nDatos · IA"),
    ("Sec. 13\nValidation", "Secc. 13\nValidación"),
    ("Secs. 14–15\nContrib. · Concl.", "Secc. 14–15\nContrib. · Concl."),
    ("Annex A\nSOPs", "Anexo A\nSOP"),
    ("Annex B\nPanel", "Anexo B\nPanel"),
    ("Annex C\nFAQ", "Anexo C\nPreguntas"),
)
# 2 read closely · 1 skim · 0 skip (columns follow the stage-ordered structure of v1.5 and later)
ROUTES: tuple[tuple[str, str, str, tuple[int, ...]], ...] = (
    (
        "Practitioner who applies it",
        "Profesional que lo aplica",
        "10, B, then 2–3",
        (2, 1, 2, 2, 2, 2, 2, 2, 1, 1, 1, 2, 2, 1),
    ),
    ("Sponsor or executive", "Patrocinador o directivo", "Exec, C, 13", (2, 2, 1, 0, 1, 1, 2, 2, 2, 2, 1, 0, 1, 2)),
    (
        "Specialist (senior analyst)",
        "Especialista (analista sénior)",
        "3, 5, 9",
        (1, 2, 2, 2, 2, 2, 2, 2, 2, 2, 1, 1, 2, 0),
    ),
    (
        "Academic or expert reviewer",
        "Revisor académico o experto",
        "Pre, 13, 14",
        (2, 2, 1, 2, 2, 1, 2, 1, 1, 2, 2, 0, 1, 1),
    ),
    ("Self-learner", "Autodidacta", "C, 1, B", (2, 2, 2, 2, 2, 1, 2, 1, 0, 1, 1, 1, 2, 2)),
)


def reading_routes(theme: Theme) -> str:
    lang = theme.lang
    W, H = 1100, 470
    c = _canvas(theme, W, H, "Reading routes" if lang == "en" else "Rutas de lectura")
    p = c.p
    x0, x1, top = 262, 1056, 96
    step = (x1 - x0) / (len(PARTS) - 1)
    for j, part in enumerate(PARTS):
        x = x0 + j * step
        for k, ln in enumerate((part[0] if lang == "en" else part[1]).split("\n")):
            c.text(
                x,
                30 + k * 15,
                ln,
                size=11 if k else 11.5,
                weight=700 if k == 0 else 400,
                anchor="middle",
                fill=p.ink if k == 0 else p.muted,
            )
        c.line(x, 66, x, H - 70, stroke=p.rule, sw=0.8, dash="2 4")
    for i, (en, es, start, marks) in enumerate(ROUTES):
        y = top + i * 64
        c.text(20, y + 5, en if lang == "en" else es, size=13.5, weight=700)
        st_ = start.replace("Exec", "Exec." if lang == "en" else "Res.").replace("Pre", "Pre.")
        st_ = st_.replace("then", "then" if lang == "en" else "luego")
        st_ += {
            0: " · Light Mode" if lang == "en" else " · Modo Light",
            2: " · Deep Mode" if lang == "en" else " · Modo Deep",
        }.get(i, "")
        c.text(20, y + 23, ("start with: " if lang == "en" else "empezar por: ") + st_, size=11, fill=p.muted)
        xs = [x0 + j * step for j in range(len(PARTS))]
        for j in range(len(xs) - 1):
            a, b = marks[j], marks[j + 1]
            solid = a and b
            c.line(
                xs[j] + 10,
                y,
                xs[j + 1] - 10,
                y,
                stroke=p.ink if solid else p.rule,
                sw=3 if solid else 1.5,
                dash=None if solid else "3 4",
            )
        for x, m in zip(xs, marks, strict=False):
            if m == 2:
                c.circle(x, y, 10, fill=p.ink, stroke=p.ink)
            elif m == 1:
                c.circle(x, y, 10, fill=p.paper, stroke=p.ink, sw=2.2)
                c.path(f"M{x},{y - 10} A10,10 0 0 1 {x},{y + 10} Z", fill=p.ink)
            else:
                c.circle(x, y, 4, fill=p.rule)
    ly = H - 34
    items = ((2, "read closely", "leer con detalle"), (1, "skim", "lectura rápida"), (0, "optional", "opcional"))
    lx = 250
    for m, en, es in items:
        if m == 2:
            c.circle(lx, ly, 9, fill=p.ink)
        elif m == 1:
            c.circle(lx, ly, 9, fill=p.paper, stroke=p.ink, sw=2)
            c.path(f"M{lx},{ly - 9} A9,9 0 0 1 {lx},{ly + 9} Z", fill=p.ink)
        else:
            c.circle(lx, ly, 4, fill=p.rule)
        c.text(lx + 16, ly + 4.5, en if lang == "en" else es, size=12, fill=p.muted)
        lx += 190
    c.text(
        1080,
        ly + 4.5,
        "Glossary, Bibliography and Legal Notices: as needed"
        if lang == "en"
        else "Glosario, Bibliografía y Avisos legales: según se necesite",
        size=11.5,
        anchor="end",
        italic=True,
        fill=p.muted,
    )
    return c.svg()


# --------------------------------------------------------------------------- cycle
def cycle(theme: Theme) -> str:
    """Figure 2: Phase 1 monitors in a loop; only a met trigger rule or a declared event (2.3) opens Phase 2
    (recognition and provisional sizing, stage 2), which hands the case to Phase 3. Stage 7 is the
    transition between Phases 3 and 4, where the Light or Deep mode is chosen (Figure 12); the mode
    changes the depth of analysis, not the path, so it is a label rather than a decision diamond."""
    lang = theme.lang
    en = lang == "en"
    W, H = 1100, 430
    c = _canvas(theme, W, H, "Complete cycle" if en else "Ciclo completo")
    p = c.p
    y, h = 150, 104
    box(
        c,
        20,
        y,
        170,
        h,
        "Perception and\npreconception" if en else "Percepción y\npreconcepción",
        size=13.5,
    )
    decision(
        c,
        300,
        y + h / 2,
        176,
        124,
        "Trigger rule\nor declared\nevent? (2.3)" if en else "¿Regla de\nactivación o evento\ndeclarado? (2.3)",
        size=10.5,
    )
    box(
        c,
        430,
        y,
        190,
        h,
        "Recognition and\nprovisional sizing" if en else "Reconocimiento y\ndimensionamiento\nprovisional",
        size=13.5,
    )
    box(
        c,
        680,
        y,
        190,
        h,
        "Description,\ntreatment and\npropagation" if en else "Descripción,\ntratamiento y\npropagación",
        size=13.5,
        kind="ink",
    )
    box(
        c,
        910,
        y,
        170,
        h,
        "Results and\nprojection" if en else "Resultados y\nproyección",
        size=13.5,
        kind="ink",
    )
    arrow(c, [(190, y + h / 2), (220, y + h / 2)])
    arrow(c, [(380, y + h / 2), (430, y + h / 2)], "yes" if en else "sí", ly=-8)
    arrow(c, [(300, y + h / 2 + 58), (300, y + h + 40), (105, y + h + 40), (105, y + h)], "no", ly=-4, lx=16)
    c.text(
        205,
        y + h + 58,
        "monitoring loop" if en else "bucle de monitoreo",
        size=11.5,
        anchor="middle",
        italic=True,
        fill=p.muted,
    )
    arrow(c, [(620, y + h / 2), (680, y + h / 2)])
    arrow(c, [(870, y + h / 2), (910, y + h / 2)])
    box(
        c,
        840,
        348,
        240,
        62,
        "Historical database (Section 9)" if en else "Base de datos histórica (Sección 9)",
        kind="soft",
        size=13,
    )
    arrow(c, [(995, y + h), (995, 348)])
    arrow(c, [(855, 348), (855, y + h)], dash="6 4")
    c.text(849, 320, "query (Phase 3)" if en else "consulta (Fase 3)", size=11, weight=700, anchor="end", fill=p.ink)
    arrow(
        c,
        [(840, 379), (40, 379), (40, y + h)],
        "calibration and learning" if en else "calibración y aprendizaje",
        dash="6 4",
        ly=-8,
        lx=-420,
    )
    # hierarchy, top to bottom: phase strip (colour of the panel's stage track), panel stages, phase content
    c.text(
        20,
        38,
        "Phases and Epicenter Panel stages" if en else "Fases y etapas del Panel de epicentro",
        size=12,
        weight=700,
        fill=p.muted,
    )
    pos = {1: 105, 2: 525, 3: 700, 4: 745, 5: 790, 6: 835, 7: 890, 8: 995}
    spans = {1: (20, 190), 2: (430, 620), 3: (680, 890), 4: (890, 1080)}
    for ph, (a, b) in spans.items():
        c.rect(a + 1, 52, b - a - 2, 14, fill=p.phases[ph - 1], rx=2)
        c.text(a + 7, 62.5, f"{'PHASE' if en else 'FASE'} {ph}", size=9.5, weight=700, spacing=0.8, fill=p.paper)
    for n, x in pos.items():
        c.line(x, 66, x, 76, stroke=p.muted, sw=1)
        station(c, x, 88, n)
    c.text(
        1080,
        124,
        "⑦ transition: Light or Deep mode (Phase 3, Fig. 12) · response (Phase 4)"
        if en
        else "⑦ transición: modo Light o Deep (Fase 3, Fig. 12) · respuesta (Fase 4)",
        size=10,
        anchor="end",
        fill=p.muted,
    )
    return c.svg()


# --------------------------------------------------------------------------- sizing logic
def sizing_logic(theme: Theme) -> str:
    lang = theme.lang
    en = lang == "en"
    W, H = 1100, 560
    c = _canvas(theme, W, H, "Sizing logic" if en else "Lógica de dimensionamiento")
    p = c.p
    box(
        c,
        20,
        30,
        200,
        80,
        "Base bands" if en else "Bandas base",
        "five measures, 3.2–3.3" if en else "cinco medidas, 3.2–3.3",
    )
    box(
        c,
        270,
        30,
        200,
        80,
        "Composite = max" if en else "Compuesta = máx.",
        "worst-of rule, never sum" if en else "regla del peor caso, nunca sumar",
    )
    arrow(c, [(220, 70), (270, 70)])
    decision(c, 590, 70, 170, 100, "Composite\n≥ 3?" if en else "¿Compuesta\n≥ 3?")
    arrow(c, [(470, 70), (505, 70)])
    decision(c, 590, 230, 190, 110, "Driven by a\nPrimary measure?" if en else "¿La determina\nuna primaria?")
    arrow(c, [(590, 120), (590, 175)], "yes" if en else "sí", lx=20)
    box(
        c,
        360,
        300,
        170,
        76,
        "Defer 48 h" if en else "Diferir 48 h",
        "+0 until re-verified" if en else "+0 hasta reverificar",
        kind="soft",
        size=13,
    )
    arrow(c, [(495, 230), (445, 230), (445, 300)], "no", ly=-8, lx=10)
    # re-verification after 48 h goes back to the primary test (Table 3.11; SOP-04 step 3)
    arrow(c, [(530, 338), (590, 338), (590, 287)], dash="5 4")
    c.text(598, 330, "re-verify at 48 h" if en else "reverificar a las 48 h", size=11, weight=700)
    box(
        c,
        690,
        195,
        200,
        70,
        "Escalation step" if en else "Paso de escalación",
        "Table 3.10, by root cause" if en else "Tabla 3.10, según causa raíz",
    )
    arrow(
        c,
        [(685, 230), (690, 230)],
        "",
    )
    c.text(668, 222, "yes" if en else "sí", size=12, weight=700, anchor="middle")
    decision(c, 790, 350, 200, 110, "2+ Primary at\nB4 or higher?" if en else "¿2+ primarias\nen B4 o más?")
    arrow(c, [(790, 265), (790, 295)])
    box(c, 920, 315, 160, 70, "+1 convergence" if en else "+1 convergencia", "Table 3.11" if en else "Tabla 3.11")
    arrow(c, [(890, 350), (920, 350)], "yes" if en else "sí", ly=-8)
    # move up the scale (all paths join here)
    box(
        c,
        520,
        440,
        330,
        70,
        "Move up whole categories, cap at B5" if en else "Subir categorías enteras, tope B5",
        "+1 = one category higher, not addition (3.5)" if en else "+1 = una categoría más alta, no una suma (3.5)",
        kind="ink",
        size=13,
    )
    arrow(c, [(790, 405), (790, 440)], "no", lx=18)
    arrow(c, [(1000, 385), (1000, 475), (850, 475)])
    arrow(c, [(445, 376), (445, 469)])  # joins the line to the floor, not the move-up box
    arrow(c, [(590, 20), (590, 12), (245, 12), (245, 427)])
    c.text(600, 18, "no: effective = composite" if en else "no: efectiva = compuesta", size=12, weight=700)
    decision(c, 245, 475, 210, 96, "Criticality\nfloor? (3.5)" if en else "¿Piso de\ncriticidad? (3.5)")
    arrow(c, [(520, 475), (350, 475)])
    box(
        c,
        20,
        296,
        190,
        94,
        "Effective band" if en else "Banda efectiva",
        "≥ 4 if critical, Deep mandatory; safety harm = 5"
        if en
        else "≥ 4 si es crítico, Deep obligatorio; daño a la seguridad = 5",
        kind="accent",
        size=13,
    )
    arrow(c, [(140, 475), (110, 475), (110, 390)])
    c.text(
        20,
        H - 12,
        ("Every path passes the criticality floor. Record base band, each step and the effective band separately.")
        if en
        else (
            "Todos los caminos pasan por el piso de criticidad. Registrar por separado "
            "la banda base, cada paso y la banda efectiva."
        ),
        size=11.5,
        italic=True,
        fill=p.muted,
    )
    return c.svg()


# --------------------------------------------------------------------------- collision gate
def gate_logic(theme: Theme) -> str:
    lang = theme.lang
    en = lang == "en"
    W, H = 1100, 380
    c = _canvas(theme, W, H, "Collision gate" if en else "Compuerta de colisión")
    p = c.p
    crit = (
        (
            "1 Temporal",
            "1 Temporal",
            "both active at the same time, inside the window",
            "ambas activas a la vez, dentro de la ventana",
        ),
        (
            "2 Spatial",
            "2 Espacial",
            "direct or adjacent zones share work",
            "zonas directas o adyacentes comparten trabajo",
        ),
        (
            "3 Magnitude",
            "3 Magnitud",
            "base bands, both waves: Primary ≥ 3 or Secondary ≥ 4",
            "bandas base, ambas ondas: primaria ≥ 3 o secundaria ≥ 4",
        ),
        (
            "4 Interaction",
            "4 Interacción",
            "shared resource, decision, interface or hand-off",
            "recurso, decisión, interfaz o traspaso compartido",
        ),
    )
    exits = (
        ("No collision", "Sin colisión"),
        ("Watch if peripheral only;\nelse no collision", "Vigilar si solo periférica;\nsi no, sin colisión"),
        ("No collision", "Sin colisión"),
        ("Co-occurrence (log)", "Coocurrencia (registrar)"),
    )
    xs = [110 + i * 205 for i in range(4)]
    y = 110
    c.text(20, 40, "Two live waves" if en else "Dos ondas activas", size=14, weight=700)
    arrow(c, [(20, y), (xs[0] - 34, y)])
    for i, (x, cr, ex) in enumerate(zip(xs, crit, exits, strict=False)):
        c.lamp(x, y, 30, True)
        c.text(x, y - 46, cr[0] if en else cr[1], size=14, weight=800, anchor="middle")
        c.para(x - 95, y + 52, cr[2] if en else cr[3], 190, size=11.5, fill=p.muted, max_lines=3)
        nxt = xs[i + 1] - 34 if i < 3 else 900
        arrow(c, [(x + 30, y), (nxt, y)], "met" if en else "se cumple", ly=-8)
        arrow(c, [(x, y + 100), (x, 255)], "not met" if en else "no", lx=34, ly=4)
        for k, ln in enumerate((ex[0] if en else ex[1]).split("\n")):
            c.text(x, 280 + k * 15, ln, size=12.5, weight=700, anchor="middle")
    # collision: the interference is typed (5.3); only a constructive one opens the hybrid (5.4)
    dx, dy = 955, y
    c.text(dx, 50, "Collision" if en else "Colisión", size=15, weight=800, anchor="middle", fill=p.accent)
    decision(c, dx, dy, 110, 90, "Constructive?\n(5.3)" if en else "¿Constructiva?\n(5.3)", size=12.5)
    arrow(c, [(dx, dy + 45), (dx, 195)], "yes" if en else "sí", lx=14)
    box(c, 880, 195, 150, 50, "Open the hybrid (5.4)" if en else "Abrir el híbrido (5.4)", kind="accent", size=13.5)
    arrow(c, [(dx + 55, dy), (1062, dy), (1062, 302), (1030, 302)], "no", lx=8, ly=-6)
    box(
        c,
        880,
        268,
        150,
        68,
        "Destructive" if en else "Destructiva",
        "log as mitigating (4.1)" if en else "registrar como mitigadora (4.1)",
        kind="soft",
        size=12,
    )
    c.text(
        170,
        40,
        "observation window set and recorded (SOP-06, step 1)"
        if en
        else "ventana de observación fijada y registrada (SOP-06, paso 1)",
        size=11,
        italic=True,
        fill=p.muted,
    )
    c.text(
        20,
        H - 12,
        (
            "Criteria run in this order, so the cheap tests 1–3 filter pairs before the judgment of "
            "criterion 4. Three or more waves in one zone: one cluster record (5.3)."
        )
        if en
        else (
            "Los criterios se aplican en este orden: las pruebas 1–3, más "
            "sencillas, filtran los pares antes del juicio del criterio 4. Tres o más ondas "
            "en una zona: un registro de clúster (5.3)."
        ),
        size=11.5,
        italic=True,
        fill=p.muted,
    )
    return c.svg()


# --------------------------------------------------------------------------- hybrid flow
def hybrid_flow(theme: Theme) -> str:
    lang = theme.lang
    en = lang == "en"
    W, H = 1100, 330
    c = _canvas(theme, W, H, "Hybrid record" if en else "Registro híbrido")
    p = c.p
    steps = (
        (
            "Collision",
            "Colisión",
            "four criteria (5.2), constructive (5.3)",
            "cuatro criterios (5.2), constructiva (5.3)",
            "A × B",
        ),
        (
            "New record",
            "Registro nuevo",
            "parents unchanged",
            "los de origen no cambian",
            "C opened" if en else "se abre C",
        ),
        (
            "Reclassify\nroot cause",
            "Reclasificar\ncausa raíz",
            "What absence or design would have prevented it? (Table 5.3)",
            "¿Qué ausencia o diseño lo habría prevenido? (Tabla 5.3)",
            "Process" if en else "De proceso",
        ),
        (
            "Named owner",
            "Responsable",
            "at once, same day",
            "de inmediato, el mismo día",
            "planning supervisor (interim)" if en else "supervisor de planificación (interino)",
        ),
        (
            "Independent\nsizing",
            "Dimensionamiento\nindependiente",
            "Section 3 rules",
            "reglas de la Sección 3",
            "effective B5" if en else "efectiva B5",
        ),
        (
            "Mode and\nresponse",
            "Modo y\nrespuesta",
            "Sections 6 and 4.2",
            "Secciones 6 y 4.2",
            "Deep · response tier 2 < 5" if en else "Deep · respuesta nivel 2 < 5",
        ),
    )
    w, gap, y = 160, 22, 60
    for i, (te, ts, be, bs, case) in enumerate(steps):
        x = 20 + i * (w + gap)
        box(c, x, y, w, 120, te if en else ts, be if en else bs, kind="accent" if i in (0, 2) else "box", size=13.5)
        if i < len(steps) - 1:
            arrow(c, [(x + w, y + 60), (x + w + gap, y + 60)])
        c.line(x + w / 2, y + 120, x + w / 2, y + 150, stroke=p.rule, sw=1, dash="2 3")
        c.rect(x + 6, y + 150, w - 12, 40, fill=p.paper, stroke=p.rule, rx=6)
        c.para(x + w / 2, y + 162, case, w - 20, size=11.5, max_lines=3, lh=1.15, anchor="middle", weight=700)
    c.text(20, 32, "Running case" if en else "Caso guía", size=12, weight=700, fill=p.muted)
    c.text(
        20,
        H - 30,
        (
            "Neither parent's fix closes C: the hybrid is a problem in its own right, with its own owner, "
            "root cause and band."
        )
        if en
        else (
            "La solución de ninguno de los problemas de origen cierra C: el "
            "híbrido es un problema propio, con responsable, causa raíz y "
            "banda propios."
        ),
        size=12,
        italic=True,
        fill=p.muted,
    )
    return c.svg()


# --------------------------------------------------------------------------- mode logic
def mode_logic(theme: Theme) -> str:
    lang = theme.lang
    en = lang == "en"
    W, H = 1100, 330
    c = _canvas(theme, W, H, "Mode trigger" if en else "Activación del modo")
    p = c.p
    wa, wb = rc.waves()
    from ..collision import Interference, assess_pair
    from ..hybrid import PreventionAnswer, open_hybrid

    hyb = open_hybrid(
        "C",
        assess_pair(wa, wb, rc.WINDOW),
        Interference.CONSTRUCTIVE,
        "x",
        PreventionAnswer.NO_OWNER_HANDOFF_SEQUENCING_OR_RULE,
        rc.C,
    )
    s = hyb.sizing
    _mode, reasons = select_mode(s, collision_detected=True)
    conds = (
        ("Effective band ≥ 4", "Banda efectiva ≥ 4", any(r.startswith("effective") for r in reasons)),
        (
            "Reach or Reversibility\nbase band ≥ 4",
            "Alcance o Reversibilidad\nbase ≥ 4",
            any(r.startswith(("Reach", "Reversibility")) for r in reasons),
        ),
        ("Criticality flag", "Marca de criticidad", any(r.startswith("criticality") for r in reasons)),
        ("Collision detected", "Colisión detectada", any(r.startswith("collision") for r in reasons)),
    )
    c.text(
        20,
        36,
        (
            "Automatic trigger · shown for hybrid C of the running case"
            if en
            else "Activación automática · mostrada para el híbrido C del caso guía"
        ),
        size=13,
        weight=700,
        fill=p.muted,
    )
    for i, (te, ts, state) in enumerate(conds):
        y = 78 + i * 56
        c.lamp(50, y, 18, state)
        for k, ln in enumerate((te if en else ts).split("\n")):
            c.text(80, y + 5 + (k - (len((te if en else ts).split(chr(10))) - 1) / 2) * 15, ln, size=13.5, weight=600)
        arrow(c, [(268, y), (420, 160)], dash=None if state else "3 4")
    decision(c, 480, 160, 120, 100, "any\nlit?" if en else "¿alguna\nencendida?")
    box(
        c,
        600,
        80,
        170,
        70,
        "Deep Mode" if en else "Modo Deep",
        "full matrices (7.2)" if en else "matrices completas (7.2)",
        kind="ink",
        size=14,
    )
    box(
        c,
        600,
        190,
        170,
        70,
        "Light Mode" if en else "Modo Light",
        "traffic lights (7.1)" if en else "semáforos (7.1)",
        size=14,
    )
    arrow(c, [(540, 150), (600, 115)], "yes" if en else "sí", ly=-6)
    arrow(c, [(540, 170), (600, 225)], "no", ly=14)
    box(
        c,
        830,
        120,
        250,
        100,
        "Manual override" if en else "Anulación manual",
        "logged; sponsor approves; reviewed at closure; never below the criticality floor"
        if en
        else "registrada; la aprueba el patrocinador; se revisa al cierre; nunca por debajo del piso de criticidad",
        kind="soft",
        size=13.5,
    )
    arrow(c, [(770, 115), (830, 150)], dash="5 4")
    arrow(c, [(770, 225), (830, 190)], dash="5 4")
    c.text(
        20,
        H - 14,
        (
            "Deep Mode is not the default: the counter-signal of the Preamble still applies."
            if en
            else "El Modo Deep no es el predeterminado: la contraseñal del Preámbulo sigue vigente."
        ),
        size=11.5,
        italic=True,
        fill=p.muted,
    )
    return c.svg()


# --------------------------------------------------------------------------- history strip
def _inner(svg: str, prefix: str) -> str:
    body = re.sub(r"^<svg[^>]*>", "", svg.strip())
    body = re.sub(r"</svg>\s*$", "", body)
    body = re.sub(r"<title>.*?</title>(<desc>.*?</desc>)?", "", body, count=1)
    for ident in ("hatch", "lens", "arrowA", "arrow"):
        body = body.replace(f'id="{ident}"', f'id="{prefix}{ident}"').replace(
            f"url(#{ident})", f"url(#{prefix}{ident})"
        )
    return body


def history(theme: Theme) -> str:
    lang = theme.lang
    en = lang == "en"
    states = running_case_states(lang)
    cols, rows = 4, 2
    tw, th = 255, 197
    W, H = 1100, 40 + rows * (th + 64)
    c = _canvas(theme, W, H, "Panel history" if en else "Histórico de paneles")
    p = c.p
    c.text(
        20,
        26,
        (
            "Eight snapshots of the same instrument in focus view: each enlarges the region of its stage; "
            "each carries the digest of the one before"
            if en
            else "Ocho instantáneas del mismo instrumento en vista de foco: cada una amplía la región de su etapa "
            "y lleva la huella de la anterior"
        ),
        size=13,
        weight=700,
        fill=p.muted,
    )
    for i, st in enumerate(states):
        r, k = divmod(i, cols)
        x = 20 + k * (tw + 20)
        y = 44 + r * (th + 64)
        # focus view: the region worked at this stage is enlarged, the others shrink to a line (Annex B.1);
        # same snapshot and same digest as the archive sheet
        inner = _inner(render_focus(st, theme), f"h{i}")
        c.add(f'<svg x="{x}" y="{y}" width="{tw}" height="{th}" viewBox="0 0 {VIEW_W} {VIEW_H}">{inner}</svg>')
        c.rect(x, y, tw, th, stroke=p.accent if i == len(states) - 1 else p.rule, sw=1.5)
        c.text(x, y + th + 18, f"{st.stage} · {stage_name(st.stage, lang)}", size=13, weight=700)
        c.text(x, y + th + 35, f"{st.digest[:10]} ← {st.prev_digest[:10]}", size=11, fill=p.muted)
        if k < cols - 1:
            arrow(c, [(x + tw + 2, y + th / 2), (x + tw + 18, y + th / 2)])
    return c.svg()


# --------------------------------------------------------------------------- counterexamples
def counterexamples(theme: Theme) -> str:
    lang = theme.lang
    en = lang == "en"
    sts = counterexample_states(lang)
    W, H = 1100, 3 * 222 + 20
    c = _canvas(theme, W, H, "Counterexamples" if en else "Contraejemplos")
    p = c.p
    heads = {
        "D": (
            "D · correct “no”: same office, no shared dependency",
            "D · «no» correcto: misma oficina, sin dependencia compartida",
        ),
        "E": (
            "E · miss: B’s map omits the contract-labor pool",
            "E · omisión: el mapa de B omite la bolsa de personal contratado",
        ),
        "E*": (
            "E corrected: dependency recorded, collision flagged",
            "E corregido: dependencia registrada, colisión señalada",
        ),
    }
    for i, key in enumerate(("D", "E", "E*")):
        y = 10 + i * 222
        st = sts[key]
        c.text(
            30,
            y + 18,
            heads[key][0] if en else heads[key][1],
            size=14,
            weight=800,
            fill=p.accent if key == "E" else p.ink,
        )
        _waves(c, st, 30, y + 26, 510, 190)
        _gate(c, st, 552, y + 26, 518, 190)
    return c.svg()


# --------------------------------------------------------------------------- SOP map
SOP_MAP: tuple[tuple[str, float, str, bool], ...] = (
    # (sop, column 0..9, accountable lane, analyst responsible)
    ("SOP-11", 0, "sponsor", True),
    ("SOP-01", 1, "owner", True),
    ("SOP-02", 2, "owner", True),
    ("SOP-03", 3, "reviewer", True),
    ("SOP-04", 3, "owner", True),
    ("SOP-05", 3, "sponsor", True),
    ("SOP-07", 4, "owner", True),
    ("SOP-06", 5.5, "sponsor", True),
    ("SOP-08", 6.62, "sponsor", True),
    ("SOP-09", 7.38, "sponsor", False),
    ("SOP-10", 8, "steward", False),
    ("SOP-12", 9, "sponsor", True),
    ("SOP-13", 10, "sponsor", False),  # cross-cutting: governed AI (Section 12.3)
    ("SOP-14", 11, "sponsor", False),  # cross-cutting: AI learning cycle (Section 12.5)
    ("SOP-15", 12, "sponsor", False),  # cross-cutting: shared learning repositories (Section 12.6)
)
LANES = (
    ("analyst", "Analyst", "Analista"),
    ("owner", "Unit owner", "Responsable de unidad"),
    ("reviewer", "Independent reviewer", "Revisor independiente"),
    ("sponsor", "Sponsor", "Patrocinador"),
    ("steward", "Data steward", "Custodio de datos"),
)


def sop_map(theme: Theme) -> str:
    lang = theme.lang
    en = lang == "en"
    W, H = 1270, 462
    c = _canvas(theme, W, H, "SOP map" if en else "Mapa de SOP")
    p = c.p
    cols = (
        ["Before" if en else "Antes"]
        + [f"{i}" for i in range(1, 9)]
        + ["Pilot" if en else "Piloto", "Governance" if en else "Gobernanza"]
    )
    x0, cw, y0, lh = 180, 81, 86, 64
    for j, head in enumerate(cols):
        x = x0 + j * cw + (1.5 * cw if j == 10 else cw / 2)  # the governance column spans three chip slots
        if 1 <= j <= 8:
            station(c, x, 32, j, filled=True)
            c.text(x, 58, STAGES[j - 1][0 if en else 1], size=10, anchor="middle", fill=p.muted)
        else:
            c.text(x, 37, head, size=12.5, weight=700, anchor="middle")
    # phase strip: Before (change approval) and stage 1 are Phase 1; stage 7 is split between Phases 3 and 4
    for ph, (a, b) in {1: (0, 2), 2: (2, 3), 3: (3, 7.5), 4: (7.5, 9)}.items():
        xa, xb = x0 + a * cw + 2, x0 + b * cw - 2
        c.rect(xa, 66, xb - xa, 12, fill=p.phases[ph - 1], rx=2)
        c.text(xa + 6, 75.5, f"{'PHASE' if en else 'FASE'} {ph}", size=9, weight=700, spacing=0.8, fill=p.paper)
    for i, (_key, en_l, es_l) in enumerate(LANES):
        y = y0 + i * lh
        c.rect(20, y, W - 40, lh - 6, fill=p.panel if i % 2 == 0 else p.paper, stroke=p.rule, rx=6)
        c.text(32, y + lh / 2 + 2, en_l if en else es_l, size=13, weight=700)
    lane_keys = [k for k, *_ in LANES]
    for _sop, col, lane, analyst_r in SOP_MAP:  # responsibility lines first, under the chips
        if analyst_r:
            ax = x0 + col * cw + cw / 2
            y = y0 + lane_keys.index(lane) * lh + 12
            c.line(ax, y0 + lh / 2 + 10, ax, y + 4, stroke=p.ink, sw=1, dash="2 3")
            c.circle(ax, y0 + lh / 2 + 2, 7, fill=p.paper, stroke=p.ink, sw=1.4)
            c.text(ax, y0 + lh / 2 + 6, "R", size=9.5, weight=800, anchor="middle")
    for sop, col, lane, _r in SOP_MAP:
        bx = x0 + col * cw + 12
        y = y0 + lane_keys.index(lane) * lh + 8
        c.rect(bx, y + 4, cw - 24, 34, fill=p.ink, rx=6)
        c.text(bx + (cw - 24) / 2, y + 26, sop, size=12.5, weight=700, anchor="middle", fill=p.paper)
    lines = (
        (
            "Dark chip = accountable (A) role for the procedure; R on the Analyst lane = analyst responsible.",
            "Columns are the panel stages; the colour strip, the phase. SOP-13 to SOP-15 are run by the "
            "governance and security officer.",
        )
        if en
        else (
            "Ficha oscura = rol que rinde cuentas (A) del procedimiento; R en el carril del analista = "
            "analista responsable.",
            "Las columnas son las etapas del panel; la franja de color, la fase. Los SOP-13 a SOP-15 los "
            "ejecuta el responsable de gobernanza y seguridad.",
        )
    )
    for k, line in enumerate(lines):
        c.text(20, H - 30 + 17 * k, line, size=11.5, italic=True, fill=p.muted)
    return c.svg()


# --------------------------------------------------------------------------- architecture (Annex B)
def architecture(theme: Theme) -> str:
    lang = theme.lang
    en = lang == "en"
    W, H = 1100, 420
    c = _canvas(theme, W, H, "Panel architecture" if en else "Arquitectura del panel")
    p = c.p
    c.rect(14, 44, 640, 200, stroke=p.ink, sw=1.6, rx=10)
    c.text(
        28,
        66,
        "LOCKED BY THE RULE SET" if en else "BLOQUEADO POR EL CONJUNTO DE REGLAS",
        size=12,
        weight=800,
        spacing=0.8,
    )
    c.rect(668, 44, 418, 200, stroke=p.muted, sw=1.4, rx=10, dash="6 4")
    c.text(682, 66, "CONFIGURABLE", size=12, weight=800, spacing=0.8, fill=p.muted)
    box(
        c,
        30,
        90,
        180,
        120,
        "Rule set" if en else "Conjunto de reglas",
        "name and fingerprint printed on every sheet" if en else "nombre y huella impresos en cada hoja",
        kind="ink",
        size=14,
    )
    box(
        c,
        250,
        90,
        180,
        120,
        "Engine" if en else "Motor",
        "sizing, gate, hybrid, mode, congruence" if en else "dimensionamiento, compuerta, híbrido, modo, congruencia",
        size=14,
    )
    box(
        c,
        470,
        90,
        170,
        120,
        "Panel data" if en else "Datos del panel",
        "copied from results; digest" if en else "copiados de los resultados; huella",
        size=14,
    )
    box(
        c,
        690,
        90,
        180,
        120,
        "Renderer" if en else "Renderizador",
        "language, paper, colours, monochrome" if en else "idioma, papel, colores, monocromo",
        kind="soft",
        size=14,
    )
    box(
        c,
        900,
        90,
        170,
        120,
        "Sheet" if en else "Hoja",
        "screen, SVG, print" if en else "pantalla, SVG, impresión",
        kind="accent",
        size=14,
    )
    arrow(c, [(210, 150), (250, 150)])
    arrow(c, [(430, 150), (470, 150)])
    arrow(c, [(640, 150), (690, 150)])
    arrow(c, [(870, 150), (900, 150)])
    box(
        c,
        790,
        290,
        296,
        90,
        "Archive" if en else "Archivo",
        "panels.jsonl + SVG; each snapshot chains the previous digest"
        if en
        else "panels.jsonl + SVG; cada instantánea encadena la huella anterior",
        size=14,
    )
    arrow(c, [(985, 210), (985, 290)])
    box(
        c,
        30,
        290,
        380,
        90,
        "Extensions" if en else "Extensiones",
        "KPIs, projections, similar cases: read-only copy in; output only to region R7, sanitized"
        if en
        else "KPI, proyecciones, casos similares: entra una copia de solo lectura; sale solo a la región R7, saneada",
        kind="soft",
        size=14,
    )
    arrow(c, [(555, 210), (555, 250), (220, 250), (220, 290)], dash="5 4")
    arrow(c, [(410, 320), (700, 320), (700, 210)], dash="5 4")
    c.text(
        20,
        26,
        ("What can change the drawing, and what cannot" if en else "Qué puede cambiar el dibujo y qué no"),
        size=14,
        weight=800,
    )
    c.text(
        20,
        H - 12,
        (
            "Extensions add readings; they never change a band, a criterion or a verdict."
            if en
            else "Las extensiones añaden lecturas; nunca cambian una banda, un criterio ni un veredicto."
        ),
        size=11.5,
        italic=True,
        fill=p.muted,
    )
    return c.svg()


FIGURES: dict[str, Callable[[Theme], str]] = {
    "routes": reading_routes,
    "cycle": cycle,
    "sizing_logic": sizing_logic,
    "gate": gate_logic,
    "hybrid": hybrid_flow,
    "mode": mode_logic,
    "history": history,
    "counterexamples": counterexamples,
    "sop_map": sop_map,
    "architecture": architecture,
}


# --------------------------------------------------------------------------- kanban (Section 11.4)
def kanban(theme: Theme) -> str:
    """Kanban board of the running case (Section 11.4), in two rows of four stages so it stays legible
    at text width: stages 1-4 above, 5-8 below; the phase strip runs over each row."""
    from .board import STAGE_SOP, running_case_board
    from .svg import wrap

    lang = theme.lang
    en = lang == "en"
    cards = running_case_board(lang)
    W = 660
    c = _canvas(theme, W, 1000, "Kanban board" if en else "Tablero Kanban")
    p = c.p
    gap, x0 = 6, 16
    cw = (W - 2 * x0 - 3 * gap) / 4
    hw = cw - 12
    ph_word = "PHASE" if en else "FASE"

    def card_lines(cd: Any) -> Any:
        title = wrap(cd.title, hw - 16, 10.5)
        lines = []
        if cd.parents:
            lines.append(("t", ("parents " if en else "origen ") + cd.parents.replace("+", " + "), 9.5, p.accent))
        lines.append(("rule", "", 0, ""))
        lines.append(("t", "Direct" if en else "Directos", 8.5, p.muted))
        for role, who in (("R", cd.responsible), ("A", cd.accountable)):
            for k, ln in enumerate(wrap(f"{role}: {who}", hw - 16, 9)):
                lines.append(("t", ln if k == 0 else "   " + ln, 9, p.ink))
        lines.append(("t", "Indirect" if en else "Indirectos", 8.5, p.muted))
        for role, who in (("C", cd.consulted), ("I", cd.informed)):
            if who:
                for k, ln in enumerate(wrap(f"{role}: {who}", hw - 16, 9)):
                    lines.append(("t", ln if k == 0 else "   " + ln, 9, p.muted))
        return title, lines, 40 + 13 * len(title) + 12 * len(lines) + 6

    pos: dict[str, tuple[float, float]] = {}
    y_row = 10.0
    for row, stages in enumerate(((1, 2, 3, 4), (5, 6, 7, 8))):
        xs = {st: x0 + i * (cw + gap) for i, st in enumerate(stages)}
        # phase strip for this row (stage 7 split between Phases 3 and 4)
        if row == 0:
            spans = {1: (xs[1], xs[1] + cw), 2: (xs[2], xs[2] + cw), 3: (xs[3], xs[4] + cw)}
        else:
            spans = {3: (xs[5], xs[7] + cw / 2), 4: (xs[7] + cw / 2, xs[8] + cw)}
        for ph, (a, b) in spans.items():
            c.rect(a, y_row, b - a - 1, 14, fill=p.phases[ph - 1], rx=2)
            c.text(a + 7, y_row + 11, f"{ph_word} {ph}", size=9, weight=700, spacing=0.8, fill=p.paper)
        top = y_row + 20
        col_at = len(c.parts)
        heads = {}
        for st, x in xs.items():
            station(c, x + 18, top + 20, st)
            nm = wrap(stage_name(st, lang), cw - 44, 11.5)[:2]
            for k, ln in enumerate(nm):
                c.text(x + 34, top + 18 + k * 13 - (6 if len(nm) == 2 else 0) + 4, ln, size=11.5, weight=700)
            sop, pe, ps = STAGE_SOP[st]
            c.line(x + 8, top + 42, x + cw - 8, top + 42, stroke=p.rule)
            c.text(x + 8, top + 56, ("Exit · " if en else "Salida · ") + sop, size=9.5, weight=700, fill=p.muted)
            ex = wrap(pe if en else ps, cw - 16, 9.5)
            for k, ln in enumerate(ex):
                c.text(x + 8, top + 69 + k * 12, ln, size=9.5, fill=p.muted, italic=True)
            heads[st] = top + 69 + 12 * len(ex) + 8
        card_top = max(heads.values())
        slot = dict.fromkeys(stages, card_top)
        for cd in (cd for cd in cards if cd.stage in stages):
            x = xs[cd.stage] + 6
            y = slot[cd.stage]
            title, lines, hgt = card_lines(cd)
            stroke = p.accent if cd.hybrid else p.ink
            c.rect(x, y, hw, hgt, fill=p.paper, stroke=stroke, sw=2 if cd.hybrid else 1.2, rx=6)
            if cd.hybrid:
                c.diamond(x + 14, y + 16, 7, fill=p.accent, stroke=p.accent)
            c.text(x + (28 if cd.hybrid else 10), y + 21, cd.record, size=15, weight=800, fill=stroke)
            c.band_cell(x + hw - 34, y + 8, 26, 18, cd.effective_band, filled=True, label=f"B{cd.effective_band}")
            yy = y + 42
            for ln in title:
                c.text(x + 10, yy, ln, size=10.5, weight=600)
                yy += 13
            yy += 2
            for kind, txt, size, col in lines:
                if kind == "rule":
                    c.line(x + 8, yy - 1, x + hw - 8, yy - 1, stroke=p.rule)
                    yy += 12
                    continue
                c.text(x + 10, yy + 4, txt, size=size, weight=700 if size == 8.5 else 400, fill=col)
                yy += 12
            pos[cd.record] = (x, y)
            slot[cd.stage] = y + hgt + 10
        bottom = max(max(slot.values()), card_top + 40) + 6
        bg = Canvas(theme, W, 1000)
        for x in xs.values():
            bg.rect(x, top, cw, bottom - top, fill=p.panel, stroke=p.rule, rx=6)
        c.parts[col_at:col_at] = bg.parts
        y_row = bottom + 14
    # link the hybrid card to its parents
    for cd in cards:
        if cd.hybrid and cd.parents:
            hx, hy = pos[cd.record]
            for par in cd.parents.split("+"):
                px, py = pos[par]
                c.path(f"M{px + hw:.1f},{py + 30:.1f} L{hx:.1f},{hy + 30:.1f}", stroke=p.accent, sw=1.2, dash="4 3")
    notes = (
        [
            "WIP limit (illustrative) on the Phase 3 columns: Deep Mode cases per analyst "
            "(KPI framework overhead, Table 8.1).",
            "Cards move only when the column's exit rule is met; the board shows decisions, it does not make them.",
        ]
        if en
        else [
            "Límite WIP (ilustrativo) en las columnas de la Fase 3: casos en Modo Deep por analista "
            "(KPI carga del marco, Tabla 8.1).",
            "Las tarjetas solo avanzan cuando se cumple la regla de salida de la columna; "
            "el tablero muestra decisiones, no las toma.",
        ]
    )
    yy = y_row
    for k, note in enumerate(notes):
        for ln in wrap(note, W - 2 * x0, 10):
            c.text(x0, yy, ln, size=10, italic=k == 1, fill=p.muted)
            yy += 13
        yy += 3
    c.h = yy + 4
    return c.svg()


FIGURES["kanban"] = kanban


# --------------------------------------------------------------------------- dimension map (Section 3.2)
def dimension_map(theme: Theme) -> str:
    """Depth (Impact) against breadth (Reach) on the ordinal 5 x 5 grid, for the running case.

    Position only: a band is a category, so no area, bubble size or product is drawn. Cell tone follows the
    worst-of rule (the higher of the two bands). Reversibility, Time and Cost are shown beside the plane
    (permanence solid, Secondary hatched), as in the panel's encodings. Stage-2 ranges are dashed boxes."""
    from .build import running_case_states
    from .svg import wrap

    lang = theme.lang
    en = lang == "en"
    W, H = 1100, 560
    c = _canvas(theme, W, H, "Dimension map" if en else "Mapa dimensional")
    p = c.p
    states = running_case_states(lang)
    g6 = {g.problem_id: g for g in states[5].gauges}
    rec = {r.problem_id: r for r in states[1].recognition}
    x0, y0, cs = 110, 60, 76  # grid origin (top-left) and cell size; Reach = x, Impact = y (B5 on top)

    def cx(b: float) -> float:
        return x0 + (b - 0.5) * cs

    def cy(b: float) -> float:
        return y0 + (5.5 - b) * cs

    for i in range(1, 6):
        for a in range(1, 6):
            c.rect(x0 + (a - 1) * cs, y0 + (5 - i) * cs, cs, cs, fill=p.bands[max(i, a) - 1], opacity=0.32)
            c.rect(x0 + (a - 1) * cs, y0 + (5 - i) * cs, cs, cs, stroke=p.rule, sw=0.8)
    # convergence zone in this plane: Impact and Reach both at B4 or higher (Table 3.11)
    c.rect(x0 + 3 * cs, y0, 2 * cs, 2 * cs, stroke=p.accent, sw=2, dash="6 4")
    c.text(
        x0 + 5 * cs - 6,
        y0 - 8,
        "primary convergence (Table 3.11)" if en else "convergencia primaria (Tabla 3.11)",
        size=10.5,
        weight=700,
        anchor="end",
        fill=p.accent,
    )
    for b in range(1, 6):
        c.text(x0 - 12, cy(b) + 4, f"B{b}", size=12, weight=700, anchor="end")
        c.text(cx(b), y0 + 5 * cs + 18, f"B{b}", size=12, weight=700, anchor="middle")
    c.text(
        x0 + 2.5 * cs,
        y0 + 5 * cs + 40,
        "Reach (breadth) →" if en else "Alcance (extensión) →",
        size=13,
        weight=700,
        anchor="middle",
    )
    c.add(
        f'<text x="{x0 - 52}" y="{y0 + 2.5 * cs}" font-size="13" font-weight="700" fill="{p.ink}" '
        f'text-anchor="middle" transform="rotate(-90 {x0 - 52} {y0 + 2.5 * cs})">'
        f"{'Impact (depth) →' if en else 'Impacto (profundidad) →'}</text>"
    )
    corner = (
        (1, 5, "deep and local" if en else "profundo y local", "start"),
        (5, 1, "broad and shallow" if en else "amplio y superficial", "end"),
        (1, 1, "contained" if en else "contenido", "start"),
    )
    for a, i, s, anc in corner:
        xx = x0 + (a - 1) * cs + (6 if anc == "start" else cs - 6)
        c.text(xx, y0 + (5 - i) * cs + 15, s, size=10, italic=True, anchor=anc, fill=p.muted)
    # stage-2 provisional ranges (min..max) as dashed boxes
    for pid, r in rec.items():
        ia, ib = r.ranges["impact"][0], r.ranges["impact"][2]
        ra, rb = r.ranges["reach"][0], r.ranges["reach"][2]
        off = -4 if pid == "A" else 4
        c.rect(
            x0 + (ra - 1) * cs + 6 + off,
            y0 + (5 - ib) * cs + 6 + off,
            (rb - ra + 1) * cs - 12,
            (ib - ia + 1) * cs - 12,
            stroke=p.muted,
            sw=1.2,
            dash="3 3",
        )
        lx_ = x0 + (ra - 1) * cs + 10 + off if pid == "A" else x0 + rb * cs - 10 + off
        c.text(
            lx_,
            y0 + (5 - ia) * cs + cs - 12 + off,
            f"{pid} · {'stage 2' if en else 'etapa 2'}",
            size=10,
            weight=700,
            anchor="start" if pid == "A" else "end",
            fill=p.muted,
        )
    # points: confirmed sizing (A, B at stage 3; C at stage 6); A and B share a cell, so they sit side by side
    pos = {"A": (-16, 0), "B": (16, 0), "C": (0, 0)}
    for pid, g in g6.items():
        x, y = cx(g.base_bands["reach"]) + pos[pid][0], cy(g.base_bands["impact"]) + pos[pid][1]
        if g.hybrid:
            c.path(f"M{x},{y - 15} L{x + 15},{y} L{x},{y + 15} L{x - 15},{y} Z", fill=p.accent, stroke=p.paper, sw=1.5)
            c.text(x, y + 5, pid, size=12, weight=800, anchor="middle", fill=p.paper)
        else:
            c.circle(x, y, 13, fill=p.ink, stroke=p.paper, sw=1.5)
            c.text(x, y + 4.5, pid, size=12, weight=800, anchor="middle", fill=p.paper)
    # right side: the measures outside the plane, per case
    rx = 560
    c.text(
        rx,
        52,
        "Outside the plane: permanence and pace" if en else "Fuera del plano: permanencia y ritmo",
        size=14,
        weight=700,
    )
    names = (
        ("reversibility", "Reversibility" if en else "Reversibilidad", False),
        ("time", "Time" if en else "Tiempo", True),
        ("cost", "Cost" if en else "Costo", True),
    )
    cw, ch, gap = 22, 16, 3
    yy = 84
    for pid, g in g6.items():
        tag = (" · hybrid" if en else " · híbrido") if g.hybrid else ""
        c.text(rx, yy + 4, f"{pid} · {g.label}{tag}", size=12.5, weight=700, fill=p.accent if g.hybrid else p.ink)
        for k, (key, lab, sec) in enumerate(names):
            ly = yy + 14 + k * 22
            c.text(rx + 8, ly + 12, lab, size=11.5, fill=p.ink)
            for b in range(1, 6):
                c.band_cell(
                    rx + 120 + (b - 1) * (cw + gap), ly, cw, ch, b, filled=b <= g.base_bands[key], secondary=sec
                )
            c.text(rx + 120 + 5 * (cw + gap) + 6, ly + 12, f"B{g.base_bands[key]}", size=11.5, weight=700)
        c.text(
            rx + 300,
            yy + 4,
            (f"effective B{g.effective}" if en else f"efectiva B{g.effective}"),
            size=12,
            weight=700,
            fill=p.accent if g.effective >= 4 else p.ink,
        )
        yy += 104
    # legend and reading rule
    ly = 404
    c.circle(rx + 10, ly, 9, fill=p.ink)
    c.text(
        rx + 26,
        ly + 4,
        "sizing confirmed (A, B: stage 3)" if en else "dimensionamiento confirmado (A, B: etapa 3)",
        size=11,
    )
    c.path(f"M{rx + 10},{ly + 14} L{rx + 20},{ly + 24} L{rx + 10},{ly + 34} L{rx},{ly + 24} Z", fill=p.accent)
    c.text(rx + 26, ly + 28, "hybrid C (stage 6)" if en else "híbrido C (etapa 6)", size=11)
    c.rect(rx + 1, ly + 40, 18, 14, stroke=p.muted, sw=1.2, dash="3 3")
    c.text(
        rx + 26,
        ly + 51,
        "stage-2 range, minimum to maximum" if en else "rango de la etapa 2, de la mínima a la máxima",
        size=11,
    )
    note = (
        "Position is a band, not a quantity: no area or size is drawn, and cell tone is the higher of the two "
        "bands (worst-of). The convergence zone shows only the Impact–Reach pair; convergence can also come "
        "from Reversibility."
        if en
        else "La posición es una banda, no una cantidad: no se dibujan áreas ni tamaños, y el tono de la celda es "
        "la mayor de las dos bandas (peor caso). La zona de convergencia muestra solo el par Impacto–Alcance; "
        "la convergencia también puede venir de la Reversibilidad."
    )
    for k, ln in enumerate(wrap(note, 500, 11)):
        c.text(rx, ly + 80 + k * 15, ln, size=11, italic=True, fill=p.muted)
    return c.svg()


FIGURES["dimension_map"] = dimension_map


# --------------------------------------------------------------------------- Light Mode front end (Section 7)
def light_ui(theme: Theme) -> str:
    """What a Light Mode operator sees at each stage of the running case: plain labels and traffic lights
    (green bands 1-2, amber 3, red 4-5), every light printed with its label and band so it reads in monochrome.
    Values come from the same running-case states as the panel."""
    from ..model import traffic_light
    from .build import running_case_states
    from .i18n import STAGE_PHASE, stage_name
    from .svg import wrap

    lang = theme.lang
    en = lang == "en"
    W, H = 1100, 1400
    c = _canvas(theme, W, H, "Light Mode front end" if en else "Interfaz del Modo Light")
    p = c.p
    st = running_case_states(lang)
    ga = {g.problem_id: g for g in st[2].gauges}["A"]
    gc = {g.problem_id: g for g in st[5].gauges}["C"]
    LBL = (
        {1: "Low", 2: "Moderate", 3: "Significant", 4: "Severe", 5: "Critical"}
        if en
        else {1: "Baja", 2: "Moderada", 3: "Significativa", 4: "Severa", 5: "Crítica"}
    )
    LIGHT = {"green": "#3E8E5E", "amber": "#C98A12", "red": p.accent}
    if theme.mono:
        LIGHT = {"green": "#BBBBBB", "amber": "#777777", "red": "#000000"}
    MEAS = (
        ("time", "Time" if en else "Tiempo"),
        ("cost", "Cost" if en else "Costo"),
        ("impact", "Impact" if en else "Impacto"),
        ("reach", "Reach" if en else "Alcance"),
        ("reversibility", "Reversibility" if en else "Reversibilidad"),
    )
    sw, sh, gx, gy, x0, y0 = 525, 300, 30, 24, 10, 54
    c.text(
        x0 + 6,
        30,
        "One case, eight screens: what the Light operator sees at each stage"
        if en
        else "Un caso, ocho pantallas: lo que ve el operador del Modo Light en cada etapa",
        size=15,
        weight=700,
    )

    def frame(k: int) -> tuple[float, float]:
        col, row = k % 2, k // 2
        x, y = x0 + col * (sw + gx), y0 + row * (sh + gy)
        c.rect(x, y, sw, sh, fill=p.paper, stroke=p.ink, sw=1.4, rx=14)
        ph = STAGE_PHASE[k + 1]
        segw = (sw - 28) / len(ph)
        for j, f in enumerate(ph):
            c.rect(x + 14 + j * segw, y + 12, segw - 2, 9, fill=p.phases[f - 1], rx=2)
            c.text(x + 18 + j * segw, y + 19.5, f"{'PHASE' if en else 'FASE'} {f}", size=7.5, weight=700, fill=p.paper)
        station(c, x + 28, y + 44, k + 1, filled=True, r=12)
        c.text(x + 48, y + 49, stage_name(k + 1, lang), size=15, weight=800)
        return x + 18, y + 72

    def readonly(k: int, sop: str) -> None:
        col, row = k % 2, k // 2
        bx, by = x0 + col * (sw + gx) + 18, y0 + row * (sh + gy) + sh - 40
        c.rect(bx, by, sw - 36, 26, fill=p.panel, stroke=p.muted, sw=1, rx=6, dash="4 3")
        c.text(
            bx + 10,
            by + 17,
            (
                f"Read only: the analyst runs this stage in Deep Mode ({sop})"
                if en
                else f"Solo lectura: esta etapa la ejecuta el analista en Modo Deep ({sop})"
            ),
            size=11.5,
            italic=True,
            fill=p.muted,
        )

    def light(x: float, y: float, name: str, band: int) -> None:
        col = traffic_light(band)
        c.text(x, y + 5, name, size=12.5)
        c.circle(x + 130, y, 8, fill=LIGHT[col], stroke=p.ink, sw=0.8)
        c.text(x + 146, y + 5, f"{LBL[band]} · B{band}", size=12.5, weight=700)

    def flag(x: float, y: float, txt: str, accent: bool = True) -> None:
        c.rect(x, y, sw - 36, 30, fill=p.accent if accent else p.ink, rx=7)
        c.text(x + 12, y + 20, txt, size=13, weight=800, fill=p.paper)

    def lines(x: float, y: float, txts: list[tuple[str, float, int]], width: float = 0) -> float:
        for s, size, wt in txts:
            for ln in wrap(s, width or sw - 36, size):
                c.text(x, y, ln, size=size, weight=wt, fill=p.ink if wt >= 600 else p.muted)
                y += size * 1.35
        return y

    # 1 Monitor
    x, y = frame(0)
    c.text(x, y + 6, "Work-order closure (median)" if en else "Cierre de órdenes de trabajo (mediana)", size=13)
    c.text(x, y + 42, "2 days" if en else "2 días", size=30, weight=800)
    c.text(x + 130, y + 30, "baseline 0.5 days" if en else "línea base 0,5 días", size=12, fill=p.muted)
    c.text(x + 130, y + 46, "two weeks running" if en else "dos semanas seguidas", size=12, fill=p.muted)
    light(x, y + 78, "Time" if en else "Tiempo", 3)
    flag(
        x, y + 104, "Rule (b) met → open recognition" if en else "Se cumple la regla (b) → abrir reconocimiento", False
    )
    lines(
        x,
        y + 160,
        [
            (
                "No statistics shown: the tool bands the raw value."
                if en
                else "Sin estadística a la vista: la herramienta asigna la banda al valor bruto.",
                11.5,
                400,
            )
        ],
    )
    # 2 Recognize
    x, y = frame(1)
    yy = lines(
        x,
        y + 6,
        [
            ("A · CMMS migration" if en else "A · Migración del CMMS", 13.5, 700),
            (
                "Owner: CMMS project lead ✓ signed · hypothesis: Technical"
                if en
                else "Responsable: proyecto CMMS ✓ firmado · hipótesis: Técnica",
                12,
                400,
            ),
            ("B · Shift reorganization" if en else "B · Reorganización de turnos", 13.5, 700),
            (
                "Owner: depot operations head ✓ signed · hypothesis: Structural"
                if en
                else "Responsable: jefe de operaciones ✓ firmado · hipótesis: Estructural",
                12,
                400,
            ),
        ],
    )
    c.text(x, yy + 14, "Provisional size" if en else "Tamaño provisional", size=12.5)
    c.text(
        x + 150,
        yy + 14,
        ("Significant – Severe (B3–B4)" if en else "Significativa – Severa (B3–B4)"),
        size=12.5,
        weight=700,
    )
    lines(
        x,
        yy + 44,
        [
            (
                "Root cause is confirmed at stage 3 by an independent reviewer."
                if en
                else "La causa raíz la confirma un revisor independiente en la etapa 3.",
                11.5,
                400,
            )
        ],
    )
    # 3 Size (guided intake + dashboard for A)
    x, y = frame(2)
    c.rect(x, y - 4, sw - 36, 40, fill=p.panel, stroke=p.rule, rx=6)
    c.text(
        x + 10,
        y + 12,
        ("Question 6 of 8 · Reach" if en else "Pregunta 6 de 8 · Alcance"),
        size=11.5,
        weight=700,
        fill=p.muted,
    )
    c.text(
        x + 10,
        y + 29,
        ("Units affected beyond the first: 2" if en else "Unidades afectadas además de la inicial: 2"),
        size=12.5,
    )
    for k, (m, nm) in enumerate(MEAS):
        light(x, y + 54 + k * 22, f"A · {nm}", ga.base_bands[m])
    flag(x, y + 162, ("Escalate to Deep Mode" if en else "Escalar a Modo Deep"))
    lines(
        x,
        y + 210,
        [
            (
                (
                    "Technical root cause, interface untested: +1 → effective band 4"
                    if en
                    else "Causa raíz técnica, interfaz sin probar: +1 → banda efectiva 4"
                ),
                11.5,
                400,
            )
        ],
    )
    # 4 Map waves
    x, y = frame(3)
    lines(
        x,
        y + 6,
        [
            ("Where the waves reach" if en else "Hasta dónde llegan las ondas", 13.5, 700),
            (
                (
                    "Direct: parts release, work-order approvals"
                    if en
                    else "Directa: liberación de repuestos, aprobaciones"
                ),
                12.5,
                400,
            ),
            (
                ("Adjacent: shift supervision, planning" if en else "Adyacente: supervisión de turno, planificación"),
                12.5,
                400,
            ),
            (
                ("Peripheral: fleet availability, operator" if en else "Periférica: disponibilidad de flota, operador"),
                12.5,
                400,
            ),
            (
                (
                    "A and B share the direct zone: the collision test runs next."
                    if en
                    else "A y B comparten la zona directa: sigue la prueba de colisión."
                ),
                12.5,
                700,
            ),
        ],
    )
    readonly(3, "SOP-07")
    # 5 Collision test
    x, y = frame(4)
    c.text(x, y + 6, "A × B", size=15, weight=800)
    crit = (
        ("both live at once", "activas a la vez"),
        ("share a direct zone", "comparten zona directa"),
        ("size enough (B3+)", "tamaño suficiente (B3+)"),
        ("shared hand-off", "traspaso compartido"),
    )
    for k, (ce, cs) in enumerate(crit):
        c.lamp(x + 10, y + 32 + k * 24, 9, True)
        c.text(x + 28, y + 37 + k * 24, ce if en else cs, size=12.5)
    flag(x, y + 128, ("Collision: problem C opens" if en else "Colisión: se abre el problema C"))
    lines(
        x,
        y + 176,
        [
            (
                (
                    "Constructive interference: C gets its own owner and size."
                    if en
                    else "Interferencia constructiva: C tiene responsable y tamaño propios."
                ),
                11.5,
                400,
            )
        ],
    )
    readonly(4, "SOP-06")
    # 6 Hybrid (dashboard for C)
    x, y = frame(5)
    for k, (m, nm) in enumerate(MEAS):
        light(x, y + 6 + k * 22, f"C · {nm}", gc.base_bands[m])
    flag(x, y + 112, ("Escalate to Deep Mode" if en else "Escalar a Modo Deep"))
    lines(
        x,
        y + 160,
        [
            (
                (
                    "Process cause; Impact and Reach severe; 4 units and the operator"
                    if en
                    else "Causa de proceso; Impacto y Alcance severos; 4 unidades y el operador"
                ),
                12,
                700,
            ),
            (
                (
                    "Why? composite 4 · +1 process · +1 convergence · cap 5"
                    if en
                    else "¿Por qué? compuesta 4 · +1 proceso · +1 convergencia · tope 5"
                ),
                11.5,
                400,
            ),
        ],
    )
    # 7 Mode and response
    x, y = frame(6)
    yy = lines(
        x,
        y + 6,
        [
            (
                (
                    "Deep Mode, automatic: effective band 5 and a collision"
                    if en
                    else "Modo Deep automático: banda efectiva 5 y colisión"
                ),
                13,
                700,
            ),
            (
                ("Response now: tier 2 (routine handling)" if en else "Respuesta actual: nivel 2 (gestión rutinaria)"),
                12.5,
                400,
            ),
            (("Required for Band 5: tier 5" if en else "Requerida para la Banda 5: nivel 5"), 12.5, 400),
        ],
    )
    flag(x, yy + 4, ("Under-reaction → raise the response" if en else "Subreacción → elevar la respuesta"))
    c.rect(x, yy + 46, sw - 36, 30, fill=p.paper, stroke=p.muted, sw=1, rx=7, dash="4 3")
    c.text(
        x + 12,
        yy + 66,
        ("Request override (needs the sponsor)" if en else "Solicitar anulación (requiere al patrocinador)"),
        size=12.5,
        fill=p.muted,
    )
    # 8 Learn
    x, y = frame(7)
    lines(
        x,
        y + 6,
        [
            ("Linked records: A, B and C" if en else "Registros vinculados: A, B y C", 13.5, 700),
            (
                (
                    "C: process · effective 5 · parents A, B · constructive"
                    if en
                    else "C: de proceso · efectiva 5 · origen A, B · constructiva"
                ),
                12.5,
                400,
            ),
            (
                (
                    "Expected scenario: B2 (interim rule on day 2)"
                    if en
                    else "Escenario esperado: B2 (regla provisional el día 2)"
                ),
                12.5,
                400,
            ),
            (
                (
                    "At closure: predicted band against the realized one (Section 9)"
                    if en
                    else "Al cierre: banda prevista frente a la realizada (Sección 9)"
                ),
                12.5,
                400,
            ),
        ],
    )
    # legend
    ly = H - 30
    for k, (col, a, b) in enumerate(
        (("green", "bands 1–2", "bandas 1–2"), ("amber", "band 3", "banda 3"), ("red", "bands 4–5", "bandas 4–5"))
    ):
        c.circle(x0 + 16 + k * 150, ly, 8, fill=LIGHT[col], stroke=p.ink, sw=0.8)
        c.text(x0 + 30 + k * 150, ly + 5, a if en else b, size=12)
    c.text(
        x0 + 470,
        ly + 5,
        (
            "Each light prints its label and band, so the print view reads in black and white."
            if en
            else "Cada semáforo imprime su etiqueta y su banda: la vista impresa se lee en blanco y negro."
        ),
        size=11.5,
        italic=True,
        fill=p.muted,
    )
    return c.svg()


FIGURES["light_ui"] = light_ui


# --------------------------------------------------------------------------- epicenter portfolio (Section 11.5)
def portfolio(theme: Theme) -> str:
    """Epicenter portfolio of the running case at stage 6: one row per record in the recommended order,
    with every value the keys use and, for each row, the key that placed it above the next one. Below,
    the class rule and the fixed order of the keys, so the sheet explains itself when printed."""
    from ..portfolio import CLASS_LABELS, rank, running_case_portfolio
    from .i18n import STAGE_PHASE
    from .svg import wrap

    lang = theme.lang
    en = lang == "en"
    W = 1100
    c = _canvas(theme, W, 900, "Epicenter portfolio" if en else "Cartera de epicentros")
    p = c.p
    ranked = rank(running_case_portfolio(lang), lang=lang)
    chip = {1: (p.accent, p.paper), 2: (p.bands[4], p.paper), 3: (p.bands[3], p.paper), 4: (p.bands[1], p.ink)}

    def num(v: float) -> str:
        s = f"{v:.2f}"
        return s if en else s.replace(".", ",")

    c.text(
        20,
        30,
        "Running case at stage 6 · recommended order" if en else "Caso guía en la etapa 6 · orden recomendado",
        size=14,
        weight=700,
    )
    c.text(
        20,
        50,
        "The rule recommends; a person decides. A reorder needs a reason; crossing a class needs the sponsor."
        if en
        else "La regla recomienda; la persona decide. Reordenar exige un motivo; cruzar de clase, al patrocinador.",
        size=11,
        italic=True,
        fill=p.muted,
    )
    cols = [
        (20, "#"),
        (48, "Class" if en else "Clase"),
        (170, "Record" if en else "Registro"),
        (392, "Stage" if en else "Etapa"),
        (532, "Band" if en else "Banda"),
        (584, "Floor" if en else "Piso"),
        (636, "Tier req. / actual" if en else "Nivel req. / real"),
        (752, "Gap" if en else "Brecha"),
        (838, "Review" if en else "Revisión"),
        (918, "Hybrid" if en else "Híbrido"),
        (976, "Above the next by" if en else "Sobre el siguiente por"),
    ]
    y0 = 78
    for x, h in cols:
        for k, ln in enumerate(wrap(h, 112 if x == 976 else 100, 10)):
            c.text(x, y0 + k * 12, ln, size=10, weight=700, fill=p.muted)
    y = y0 + 22
    c.line(20, y, W - 20, y, stroke=p.ink, sw=1.2)
    rh = 50
    for r in ranked:
        it = r.item
        top = y
        mid = top + rh / 2
        if r.position % 2 == 0:
            c.rect(20, top, W - 40, rh, fill=p.panel)
        c.text(20, mid + 5, r.position, size=14, weight=800)
        bg, fg = chip[r.priority_class]
        c.rect(48, mid - 12, 112, 24, fill=bg, rx=5)
        c.text(
            104,
            mid + 4.5,
            f"P{r.priority_class} · {CLASS_LABELS[r.priority_class][0 if en else 1]}",
            size=11,
            weight=700,
            anchor="middle",
            fill=fg,
        )
        c.text(170, mid + 6, it.record, size=17, weight=800, fill=p.accent if it.record == "C" else p.ink)
        tl = wrap(it.title, 180, 10.5)[:2]
        for k, ln in enumerate(tl):
            c.text(196, mid + 4 - (6 if len(tl) == 2 else 0) + k * 13, ln, size=10.5, weight=600)
        for s in range(1, 9):
            sx = 398 + (s - 1) * 15
            col = p.phases[STAGE_PHASE[s][-1] - 1] if s != 7 else p.phases[2]
            if s <= it.stage:
                c.circle(sx, mid, 5.2, fill=col)
            else:
                c.circle(sx, mid, 5.2, fill=p.paper, stroke=p.rule, sw=1)
            if s == it.stage:
                c.circle(sx, mid, 8.2, stroke=p.accent, sw=1.6)
        c.text(398 + 3.5 * 15, mid + 20, f"{it.stage}/8", size=9, anchor="middle", fill=p.muted)
        c.band_cell(532, mid - 11, 34, 22, it.effective_band, filled=True, label=f"B{it.effective_band}")
        c.text(584, mid + 4.5, ("▲ " + ("yes" if en else "sí")) if it.criticality_floor else "—", size=11)
        c.text(636, mid + 5, f"{it.required_tier} / {it.actual_tier}", size=13, weight=700)
        if r.gap:
            c.text(752, mid + 1, f"−{r.gap}", size=13, weight=800, fill=p.accent)
            c.text(752, mid + 14, "under-reaction" if en else "subreacción", size=9, fill=p.accent)
        else:
            c.text(752, mid + 5, "0", size=13, weight=700)
        over = r.overdue > 1.0
        c.text(
            838, mid + (1 if over else 5), f"{num(r.overdue)}×", size=12, weight=700, fill=p.accent if over else p.ink
        )
        if over:
            c.text(838, mid + 14, "overdue" if en else "vencida", size=9, fill=p.accent)
        if it.hybrid_link:
            c.diamond(926, mid, 6.5, fill=p.accent if it.record == "C" else p.paper, stroke=p.accent, sw=1.4)
            c.text(938, mid + 4.5, "C", size=11, weight=700, fill=p.accent)
        else:
            c.text(918, mid + 4.5, "—", size=11)
        if r.decided_by:
            for k, ln in enumerate(wrap(r.decided_by, 110, 10)[:2]):
                c.text(976, mid + 4 + k * 12 - 6, ln, size=10, italic=True)
        y += rh
        c.line(20, y, W - 20, y, stroke=p.rule)
    c.line(20, y, W - 20, y, stroke=p.ink, sw=1.2)
    y += 22
    note = (
        "Tier req. = the tier Table 4.2 requires for the effective band. Review = hours since the last review ÷ "
        "the band's cadence (daily, twice weekly, weekly); above 1 it is overdue. Only C's actual tier is stated in "
        "the text; the other tiers and the review times are illustrative. People per card: RACI of the governing "
        "SOP (Figure 17)."
        if en
        else "Nivel req. = el que exige la Tabla 4.2 para la banda efectiva. Revisión = horas desde la última "
        "revisión ÷ cadencia de la banda (diaria, dos veces por semana, semanal); por encima de 1 está vencida. Solo "
        "el nivel real de C figura en el texto; los demás niveles y los tiempos de revisión son ilustrativos. "
        "Personas de cada tarjeta: RACI del SOP que gobierna la etapa (Figura 17)."
    )
    for ln in wrap(note, W - 40, 10):
        c.text(20, y, ln, size=10, fill=p.muted)
        y += 13
    y += 14
    # class rule (left) and fixed order of keys (right)
    c.text(20, y, "Priority class" if en else "Clase de prioridad", size=12, weight=700)
    c.text(560, y, "Order of keys (fixed)" if en else "Orden de las claves (fijo)", size=12, weight=700)
    y += 10
    rules = (
        [
            "criticality floor active, or effective band 5",
            "band 4; or band 3 in under-reaction",
            "band 3; or band 2 in under-reaction",
            "bands 1-2 without under-reaction",
        ]
        if en
        else [
            "piso de criticidad activo, o banda efectiva 5",
            "banda 4; o banda 3 en subreacción",
            "banda 3; o banda 2 en subreacción",
            "bandas 1-2 sin subreacción",
        ]
    )
    yy = y
    for k, txt in enumerate(rules, start=1):
        bg, fg = chip[k]
        c.rect(20, yy + 4, 112, 22, fill=bg, rx=5)
        c.text(
            76, yy + 19.5, f"P{k} · {CLASS_LABELS[k][0 if en else 1]}", size=11, weight=700, anchor="middle", fill=fg
        )
        c.text(142, yy + 19.5, txt, size=11)
        yy += 28
    c.text(
        20,
        yy + 14,
        "An under-reaction raises one class, never into P1."
        if en
        else "La subreacción sube una clase, nunca hasta P1.",
        size=10,
        italic=True,
        fill=p.muted,
    )
    left_end = yy + 20
    keys = (
        [
            "Criticality floor active",
            "Effective band",
            "Response gap (under-reaction only)",
            "Overdue review",
            "Link to an open hybrid",
            "Reversibility, then Reach",
            "Strategic tag (optional, set by the organization)",
            "Date opened, then record id",
        ]
        if en
        else [
            "Piso de criticidad activo",
            "Banda efectiva",
            "Brecha de respuesta (solo subreacción)",
            "Revisión vencida",
            "Vínculo con un híbrido abierto",
            "Reversibilidad y luego Alcance",
            "Etiqueta estratégica (opcional, de la organización)",
            "Fecha de apertura y luego identificador",
        ]
    )
    yk = y + 6
    for k, txt in enumerate(keys, start=1):
        c.circle(570, yk + 9, 9, fill=p.ink)
        c.text(570, yk + 13, k, size=10, weight=700, anchor="middle", fill=p.paper)
        c.text(588, yk + 13.5, txt, size=11)
        yk += 22
    c.text(
        560,
        yk + 12,
        "Each key only breaks ties left by the ones before it."
        if en
        else "Cada clave solo desempata lo que dejan las anteriores.",
        size=10,
        italic=True,
        fill=p.muted,
    )
    c.h = max(left_end, yk + 18) + 8
    return c.svg()


FIGURES["portfolio"] = portfolio


# --------------------------------------------------------------------------- Deep Mode workbench (Section 7.2)
def deep_ui(theme: Theme) -> str:
    """What a Deep Mode analyst sees for the running case (stages 3-7): the four matrices of Section 4.2,
    the sizing matrices with the stage-2 minimum-likely-maximum range, and the statistical methods of
    Table 6.1 behind their data-sufficiency gates. Every value is computed here from the running case; no
    coefficient, curve or interval is drawn while its gate is closed (the running case opens none)."""
    from ..matrices import cause_effect_rank, impact_decays, wave_state
    from ..model import Measure
    from ..response import congruence
    from ..ruleset import canonical
    from ..sizing import size
    from .build import LABELS

    # loop variables are reused across blocks with different types (problem letter, measure, label)
    k: Any
    m: Any
    s: Any
    b: Any
    lang = theme.lang
    en = lang == "en"

    def t(a: str, b: str) -> str:
        return a if en else b

    def num(v: float) -> str:
        s = f"{v:g}"
        return s if en else s.replace(".", ",")

    rs = canonical()
    W, H = 1100, 1476
    c = _canvas(theme, W, H, t("Deep Mode workbench", "Mesa de análisis del Modo Deep"))
    p = c.p
    x0 = 10
    c.text(
        x0 + 6,
        30,
        t(
            "One case, one workbench: what the Deep analyst sees from stage 3 to stage 7",
            "Un caso, una mesa de análisis: lo que ve el analista del Modo Deep de la etapa ③ a la ⑦",
        ),
        size=15,
        weight=700,
    )
    # stage track 3-7 with phase rings
    for k, n in enumerate(range(3, 8)):
        station(c, x0 + 30 + k * 62, 66, n, filled=True, r=12)
    c.text(
        x0 + 340,
        71,
        t(
            "Phases 3 → 4 · A, B and C in Deep Mode (SOP-07, SOP-08) · same values as the panel and Figure 13",
            "Fases 3 → 4 · A, B y C en Modo Deep (SOP-07, SOP-08) · mismos valores que el panel y la Figura 13",
        ),
        size=12,
        fill=p.muted,
    )
    for j, f in enumerate((3, 4)):
        c.rect(x0 + 340 + j * 70, 80, 66, 8, fill=p.phases[f - 1], rx=2)

    def block(x: float, y: float, w: float, h: float, k: int, title: str, ref: str) -> tuple[float, float]:
        c.rect(x, y, w, h, fill=p.paper, stroke=p.ink, sw=1.4, rx=14)
        c.circle(x + 24, y + 24, 12, fill=p.ink)
        c.text(x + 24, y + 28.5, str(k), size=12.5, weight=800, anchor="middle", fill=p.paper)
        c.text(x + 44, y + 29, title, size=14.5, weight=800)
        c.text(x + w - 14, y + 29, ref, size=11, anchor="end", italic=True, fill=p.muted)
        return x + 18, y + 52

    def cell(x: float, y: float, w: float, h: float, band: int, label: str) -> None:
        c.rect(x, y, w, h, fill=p.bands[band - 1], stroke=p.ink, sw=0.7, rx=3)
        c.text(x + w / 2, y + h / 2 + 4.3, label, size=11.5, weight=700, anchor="middle", fill=p.band_text[band - 1])

    # ---------------------------------------------------------------- 1 sizing matrices
    res = {k: size(v) for k, v in (("A", rc.A), ("B", rc.B), ("C", rc.C))}
    inp = {"A": rc.A, "B": rc.B, "C": rc.C}
    bx, by = block(
        x0,
        100,
        W - 20,
        414,
        1,
        t(
            "Sizing matrices · ambiguity as a minimum–likely–maximum range",
            "Matrices de dimensionamiento · la ambigüedad como rango mínimo–probable–máximo",
        ),
        t("Table 6.1 · Logic · Tables 3.12, 5.5", "Tabla 6.1 · Lógica · Tablas 3.12, 5.5"),
    )
    lw, cw, rh = 250, (W - 20 - 36 - 250) / 3, 29
    for j, k in enumerate("ABC"):
        nm = LABELS[k][0 if en else 1]
        c.text(bx + lw + j * cw + 8, by + 4, f"{k} · {nm}", size=13, weight=800, fill=p.accent if k == "C" else p.ink)
    c.line(bx, by + 12, bx + lw + 3 * cw, by + 12, stroke=p.ink, sw=1)
    REV = {
        "A": t("legacy backup", "respaldo heredado"),
        "B": t("needs a formal decision", "exige decisión formal"),
        "C": t("interim rule restores flow", "regla provisional"),
    }
    day = t("days", "días")

    def raw(k: str, m: Measure) -> str:
        i = inp[k]
        if m is Measure.TIME:
            return f"{num((i.time_hours or 0.0) / 24)} {day}"
        if m is Measure.COST:
            return f"{num(i.cost_pct or 0.0)} %"
        if m is Measure.IMPACT:
            return f"{num(i.impact_pct or 0.0)} %"
        if m is Measure.REACH:
            s = f"+{i.additional_units} {t('units', 'unidades')}"
            return s + (f" + {i.external_parties} {t('external', 'externo')}" if i.external_parties else "")
        return REV[k]

    MEAS = (
        (Measure.TIME, t("Time", "Tiempo"), t("secondary", "secundaria")),
        (Measure.COST, t("Cost", "Costo"), t("secondary", "secundaria")),
        (Measure.IMPACT, t("Impact", "Impacto"), t("primary", "primaria")),
        (Measure.REACH, t("Reach", "Alcance"), t("primary", "primaria")),
        (Measure.REVERSIBILITY, t("Reversibility", "Reversibilidad"), t("primary", "primaria")),
    )
    y = by + 22
    for m, nm, cls in MEAS:
        c.text(bx, y + 19, nm, size=12.5, weight=700)
        c.text(bx + 112, y + 19, cls, size=11, italic=True, fill=p.muted)
        for j, k in enumerate("ABC"):
            b = res[k].base_bands[m]
            cell(bx + lw + j * cw + 8, y + 4, 46, rh - 8, b, f"B{b}")
            c.text(bx + lw + j * cw + 62, y + 19, raw(k, m), size=11.5)
        y += rh
    c.line(bx, y + 2, bx + lw + 3 * cw, y + 2, stroke=p.rule, sw=1)
    ROOT = {
        "technical": t("Technical", "Técnica"),
        "structural": t("Structural", "Estructural"),
        "process": t("Process", "De proceso"),
        "human": t("Human", "Humana"),
    }
    rows: list[tuple[str, Callable[[str], tuple[int | None, str]]]] = [
        (t("Composite base band", "Banda base compuesta"), lambda k: (res[k].composite_base_band, "")),
        (
            t("Stage-2 range (composite)", "Rango en ② (compuesta)"),
            lambda k: (
                None,
                " · ".join(f"B{size(v).composite_base_band}" for v in rc.PROVISIONAL[k])
                + t("  (min · likely · max)", "  (mín · prob · máx)")
                if k in rc.PROVISIONAL
                else t("no range: confirmed values at ⑥", "sin rango: valores confirmados en ⑥"),
            ),
        ),
        (
            t("Root cause (2nd reviewer)", "Causa raíz (2.º revisor)"),
            lambda k: (None, ROOT[inp[k].root_cause.value]),
        ),
        (
            t("Escalation · convergence", "Escalación · convergencia"),
            lambda k: (None, f"+{res[k].escalation_step} · +{res[k].primary_convergence}"),
        ),
        (t("Effective band", "Banda efectiva"), lambda k: (res[k].effective_band, "")),
    ]
    y += 6
    for nm, fn in rows:
        c.text(bx, y + 19, nm, size=12.5, weight=700)
        for j, k in enumerate("ABC"):
            b, s = fn(k)
            if b is not None:
                cell(bx + lw + j * cw + 8, y + 4, 46, rh - 8, b, f"B{b}")
            else:
                c.text(bx + lw + j * cw + 8, y + 19, s, size=11.5)
        y += rh
    c.para(
        bx,
        y + 14,
        t(
            "The likely value of each range is the one confirmed at stage 3; the effective band is the composite "
            "plus the "
            "escalation and convergence steps, each recorded apart so an auditor can rebuild the path. No band is "
            "added or averaged.",
            "El valor probable de cada rango es el que se confirma en la etapa ③; la banda efectiva es la compuesta "
            "más los pasos "
            "de escalación y convergencia, registrados por separado para que un auditor reconstruya el camino. "
            "Ninguna banda se suma ni se promedia.",
        ),
        W - 56,
        size=11.5,
        fill=p.muted,
        italic=True,
    )

    # ---------------------------------------------------------------- 2 impact matrix of C
    hw, gx = (W - 20 - 24) / 2, 24
    y2 = 532
    bh2 = 272
    bx, by = block(
        x0,
        y2,
        hw,
        bh2,
        2,
        t("Impact Matrix of C · amplitude by zone", "Matriz de Impacto de C · amplitud por zona"),
        t("Table 4.3 · SOP-07", "Tabla 4.3 · SOP-07"),
    )
    ZN = (
        ("direct", t("Direct", "Directa")),
        ("adjacent", t("Adjacent", "Adyacente")),
        ("peripheral", t("Peripheral", "Periférica")),
    )
    MC = (("time", t("Time", "Tiempo")), ("cost", t("Cost", "Costo")), ("impact", t("Impact", "Impacto")))
    for j, (_, nm) in enumerate(MC):
        c.text(bx + 150 + j * 82 + 30, by + 4, nm, size=12, weight=700, anchor="middle")
    dec: Any = impact_decays(rc.IMPACT_MATRIX_C)["per_measure"]
    for i, (z, nm) in enumerate(ZN):
        yy = by + 14 + i * 34
        c.text(bx, yy + 20, nm, size=12.5, weight=700)
        for j, (m, _) in enumerate(MC):
            b = rc.IMPACT_MATRIX_C[z][m]
            cell(bx + 150 + j * 82, yy + 4, 60, 24, b, f"B{b}")
    yy = by + 14 + 3 * 34
    for j, (m, _) in enumerate(MC):
        c.text(
            bx + 150 + j * 82 + 30,
            yy + 14,
            ("↓ " + t("decays", "decae")) if dec[m] else "✕",
            size=11,
            anchor="middle",
            fill=p.muted,
        )
    state = wave_state(rc.IMPACT_MATRIX_C, new_unit_or_external_joined=True)
    c.rect(bx, yy + 28, hw - 36, 30, fill=p.accent if state == "resonating" else p.ink, rx=7)
    c.text(
        bx + 12,
        yy + 48,
        t(
            "Resonating: an external party (the fleet operator) joined",
            "En resonancia: se sumó una parte externa (el operador de la flota)",
        )
        if state == "resonating"
        else t("Contained", "Contenida"),
        size=12.5,
        weight=800,
        fill=p.paper,
    )
    c.para(
        bx,
        yy + 76,
        t(
            "Zone cells are parts of the whole problem, so they may sit below its band (Cost: B4 overall, B3 per "
            "zone).",
            "Las celdas por zona son partes del problema completo y pueden quedar por debajo de su banda (Costo: B4 "
            "en conjunto, B3 por zona).",
        ),
        hw - 36,
        size=11,
        fill=p.muted,
        italic=True,
    )

    # ---------------------------------------------------------------- 3 cause-effect matrix of C
    xr = x0 + hw + gx
    bx, by = block(
        xr,
        y2,
        hw,
        bh2,
        3,
        t("Cause-Effect Matrix of C · 0/1/3/9", "Matriz Causa-Efecto de C · 0/1/3/9"),
        t("Table 4.4 · SOP-07", "Tabla 4.4 · SOP-07"),
    )
    SHORT = {
        "No interim approval rule during the transition": t(
            "No interim approval rule", "Sin regla provisional de aprobación"
        ),
        "Approval role eliminated by the reorganization": t("Approval role eliminated", "Rol de aprobación eliminado"),
        "CMMS routing rule points to the eliminated role": t(
            "CMMS routing to the eliminated role", "Enrutamiento del CMMS al rol eliminado"
        ),
        "Approver training gap": t("Approver training gap", "Brecha de capacitación"),
    }
    for j, e in enumerate(("E1", "E2", "E3")):
        c.text(bx + 262 + j * 40, by + 4, e, size=11.5, weight=700, anchor="middle")
    c.text(bx + 382, by + 4, "Σ", size=12, weight=800, anchor="middle")
    ranked = cause_effect_rank(rc.CAUSE_EFFECT_C)
    top = ranked[0][1]
    for i, (cause, total) in enumerate(ranked):
        yy = by + 14 + i * 32
        if i == 0:
            c.rect(bx - 6, yy + 1, hw - 24, 30, fill=p.panel, stroke=p.accent, sw=1.4, rx=5)
        c.text(bx, yy + 21, SHORT.get(cause, cause), size=11.5, weight=700 if i == 0 else 400)
        for j, s in enumerate(rc.CAUSE_EFFECT_C[cause]):
            c.text(bx + 262 + j * 40, yy + 21, s, size=12, anchor="middle")
        c.text(bx + 382, yy + 21, f"{total:g}", size=12.5, weight=800, anchor="middle")
        c.rect(bx + 404, yy + 10, 80 * total / top, 13, fill=p.ink, rx=2)
    yy = by + 14 + 4 * 32
    c.para(
        bx,
        yy + 18,
        t(
            "E1 parts-release delay · E2 overdue work orders · E3 lower fleet availability. Equal weights; ties "
            "broken by controllability.",
            "E1 retraso en la liberación · E2 órdenes rezagadas · E3 menor disponibilidad de la flota. Pesos "
            "iguales; empates por controlabilidad.",
        ),
        hw - 36,
        size=11,
        fill=p.muted,
        italic=True,
    )
    c.text(
        bx,
        yy + 58,
        t("First action: a delegated approval rule", "Primera acción: una regla de aprobación delegada"),
        size=12.5,
        weight=800,
        fill=p.accent,
    )

    # ---------------------------------------------------------------- 4 congruence
    y3 = y2 + bh2 + 18
    bh3 = 214
    bx, by = block(
        x0,
        y3,
        hw,
        bh3,
        4,
        t("Congruence Matrix · response vs band", "Matriz de Congruencia · respuesta frente a banda"),
        t("Table 4.2 · SOP-09", "Tabla 4.2 · SOP-09"),
    )
    g = congruence(res["C"], actual_tier=2)
    for lv in range(1, 6):
        xx = bx + 20 + (lv - 1) * 88
        c.circle(
            xx + 20,
            by + 34,
            15,
            fill=p.ink if lv in (g.actual_tier, g.required_tier) else p.paper,
            stroke=p.ink,
            sw=1.3,
        )
        c.text(
            xx + 20,
            by + 39,
            str(lv),
            size=12.5,
            weight=800,
            anchor="middle",
            fill=p.paper if lv in (g.actual_tier, g.required_tier) else p.ink,
        )
        if lv < 5:
            c.line(xx + 36, by + 34, xx + 92, by + 34, stroke=p.rule, sw=2)
    ax = bx + 20 + (g.actual_tier - 1) * 88 + 20
    rx_ = bx + 20 + (g.required_tier - 1) * 88 + 20
    c.text(ax, by + 70, t("actual", "real"), size=11.5, weight=700, anchor="middle")
    c.text(rx_, by + 70, t("required", "requerido"), size=11.5, weight=700, anchor="middle")
    c.text(bx, by + 8, t("C · response tier", "C · nivel de respuesta"), size=11.5, fill=p.muted)
    verdict = {
        "under-reaction": t("UNDER-REACTION", "SUBREACCIÓN"),
        "over-reaction": t("OVER-REACTION", "SOBRERREACCIÓN"),
        "congruent": t("CONGRUENT", "CONGRUENTE"),
    }[g.verdict]
    c.rect(bx, by + 86, hw - 36, 30, fill=p.accent if g.verdict != "congruent" else p.ink, rx=7)
    c.text(
        bx + 12,
        by + 106,
        f"{verdict}: {t('tier', 'nivel')} {g.actual_tier} {t('against', 'frente a')} {g.required_tier} "
        f"({t('effective band', 'banda efectiva')} {res['C'].effective_band})",
        size=12.5,
        weight=800,
        fill=p.paper,
    )
    c.para(
        bx,
        by + 138,
        t(
            "Routine handling by the planning supervisor (tier 2); band 5 requires an executive sponsor, a "
            "dedicated team and a resonance-control plan.",
            "Gestión rutinaria por el supervisor de planificación (nivel 2); la banda 5 exige patrocinador "
            "ejecutivo, equipo dedicado y plan de control de resonancia.",
        ),
        hw - 36,
        size=11,
        fill=p.muted,
        italic=True,
    )

    # ---------------------------------------------------------------- 5 statistical gates
    bx, by = block(
        xr,
        y3,
        hw,
        bh3 + 18 + 214,
        5,
        t("Statistical methods and their gates", "Métodos estadísticos y sus compuertas"),
        t("Table 6.1", "Tabla 6.1"),
    )
    cal = rs.section("calibration")["min_sample"]
    rhy = rs.section("rhythm")["min_occurrences"]
    GATES = (
        (
            t("Correlation Matrix (Spearman)", "Matriz de Correlación (Spearman)"),
            f"≥ {cal} {t('paired obs.', 'obs. pareadas')}",
            "< 30",
            t("kept qualitative", "se mantiene cualitativa"),
            "5.2",
        ),
        (
            t("Calibration · empirical distribution", "Calibración · distribución empírica"),
            f"≥ {cal} {t('routine obs.', 'obs. rutinarias')}",
            str(len(rc.ROUTINE_WEEKLY_HOURS)),
            t("archetype table governs", "rige la tabla del arquetipo"),
            "3.3",
        ),
        (
            t("Periodicity (time series)", "Periodicidad (series temporales)"),
            f"≥ 24 {t('points per series', 'puntos por serie')}",
            "< 24",
            t("no periodicity read", "sin lectura de periodicidad"),
            "7",
        ),
        (
            t("Modelled growth rate", "Tasa de crecimiento modelada"),
            f"≥ 6 {t('points', 'puntos')}",
            str(len(rc.CATALYST_OBS)),
            t("yes/no indicator (Light)", "indicador sí/no (Light)"),
            "7",
        ),
        (
            t("Rhythmic or disruptive variability", "Variabilidad rítmica o disruptiva"),
            f"≥ {rhy} {t('occurrences', 'ocurrencias')}",
            f"< {rhy}",
            t("not classified", "no se clasifica"),
            "5.3",
        ),
    )
    c.text(
        bx,
        by - 2,
        t(
            "Rows Mathematics, Probability and Exponential of Table 6.1",
            "Filas Matemáticas, Probabilidad y Exponencial de la Tabla 6.1",
        ),
        size=11.5,
        italic=True,
        fill=p.muted,
    )
    by += 18
    c.text(bx, by + 4, t("Method", "Método"), size=11.5, weight=700)
    c.text(bx + 250, by + 4, t("Opens with", "Se abre con"), size=11.5, weight=700)
    c.text(bx + 394, by + 4, t("Case", "Caso"), size=11.5, weight=700)
    c.line(bx, by + 12, bx + hw - 36, by + 12, stroke=p.ink, sw=1)
    for i, (nm, need, have, fallback, sec) in enumerate(GATES):
        yy = by + 18 + i * 56
        c.text(bx, yy + 17, nm, size=12, weight=700)
        c.text(bx + 250, yy + 17, need, size=11.5)
        c.text(bx + 394, yy + 17, have, size=11.5, weight=700)
        c.lamp(bx + 446, yy + 12, 9, False)
        c.text(bx + 460, yy + 17, t("closed", "cerrada"), size=11, weight=700)
        c.text(bx + 12, yy + 37, f"→ {fallback} ({sec})", size=11.5, italic=True, fill=p.muted)
        c.line(bx, yy + 48, bx + hw - 36, yy + 48, stroke=p.rule, sw=0.8)
    yy = by + 18 + len(GATES) * 56
    c.para(
        bx,
        yy + 14,
        t(
            "No gate opens with the running case, so the workbench shows no coefficient, curve or interval: that "
            "absence is the "
            "rule working, not missing output. When a gate opens, its row shows the estimate with its n and its "
            "interval.",
            "Con el caso guía no se abre ninguna compuerta, así que la mesa no muestra coeficientes, curvas ni "
            "intervalos: esa "
            "ausencia es la regla funcionando, no una salida que falte. Cuando una compuerta se abre, su fila "
            "muestra la estimación con su n y su intervalo.",
        ),
        hw - 36,
        size=11.5,
        fill=p.ink,
    )

    # ---------------------------------------------------------------- 6 reflective question
    y4 = y3 + bh3 + 18
    bh4 = 214
    bx, by = block(
        x0,
        y4,
        hw,
        bh4,
        6,
        t("Reflective question · both modes", "Pregunta reflexiva · ambos modos"),
        t("Table 6.1 · Conceptual/reflective", "Tabla 6.1 · Conceptual/reflexivo"),
    )
    c.text(
        bx,
        by + 6,
        t("“Which assumptions have not been verified?”", "«¿Qué supuestos no se han verificado?»"),
        size=13.5,
        weight=800,
    )
    yy = by + 30
    for s in (
        t(
            "Bands come from the high-change archetype table, not yet calibrated (3.3).",
            "Las bandas salen de la tabla del arquetipo de alto cambio, aún sin calibrar (3.3).",
        ),
        t(
            "Equal weights in the Cause-Effect Matrix: no priorities set yet (4.2).",
            "Pesos iguales en la Matriz Causa-Efecto: aún no hay prioridades fijadas (4.2).",
        ),
        t(
            "The peripheral zone is not safely contained: the fleet operator is external (4.2).",
            "La zona periférica no está contenida de forma segura: el operador de la flota es externo (4.2).",
        ),
    ):
        c.rect(bx, yy - 9, 10, 10, fill=p.paper, stroke=p.ink, sw=1.2)
        yy = c.para(bx + 18, yy, s, hw - 60, size=11.5) + 8

    # ---------------------------------------------------------------- 7 mode decision and records
    y5 = y4 + bh4 + 18
    bh5 = 150
    bx, by = block(
        x0,
        y5,
        W - 20,
        bh5,
        7,
        t("Mode decision and records", "Decisión de modo y registros"),
        t("Table 6.1 · Output · SOP-08", "Tabla 6.1 · Salida · SOP-08"),
    )
    REASON = {
        "Reach base band >= 4": t("Reach base band ≥ 4", "banda base de Alcance ≥ 4"),
        "Reversibility base band >= 4": t("Reversibility base band ≥ 4", "banda base de Reversibilidad ≥ 4"),
        "criticality flag": t("criticality flag", "marca de criticidad"),
        "collision detected": t("collision detected", "colisión detectada"),
    }
    for j, k in enumerate("ABC"):
        mode, why = select_mode(res[k], collision_detected=(k == "C"))
        reasons = "; ".join(
            (t("effective band ", "banda efectiva ") + w.split()[-1]) if w.startswith("effective band") else REASON[w]
            for w in why
        )
        xx = bx + j * (W - 56) / 3
        c.text(
            xx,
            by + 8,
            f"{k} → {t('Deep Mode', 'Modo Deep') if mode.value == 'deep' else t('Light Mode', 'Modo Light')}",
            size=13,
            weight=800,
            fill=p.accent if k == "C" else p.ink,
        )
        c.para(xx, by + 28, reasons, (W - 56) / 3 - 14, size=11.5)
    c.para(
        bx,
        by + 72,
        t(
            "No override requested. SOP-07 deadline: two working days from entering Deep Mode. Every value on this "
            "sheet points to the "
            "rule and table that produced it; the record is archived and linked at closure (Section 9).",
            "Ninguna anulación solicitada. Plazo del SOP-07: dos días hábiles desde la entrada en Modo Deep. Cada "
            "valor de esta hoja remite "
            "a la regla y a la tabla que lo produjeron; el registro se archiva vinculado al cierre (Sección 9).",
        ),
        W - 56,
        size=11.5,
        fill=p.muted,
        italic=True,
    )
    c.text(
        x0 + 6,
        y5 + bh5 + 26,
        t(
            "Hypothetical running-case values (Sections 3.6, 4.2, 5.4 and 6). Print view: every cell prints its "
            "band, so it reads in black and white.",
            "Valores hipotéticos del caso guía (Secciones 3.6, 4.2, 5.4 y 6). Vista imprimible: cada celda imprime "
            "su banda y se lee en blanco y negro.",
        ),
        size=11.5,
        italic=True,
        fill=p.muted,
    )
    return c.svg()


FIGURES["deep_ui"] = deep_ui


# --------------------------------------------------------------------------- data feeds (Section 12.7)
def feeds_flow(theme: Theme) -> str:
    """From the source to the trigger rule under a data contract, with the autonomy ladder. The case row is the
    output of `seamwise feed demo` (synthetic)."""
    from ..feeds.demo import run

    en = theme.lang == "en"
    lk = run()["locker"]
    W, H = 1100, 470
    c = _canvas(theme, W, H, "Data feeds" if en else "Alimentación de datos")
    p = c.p
    series = " · ".join(f"{v:g}" for v in lk["series_h"]) + " h"
    steps = (
        ("Source", "Fuente", "system of origin or allow-listed series", "sistema de origen o serie de la lista permitida",
         "maintenance system" if en else "sistema de mantenimiento"),
        ("Data contract", "Contrato de datos", "fields, units, data class, layer, mode", "campos, unidades, clase de dato, capa, modo",
         "weekly closing time · meso layer" if en else "tiempo de cierre semanal · capa meso"),
        ("Channel", "Canal", "form · locker · read-only connector", "formulario · casillero · conector de solo lectura",
         "locker, export job" if en else "casillero, proceso de exportación"),
        ("Load (ETL)", "Carga (ETL)", "declared fields only; checks; provenance", "solo campos declarados; comprobaciones; procedencia",
         (f"{lk['rows']} rows: {lk['accepted']} accepted" if en else f"{lk['rows']} filas: {lk['accepted']} aceptadas")),
        ("Catalyst\nregister", "Registro de\ncatalizadores", "observations with their band (2.3)", "observaciones con su banda (2.3)", series),
        ("Trigger rule", "Regla de activación", "rules (a) to (d); people decide", "reglas (a) a (d); deciden las personas",
         ("rule (b) fires" if en else "se cumple la regla (b)")),
    )  # fmt: skip
    w, gap, y = 160, 22, 60
    for i, (te, ts, be, bs, case) in enumerate(steps):
        x = 20 + i * (w + gap)
        box(c, x, y, w, 110, te if en else ts, be if en else bs, kind="accent" if i == 1 else "box", size=13.5)
        if i < len(steps) - 1:
            arrow(c, [(x + w, y + 55), (x + w + gap, y + 55)])
        c.line(x + w / 2, y + 110, x + w / 2, y + 132, stroke=p.rule, sw=1, dash="2 3")
        c.rect(x + 6, y + 132, w - 12, 40, fill=p.paper, stroke=p.rule, rx=6)
        c.para(x + w / 2, y + 144, case, w - 20, size=11.5, max_lines=3, lh=1.15, anchor="middle", weight=700)
    c.text(
        20,
        32,
        "Running case (synthetic data)" if en else "Caso guía (datos sintéticos)",
        size=12,
        weight=700,
        fill=p.muted,
    )
    # quarantine branch under the load step
    qx = 20 + 3 * (w + gap)
    arrow(c, [(qx + w / 2, y + 172), (qx + w / 2, y + 204)], dash="4 3")
    nq, nd = len(lk["quarantined"]), sum(lk["dropped_fields"].values()) // max(1, lk["rows"])
    box(
        c, qx - 40, y + 204, w + 80, 58,
        "Quarantine, with the reason" if en else "Cuarentena, con su motivo",
        (f"{nq} rows kept apart · {nd} undeclared column dropped" if en
         else f"{nq} filas apartadas · {nd} columna no declarada descartada"),
        kind="soft", size=12.5,
    )  # fmt: skip
    # autonomy ladder
    ly = 372
    c.text(
        20,
        ly - 22,
        "Autonomy ladder of each source" if en else "Escalera de autonomía de cada fuente",
        size=12,
        weight=700,
        fill=p.muted,
    )
    modes = (("Manual", "Manual", "a person types or deposits", "una persona teclea o deposita"),
             ("Semi-automatic", "Semiautomático", "the source exports; a person approves", "la fuente exporta; una persona aprueba"),
             ("Automatic", "Automático", "read-only connector in a reading window", "conector de solo lectura en una ventana horaria"))  # fmt: skip
    mw = 250
    for i, (te, ts, be, bs) in enumerate(modes):
        x = 20 + i * (mw + 60)
        box(c, x, ly, mw, 56, te if en else ts, be if en else bs, kind="box", size=12.5)
        if i < 2:
            arrow(c, [(x + mw, ly + 20), (x + mw + 60, ly + 20)], accent=True)
            arrow(c, [(x + mw + 60, ly + 38), (x + mw, ly + 38)], dash="4 3")
    c.para(
        960, ly + 4,
        ("↑ reconciled cycles and approvals · ↓ first discrepancy · ceiling set by the three validating instances (12.8)" if en
         else "↑ ciclos conciliados y aprobaciones · ↓ primera discrepancia · techo fijado por las tres instancias validadoras (12.8)"),
        170, size=11.5, fill=p.muted,
    )  # fmt: skip
    c.text(
        20, H - 18,
        ("Seamwise reads only what the contract declares; it never has generic access to a system or to the internet."
         if en else "Seamwise lee solo lo que el contrato declara; nunca tiene acceso genérico a un sistema ni a internet."),
        size=12, italic=True, fill=p.muted,
    )  # fmt: skip
    return c.svg()


FIGURES["feeds_flow"] = feeds_flow


# --------------------------------------------------------------------------- human-AI oversight (Section 12.8)
def oversight_loop(theme: Theme) -> str:
    """From a proposal to the decision of the three validating instances. The case row is the collision-test task
    of `seamwise ai oversight-demo` (synthetic)."""
    from ..ai.oversight import LEVELS, demo

    en = theme.lang == "en"
    g = demo()["tasks"]["gate"]

    def num(v: float) -> str:
        s = f"{v:.2f}"
        return s if en else s.replace(".", ",")

    W, H = 1100, 430
    c = _canvas(theme, W, H, "Human–AI oversight" if en else "Supervisión humano–IA")
    p = c.p
    seen, blind = g["acceptance_when_shown"]["n"], g["independent_n"]
    steps = (
        ("AI proposal", "Propuesta de la IA", "by task; it never decides", "por tarea; nunca decide",
         "collision test" if en else "prueba de colisión"),
        ("Draw", "Sorteo", "seen, or blind (fixed share)", "vista, o ciega (proporción fija)",
         (f"{seen} seen · {blind} blind" if en else f"{seen} vistas · {blind} ciegas")),
        ("Human decision", "Decisión humana", "accept, modify or reject, with a reason; sign", "aceptar, modificar o rechazar, con motivo; firmar",
         (f"accepts {round(100 * g['acceptance_when_shown']['value'])} % of those seen" if en
          else f"acepta el {round(100 * g['acceptance_when_shown']['value'])} % de las vistas")),
        ("Confirmed outcome", "Resultado confirmado", "at closure: root cause, realized band", "al cierre: causa raíz, banda realizada",
         (f"accuracy AI {num(g['ai_accuracy']['value'])} · people {num(g['human_accuracy']['value'])}" if en
          else f"acierto IA {num(g['ai_accuracy']['value'])} · personas {num(g['human_accuracy']['value'])}")),
        ("Dashboard", "Tablero", "by task, with n and 95 % interval", "por tarea, con n e intervalo del 95 %",
         (f"agreement {num(g['agreement_human_ai']['value'])} · gap {num(g['automation_bias_gap'])}" if en
          else f"concordancia {num(g['agreement_human_ai']['value'])} · brecha {num(g['automation_bias_gap'])}")),
        ("Three validating\ninstances", "Tres instancias\nvalidadoras", "one level up, hold or down", "subir un nivel, mantener o bajar",
         {"hold": "hold" if en else "mantener", "up": "one level up" if en else "subir un nivel",
          "down": "one level down" if en else "bajar un nivel"}[g["readiness"]["proposal"]]),
    )  # fmt: skip
    w, gap, y = 160, 22, 60
    for i, (te, ts, be, bs, case) in enumerate(steps):
        x = 20 + i * (w + gap)
        box(c, x, y, w, 110, te if en else ts, be if en else bs, kind="accent" if i in (1, 5) else "box", size=13.5)
        if i < len(steps) - 1:
            arrow(c, [(x + w, y + 55), (x + w + gap, y + 55)])
        c.line(x + w / 2, y + 110, x + w / 2, y + 132, stroke=p.rule, sw=1, dash="2 3")
        c.rect(x + 6, y + 132, w - 12, 40, fill=p.paper, stroke=p.rule, rx=6)
        c.para(x + w / 2, y + 144, case, w - 20, size=11.5, max_lines=3, lh=1.15, anchor="middle", weight=700)
    c.text(
        20,
        32,
        "Synthetic quarter (illustrative)" if en else "Trimestre sintético (ilustrativo)",
        size=12,
        weight=700,
        fill=p.muted,
    )
    # the decision returns as the ceiling of the next period
    x_last, x_first = 20 + 5 * (w + gap) + w / 2, 20 + w / 2
    arrow(c, [(x_last, y + 172), (x_last, y + 200), (x_first, y + 200), (x_first, y + 174)], dash="4 3",
          label="ceiling per task for the next period" if en else "techo por tarea para el periodo siguiente",
          lx=-(x_last - x_first) / 2, ly=-6)  # fmt: skip
    ly = 318
    c.text(20, ly - 22, "Levels of automation per task: none decides" if en else "Niveles de automatización por tarea: ninguno decide",
           size=12, weight=700, fill=p.muted)  # fmt: skip
    names = {"off": ("Off", "Desactivada"), "shadow": ("Shadow", "Sombra"), "suggest": ("Suggestion", "Sugerencia"),
             "draft": ("Draft", "Borrador")}  # fmt: skip
    notes = {"off": ("no AI", "sin IA"), "shadow": ("hidden from the team", "oculta al equipo"),
             "suggest": ("ceiling of judgment tasks", "techo de las tareas de juicio"),
             "draft": ("intake, wave map, lesson", "admisión, mapa de ondas, lección")}  # fmt: skip
    lw = 190
    for i, lvl in enumerate(LEVELS):
        x = 20 + i * (lw + 50)
        box(c, x, ly, lw, 54, names[lvl][0 if en else 1], notes[lvl][0 if en else 1],
            kind="accent" if lvl == g["level_now"] else "box", size=12.5)  # fmt: skip
        if i < len(LEVELS) - 1:
            arrow(c, [(x + lw, ly + 27), (x + lw + 50, ly + 27)])
    c.text(
        20, H - 18,
        ("People's accuracy and the agreement are measured only on blind or shadow cases; acceptance alone is not evidence."
         if en else "El acierto de las personas y la concordancia se miden solo en casos ciegos o en sombra; la aceptación sola no es evidencia."),
        size=12, italic=True, fill=p.muted,
    )  # fmt: skip
    return c.svg()


FIGURES["oversight_loop"] = oversight_loop
