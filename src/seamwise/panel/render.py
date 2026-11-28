# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Draw an Epicenter Panel (one printable sheet) from a PanelState.

Fixed regions, always in the same place, so that sheets from different stages, cases or periods can
be laid side by side and compared, like successive readings of the same instrument:

  1 stage track · 2 catalyst · 3 sizing gauges · 4 wave map · 5 collision gate ·
  6 mode and response · 7 projection and learning · 8 extensions (read-only)

Encodings are redundant so the sheet survives black-and-white printing: band = position on an
ordinal 1-5 scale + lightness + printed number; Secondary measures are hatched; lamps use fill +
check/cross; attention uses the accent colour and a diamond or ring."""

from __future__ import annotations

import math
from typing import Any

from .i18n import BANDS, MEASURES, MODES, REGION_PHASE, REGION_STAGE, ROOT, STAGE_PHASE, STAGES, stage_name, t
from .state import SECONDARY, CatalystTrace, GateView, Gauge, PanelState, ResponseView, WaveView
from .svg import Canvas, esc, wrap
from .theme import VIEW_H, VIEW_W, Theme

MEAS = ("time", "cost", "impact", "reach", "reversibility")


def _hours(v: float, lang: str) -> str:
    if v < 24:
        return f"{v:g} h"
    d = v / 24
    return f"{d:g} d"


def _pend(stage: int, lang: str) -> str:
    return f"{t('pending', lang)} {stage} · {stage_name(stage, lang)}"


def _ready(st: PanelState, region: str) -> bool:
    return st.stage >= REGION_STAGE[region]


# ---------------------------------------------------------------------------- header + track
def _header(c: Canvas, st: PanelState) -> None:
    p, lang = c.p, st.lang
    c.text(30, 24, t("brand", lang), size=12.5, weight=700, spacing=1.2, fill=p.muted)
    c.text(30, 47, st.title, size=19, weight=700)
    if st.fictional:
        c.text(30, 63, t("fiction", lang), size=11, italic=True, fill=p.muted)
    name = stage_name(st.stage, lang)
    c.text(
        1070,
        30,
        f"{t('stage', lang)} {st.stage} {t('of', lang)} 8 · {name}",
        size=19,
        weight=700,
        anchor="end",
        fill=p.accent,
    )
    c.text(
        1070,
        50,
        f"{t('period', lang)}: {st.period} · {t('archetype', lang)}: {st.archetype}",
        size=11.5,
        anchor="end",
        fill=p.muted,
    )
    c.text(
        1070,
        64,
        f"{t('snapshot', lang)} {st.case_id}#{st.stage} · {st.digest[:12]}",
        size=11,
        anchor="end",
        fill=p.muted,
    )
    c.line(30, 70, 1070, 70, stroke=p.rule, sw=1)


def _phase_bar(c: Canvas, lang: str, x0: float, step: float, y: float) -> None:
    """Coloured, labelled segment per macro-phase above the stage track (stage 7 is split in half)."""
    p = c.p
    edges = {
        1: (30, x0 + step / 2),
        2: (x0 + step / 2, x0 + step * 1.5),
        3: (x0 + step * 1.5, x0 + step * 6),
        4: (x0 + step * 6, 1070),
    }
    for ph, (a, b) in edges.items():
        c.rect(a + 1, y, b - a - 2, 11, fill=p.phases[ph - 1], rx=2)
        c.text(a + 7, y + 8.6, f"{t('phase', lang)} {ph}", size=8.5, weight=700, spacing=0.8, fill=p.paper)


def _track(c: Canvas, st: PanelState) -> None:
    p, lang = c.p, st.lang
    y = 100
    x0, x1 = 70, 1030
    step = (x1 - x0) / 7
    _phase_bar(c, lang, x0, step, 72)
    c.line(x0, y, x0 + step * (st.stage - 1), y, stroke=p.ink, sw=3)
    c.line(x0 + step * (st.stage - 1), y, x1, y, stroke=p.rule, sw=3)
    for i in range(1, 9):
        x = x0 + step * (i - 1)
        # every station carries a ring in its phase colour (split at stage 7); fainter for stages not reached
        c.phase_ring(x, y, 15.5, STAGE_PHASE[i], sw=2.6, opacity=None if i <= st.stage else 0.5)
        if i < st.stage:
            c.circle(x, y, 11, fill=p.ink, stroke=p.ink)
            c.text(x, y + 4.5, str(i), size=12, weight=700, anchor="middle", fill=p.paper)
        elif i == st.stage:
            c.circle(x, y, 21, stroke=p.accent, sw=2)
            c.circle(x, y, 11, fill=p.accent, stroke=p.accent)
            c.text(x, y + 4.5, str(i), size=12, weight=700, anchor="middle", fill=p.paper)
        else:
            c.circle(x, y, 11, fill=p.paper, stroke=p.muted, sw=1.3)
            c.text(x, y + 4.5, str(i), size=12, weight=600, anchor="middle", fill=p.muted)
        c.text(
            x,
            y + 30,
            stage_name(i, lang),
            size=12,
            weight=700 if i == st.stage else 500,
            anchor="middle",
            fill=p.ink if i <= st.stage else p.muted,
        )
        c.text(x, y + 44, "§ " + STAGES[i - 1][2], size=10, anchor="middle", fill=p.muted)


# ---------------------------------------------------------------------------- 2 catalyst
def _catalyst(c: Canvas, st: PanelState, x: float, y: float, w: float, h: float) -> None:
    lang = st.lang
    if not (_ready(st, "catalyst") and st.catalyst):
        c.frame(x, y, w, h, t("r_catalyst", lang), number="R1", pending=_pend(1, lang))
        return
    c.frame(x, y, w, h, t("r_catalyst", lang), number="R1")
    ct: CatalystTrace = st.catalyst
    p = c.p
    gx0, gx1, gy0, gy1 = x + 46, x + w - 44, y + 40, y + h - 66
    vals = [*ct.observations, ct.baseline, *ct.lower_bounds]
    lo = math.log10(max(min(v for v in vals if v > 0) / 2, 0.1))
    hi = math.log10(max(vals) * 1.6)

    def yv(v: float) -> float:
        return gy1 - (math.log10(max(v, 1e-6)) - lo) / (hi - lo) * (gy1 - gy0)

    edges = [10**lo, *ct.lower_bounds, 10**hi]
    for b in range(5):
        ya, yb = yv(edges[b + 1]), yv(edges[b])
        c.rect(gx0, ya, gx1 - gx0, yb - ya, fill=p.bands[b], opacity=0.55)
        c.text(gx0 - 6, (ya + yb) / 2 + 4, f"B{b + 1}", size=11, weight=700, anchor="end")
    for bound in ct.lower_bounds:
        c.line(gx0, yv(bound), gx1, yv(bound), stroke=p.ink, sw=0.6, dash="3 3")
        c.text(gx1 + 4, yv(bound) + 4, _hours(bound, lang), size=10, fill=p.muted)
    c.line(gx0, yv(ct.baseline), gx1, yv(ct.baseline), stroke=p.muted, sw=1.6)
    c.text(gx0 + 4, yv(ct.baseline) - 5, f"{t('baseline', lang)} {_hours(ct.baseline, lang)}", size=10.5, fill=p.muted)
    n = len(ct.observations)
    xs = [gx0 + (i + 0.5) * (gx1 - gx0) / n for i in range(n)]
    pts = " ".join(f"{xx:.1f},{yv(v):.1f}" for xx, v in zip(xs, ct.observations, strict=False))
    c.add(f'<polyline points="{pts}" fill="none" stroke="{p.ink}" stroke-width="1.6"/>')
    wk = "w" if lang == "en" else "s"
    for i, (xx, v) in enumerate(zip(xs, ct.observations, strict=False)):
        band = ct.obs_bands[i]
        c.circle(xx, yv(v), 6, fill=p.bands[band - 1], stroke=p.ink, sw=1.4)
        c.text(xx, gy1 + 15, f"{wk}{i + 1}", size=10.5, anchor="middle", fill=p.muted)
    if ct.fired_at is not None:
        xx, v = xs[ct.fired_at], ct.observations[ct.fired_at]
        c.circle(xx, yv(v), 11, stroke=p.accent, sw=2.2)
        c.text(xx - 12, yv(v) - 14, f"{t('fired', lang)} ({ct.rule})", size=11, weight=700, anchor="end", fill=p.accent)
    c.para(x + 12, gy1 + 34, f"{ct.indicator} · {t('log', lang)}", w - 24, size=10.5, fill=p.muted, max_lines=2)


# ---------------------------------------------------------------------------- 3 sizing gauges
def _gauge(c: Canvas, g: Gauge, gx: float, gy: float, lang: str) -> None:
    p = c.p
    if g.hybrid:
        c.diamond(gx + 7, gy + 9, 7, fill=p.accent, stroke=p.accent)
        c.text(gx + 20, gy + 14, f"{g.problem_id} · {g.label}", size=14, weight=700)
        sub = f"{ROOT[g.root_cause][lang]} · {t('hybrid', lang)} {' × '.join(g.parents)}"
    else:
        c.text(gx, gy + 14, f"{g.problem_id} · {g.label}", size=14, weight=700)
        sub = f"{ROOT[g.root_cause][lang]} · {t('root', lang)}"
    if g.provisional:
        sub = t("provisional", lang)
    c.text(gx, gy + 30, sub, size=11.5, fill=p.accent if g.hybrid else p.muted, italic=g.provisional)
    lx, sx, cw, ch, gap = gx, gx + 74, 22, 16, 2
    ry = gy + 40
    dash = "3 2" if g.provisional else None
    for i, m in enumerate(MEAS):
        yy = ry + i * 21 + (5 if i >= 2 else 0)
        c.text(lx, yy + 12.5, MEASURES[m][lang], size=11.5, fill=p.ink)
        b = g.base_bands[m]
        for k in range(1, 6):
            c.band_cell(sx + (k - 1) * (cw + gap), yy, cw, ch, k, filled=k <= b, secondary=m in SECONDARY, dash=dash)
        c.text(sx + 5 * (cw + gap) + 4, yy + 12.5, f"B{b}", size=11.5, weight=700)
    c.line(lx, ry + 2 * 21 + 1.5, sx + 5 * (cw + gap), ry + 2 * 21 + 1.5, stroke=p.rule, sw=0.8, dash="2 2")
    if g.provisional:
        return
    # composite = max; drivers outlined
    cy = ry + 5 * 21 + 12
    c.line(lx, cy - 6, sx + 5 * (cw + gap) + 26, cy - 6, stroke=p.rule, sw=1)
    c.text(lx, cy + 12.5, f"{t('composite', lang)}", size=11.5, weight=700)
    for k in range(1, 6):
        c.band_cell(sx + (k - 1) * (cw + gap), cy, cw, ch, k, filled=k <= g.composite)
    c.text(sx + 5 * (cw + gap) + 4, cy + 12.5, f"B{g.composite}", size=11.5, weight=700)
    # effective = composite moved up whole categories; steps shown on the scale itself
    ey = cy + 26
    c.text(lx, ey + 13, f"{t('effective', lang)}", size=11.5, weight=700)
    steps: list[str] = []
    if g.escalation_deferred:
        steps.append(t("deferred", lang))
    for k in range(1, 6):
        x = sx + (k - 1) * (cw + gap)
        if k <= g.composite:
            c.band_cell(x, ey, cw, ch + 2, k, filled=True)
        elif k <= g.effective:
            c.band_cell(x, ey, cw, ch + 2, k, filled=True, outline=p.accent)
            c.text(x + cw / 2, ey + ch + 13, "+1", size=10.5, weight=700, anchor="middle", fill=p.accent)
        else:
            c.band_cell(x, ey, cw, ch + 2, k, filled=False)
    if g.escalation_step:
        steps.append(f"+{g.escalation_step} {t('esc', lang)}")
    if g.convergence:
        steps.append(f"+{g.convergence} {t('conv', lang)}")
    if g.floor_applied:
        fx = sx + 3 * (cw + gap) - 1
        c.line(fx, ey - 4, fx, ey + ch + 6, stroke=p.accent, sw=2.4)
        steps.append(t("floor", lang))
    if g.composite + g.escalation_step + g.convergence > g.effective and g.effective == 5:
        steps.append(f"{t('cap', lang)} B5")
    capx = sx + 5 * (cw + gap) - 1
    c.line(capx, ey - 4, capx, ey + ch + 6, stroke=p.ink, sw=2.4)
    c.text(capx + 5, ey + 13, f"B{g.effective}", size=13, weight=800, fill=p.accent if g.effective >= 4 else p.ink)
    # one line, so a long chain of steps never spills below the region (cap stated as "≤ B5")
    c.para(lx, ey + ch + 26, " · ".join(steps) if steps else "+0", 240, size=9.2, fill=p.muted, max_lines=1, lh=1.15)


def _recognition_card(c: Canvas, r: Any, x: float, y: float, w: float, lang: str, full: bool = True) -> None:
    """Stage 2 card (Section 2.5, SOP-02): located, owned, hypothesis, provisional sizing in ranges."""
    p = c.p
    # glyph: the stone has touched the water — the epicenter and its first ring; zones not yet mapped
    gx, gy = x + 14, y + 13
    for rr, dash in ((17, "2 3"), (11.5, "2 3")):
        c.circle(gx, gy, rr, stroke=p.rule, sw=1, dash=dash)
    c.circle(gx, gy, 6.5, stroke=p.ink, sw=1.3)
    c.circle(gx, gy, 3, fill=p.ink)
    c.text(x + 38, y + 12, f"{r.problem_id} · {r.label}", size=13, weight=700)
    c.text(x + 38, y + 26, f"{r.unit} · {t('rc_layer', lang)} {r.layer}", size=10, fill=p.muted)
    yy = y + 44
    c.lamp(x + 8, yy - 4, 6, True if r.owner_signed else None)
    c.text(x + 20, yy, f"{t('rc_owner', lang)}: {r.owner} ✎", size=10.5)
    c.text(x + w - 4, yy, t("rc_signed", lang), size=9.5, anchor="end", fill=p.muted)
    yy += 18
    c.text(x + 2, yy + 1, t("rc_hyp", lang), size=9.5, weight=700, fill=p.muted)
    cx = x + 62
    for key in ("technical", "human", "process", "structural"):
        name = ROOT[key][lang]
        cw = 12 + 5.6 * len(name)
        chosen = key == r.hypothesis
        c.rect(
            cx,
            yy - 10,
            cw,
            15,
            fill=p.paper,
            stroke=p.ink if chosen else p.rule,
            sw=1.4 if chosen else 1,
            rx=7,
            dash="3 2" if chosen else None,
        )
        c.text(
            cx + cw / 2,
            yy + 1,
            name,
            size=9.5,
            weight=700 if chosen else 400,
            anchor="middle",
            fill=p.ink if chosen else p.muted,
        )
        cx += cw + 4
    c.text(x + 62, yy + 15, t("rc_confirm", lang), size=9, italic=True, fill=p.muted)
    yy += 30
    cell, gap, x0 = 18, 3, x + 80
    rows = [
        (MEASURES[m][lang], r.ranges[m], m in SECONDARY) for m in ("time", "cost", "impact", "reach", "reversibility")
    ]
    rows.append((t("composite", lang), r.composite, False))
    for k, (name, (lo, li, hi), sec) in enumerate(rows):
        comp = k == len(rows) - 1
        if comp:
            c.line(x + 2, yy - 9, x0 + 5 * (cell + gap) + 40, yy - 9, stroke=p.rule)
            yy += 3
        c.text(x + 2, yy, name, size=10, weight=700 if comp else 400, italic=sec)
        for b in range(1, 6):
            c.rect(x0 + (b - 1) * (cell + gap), yy - 9, cell, 11, fill=p.paper, stroke=p.rule, sw=0.8, dash="2 2")
        cxl = x0 + (lo - 1) * (cell + gap) + cell / 2
        cxh = x0 + (hi - 1) * (cell + gap) + cell / 2
        if hi > lo:
            c.line(cxl, yy - 3.5, cxh, yy - 3.5, stroke=p.ink, sw=1.8)
            for xx in (cxl, cxh):
                c.line(xx, yy - 7.5, xx, yy + 0.5, stroke=p.ink, sw=1.6)
        cxi = x0 + (li - 1) * (cell + gap) + cell / 2
        c.circle(cxi, yy - 3.5, 4.6, fill=p.bands[li - 1], stroke=p.ink, sw=1.3)
        lab = f"B{li}" if hi == lo else f"B{lo}–B{hi}"
        tail = f" · {t('rc_measured', lang)}" if hi == lo and not comp else ""
        c.text(x0 + 5 * (cell + gap) + 4, yy, lab + tail, size=10, weight=700 if comp else 400)
        yy += 14
    yy += 2
    c.text(x + 2, yy, t("rc_effective", lang), size=9, italic=True, fill=p.muted)
    yy += 14
    yy = c.para(
        x + 2,
        yy,
        f"{t('rc_actions', lang)}: {r.actions} ({t('rc_involv', lang)} {r.involvement}).",
        w - 6,
        size=9.5,
        lh=1.25,
        max_lines=3,
        fill=p.ink,
    )
    yy = c.para(
        x + 2,
        yy + 1,
        f"{t('rc_missing', lang)}: {r.missing}.",
        w - 6,
        size=9.5,
        lh=1.25,
        max_lines=2,
        fill=p.muted,
        italic=True,
    )
    c.diamond(x + 7, yy + 1, 4.5, fill=p.paper, stroke=p.muted, sw=1.2)
    c.text(x + 16, yy + 4.5, t("rc_crit_yes" if r.critical else "rc_crit_no", lang), size=9.5, fill=p.muted)


def _sizing(c: Canvas, st: PanelState, x: float, y: float, w: float, h: float, slots: int = 3) -> None:
    lang = st.lang
    if _ready(st, "sizing") and st.recognition and not st.gauges:
        c.frame(x, y, w, h, t("r_sizing", lang), number="R2")
        c.text(x + w - 14, y + 22, t("provisional", lang), size=11, italic=True, anchor="end", fill=c.p.muted)
        n = len(st.recognition)
        cw = (w - 28 - 14 * (n - 1)) / n
        for i, r in enumerate(st.recognition):
            if i:
                c.line(x + 14 + i * (cw + 14) - 7, y + 38, x + 14 + i * (cw + 14) - 7, y + h - 10, stroke=c.p.rule)
            _recognition_card(c, r, x + 14 + i * (cw + 14), y + 40, cw, lang, full=h >= 290)
        return
    if not (_ready(st, "sizing") and st.gauges):
        c.frame(x, y, w, h, t("r_sizing", lang), number="R2", pending=_pend(2, lang))
        return
    c.frame(x, y, w, h, t("r_sizing", lang), number="R2")
    gw = (w - 24) / slots
    for i in range(slots):
        gx = x + 14 + i * gw
        if i < len(st.gauges):
            _gauge(c, st.gauges[i], gx, y + 36, lang)
        else:
            c.rect(gx, y + 40, gw - 16, h - 52, stroke=c.p.rule, dash="4 4", rx=6)
            for k, key in enumerate(("hyb_slot1", "hyb_slot2", "hyb_slot3")):
                c.text(
                    gx + (gw - 16) / 2,
                    y + h / 2 - 10 + 20 * k,
                    t(key, lang),
                    size=12,
                    anchor="middle",
                    italic=k > 0,
                    weight=700 if k == 0 else 400,
                    fill=c.p.muted,
                )
        if i:
            c.line(gx - 8, y + 40, gx - 8, y + h - 12, stroke=c.p.rule, sw=1)


# ---------------------------------------------------------------------------- 4 wave map
def _waves(c: Canvas, st: PanelState, x: float, y: float, w: float, h: float) -> None:
    lang = st.lang
    if not (_ready(st, "waves") and len(st.waves) >= 1):
        c.frame(x, y, w, h, t("r_waves", lang), number="R3", pending=_pend(4, lang))
        return
    c.frame(x, y, w, h, t("r_waves", lang), number="R3")
    p = c.p
    waves: list[WaveView] = list(st.waves[:2])
    gate: GateView | None = st.gates[0] if st.gates else None
    mx0, mx1, my0, my1 = x + 10, x + 300, y + 34, y + h - 8
    R = (24.0, 48.0, 74.0)
    if len(waves) == 2:
        a, b = waves
        near_a, near_b = set(a.direct) | set(a.adjacent), set(b.direct) | set(b.adjacent)
        all_a, all_b = near_a | set(a.peripheral), near_b | set(b.peripheral)
        d = 55.0 if set(a.direct) & set(b.direct) else 105.0 if near_a & near_b else 140.0 if all_a & all_b else 170.0
    else:
        d = 0.0
    s = min(1.0, (mx1 - mx0 - 8) / (d + 2 * R[2]), (my1 - my0 - 6) / (2 * R[2]))
    r = [v * s for v in R]
    cy = (my0 + my1) / 2
    cx = (mx0 + mx1) / 2
    centers = [cx - d * s / 2, cx + d * s / 2] if len(waves) == 2 else [cx]
    styles = ((2, None, 0.55), (1, "6 4", 0.6), (0, "2 3", 0.7))  # (band index, dash, opacity) outer→inner
    for ring, (_bi, dash, op) in zip((2, 1, 0), styles, strict=True):
        for ccx in centers:
            c.circle(
                ccx,
                cy,
                r[ring],
                fill=p.bands[2 - ring],
                stroke=p.ink,
                sw=1,
                dash=dash if ring else None,
                opacity=op if ring < 2 else 0.45,
            )
    for wv, ccx in zip(waves, centers, strict=False):
        c.circle(ccx, cy, 4, fill=p.ink)
        c.text(ccx, cy + 18, wv.wave_id, size=15, weight=800, anchor="middle")
    if gate and gate.outcome == "collision" and len(centers) == 2:
        c.diamond(cx, cy - 2, 11, fill=p.accent, stroke=p.paper, sw=2)
        if gate.hybrid_id:
            c.text(cx, cy - 18, gate.hybrid_id, size=15, weight=800, anchor="middle", fill=p.accent)
    tx, tw = x + 312, w - 324
    yy = y + 46
    for name, dash in ((t("direct", lang), None), (t("adjacent", lang), "6 4"), (t("peripheral", lang), "2 3")):
        c.line(tx, yy - 4, tx + 26, yy - 4, stroke=p.ink, sw=1.4, dash=dash)
        c.text(tx + 32, yy, name, size=11, fill=p.muted)
        yy += 16
    yy += 6
    if len(waves) == 2:
        a, b = waves
        shared = sorted((set(a.direct) | set(a.adjacent)) & (set(b.direct) | set(b.adjacent)))
        c.text(tx, yy, t("shared_zone", lang), size=11.5, weight=700)
        yy = c.para(tx, yy + 15, ", ".join(shared) if shared else t("none", lang), tw, size=11, max_lines=4)
        per = sorted((set(a.peripheral) & set(b.peripheral)) - set(shared))
        if per:
            yy = c.para(
                tx, yy + 2, f"{t('peripheral', lang)}: {', '.join(per)}", tw, size=11, fill=p.muted, max_lines=2
            )
    else:
        wv = waves[0]
        c.para(tx, yy, f"{t('direct', lang)}: {', '.join(wv.direct)}", tw, size=11, max_lines=4)


# ---------------------------------------------------------------------------- 5 gate
def _gate(c: Canvas, st: PanelState, x: float, y: float, w: float, h: float) -> None:
    lang = st.lang
    if not (_ready(st, "gate") and st.gates):
        c.frame(x, y, w, h, t("r_gate", lang), number="R4", pending=_pend(5, lang))
        return
    c.frame(x, y, w, h, t("r_gate", lang), number="R4")
    p = c.p
    g = st.gates[0]
    c.text(x + 16, y + 52, f"{g.pair[0]} × {g.pair[1]}", size=16, weight=800)
    ly = y + 92
    xs = [x + 50 + i * 88 for i in range(4)]
    c.line(xs[0], ly, xs[-1], ly, stroke=p.rule, sw=3)
    for i, (lx, state) in enumerate(zip(xs, g.lamps, strict=False)):
        c.lamp(lx, ly, 17, state)
        c.text(lx, ly + 34, t(f"c{i + 1}", lang), size=11.5, weight=600, anchor="middle")
    ox = x + w - 120
    c.line(xs[-1] + 20, ly, ox - 6, ly, stroke=p.ink, sw=1.4, marker="arrow")
    col = p.accent if g.outcome == "collision" else p.ink
    c.rect(ox, ly - 26, 108, 52, fill=p.paper, stroke=col, sw=2, rx=6)
    c.text(ox + 54, ly - 4, t(f"o_{g.outcome}", lang), size=13.5, weight=800, anchor="middle", fill=col)
    if g.outcome == "collision" and g.hybrid_id:
        c.text(ox + 54, ly + 14, f"{t('opens', lang)} {g.hybrid_id}", size=11, anchor="middle", fill=col)
    deps = ", ".join(g.shared_dependencies) if g.shared_dependencies else t("none", lang)
    c.text(x + 16, y + h - 36, t("shared_dep", lang), size=11.5, weight=700)
    c.para(x + 16, y + h - 20, deps, w - 32, size=11, max_lines=1)


# ---------------------------------------------------------------------------- 6 response
def _response(c: Canvas, st: PanelState, x: float, y: float, w: float, h: float) -> None:
    lang = st.lang
    if not (_ready(st, "response") and st.responses):
        c.frame(x, y, w, h, t("r_response", lang), number="R5", pending=_pend(7, lang))
        return
    c.frame(x, y, w, h, t("r_response", lang), number="R5")
    p = c.p
    rows: list[ResponseView] = list(st.responses[:3])
    for i, rv in enumerate(rows):
        ry = y + 40 + i * 31
        c.text(x + 16, ry + 15, rv.problem_id, size=14, weight=800)
        deep = rv.mode == "deep"
        c.rect(x + 38, ry + 1, 56, 20, fill=p.ink if deep else p.paper, stroke=p.ink, sw=1.2, rx=10)
        c.text(
            x + 66,
            ry + 15,
            MODES[rv.mode][lang],
            size=11.5,
            weight=700,
            anchor="middle",
            fill=p.paper if deep else p.ink,
        )
        c.para(x + 102, ry + 7, "; ".join(rv.reasons), 146, size=9.5, fill=p.muted, max_lines=3, lh=1.05)
        if rv.required_tier and rv.actual_tier:
            sx = x + 250
            for k in range(1, 6):
                c.band_cell(sx + (k - 1) * 20, ry + 2, 18, 18, k, filled=True, label=str(k))
            rx_ = sx + (rv.required_tier - 1) * 20 + 9
            ax_ = sx + (rv.actual_tier - 1) * 20 + 9
            c.path(f"M{rx_ - 6},{ry - 6} L{rx_ + 6},{ry - 6} L{rx_},{ry + 1} Z", fill=p.accent)
            c.path(f"M{ax_ - 6},{ry + 28} L{ax_ + 6},{ry + 28} L{ax_},{ry + 21} Z", fill=p.ink)
            if rv.actual_tier != rv.required_tier:
                c.line(ax_, ry + 25, rx_, ry + 25, stroke=p.accent, sw=1.6, marker="arrowA")
            c.text(
                sx + 106,
                ry + 10,
                t(f"v_{rv.verdict}", lang),
                size=12,
                weight=800,
                fill=p.accent if rv.verdict != "congruent" else p.ink,
            )
            c.text(
                sx + 106,
                ry + 24,
                f"▲ {t('required', lang)} {rv.required_tier} · ▼ {t('actual', lang)} {rv.actual_tier}",
                size=10,
                fill=p.muted,
            )


# ---------------------------------------------------------------------------- 7 projection
def _project(c: Canvas, st: PanelState, x: float, y: float, w: float, h: float) -> None:
    lang = st.lang
    if not (_ready(st, "project") and (st.scenarios or st.records)):
        c.frame(x, y, w, h, t("r_project", lang), number="R6", pending=_pend(8, lang))
        return
    c.frame(x, y, w, h, t("r_project", lang), number="R6")
    p = c.p
    yy = y + 44
    for sc in st.scenarios[:3]:
        c.text(x + 16, yy + 4, sc.name, size=12, weight=700)
        if sc.band:
            c.band_cell(x + 84, yy - 9, 26, 18, sc.band, filled=True, label=f"B{sc.band}")
        else:
            c.rect(x + 84, yy - 9, 26, 18, stroke=p.muted, dash="3 2")
            c.text(x + 97, yy + 4, "—", size=11, anchor="middle", fill=p.muted)
        c.para(x + 118, yy + 4, sc.note, 200, size=10, max_lines=2, lh=1.15, fill=p.muted)
        yy += 30
    rx = x + w - 182
    c.text(rx, y + 44, t("records", lang), size=11.5, weight=700)
    for i, rec in enumerate(st.records[:4]):
        c.para(rx, y + 60 + i * 22, rec, 170, size=10, max_lines=2, lh=1.1)


# ---------------------------------------------------------------------------- 8 extensions + footer
def _extensions(c: Canvas, st: PanelState, x: float, y: float, w: float, h: float) -> None:
    p, lang = c.p, st.lang
    c.rect(x, y, w, h, fill=p.paper, stroke=p.rule, rx=6, dash="2 3")
    # same badge rule as R1-R6 (ink fill, border outside with a light gap); R7 has no phase, so its border is grey
    c.rect(x + 6, y + h / 2 - 9, 26, 18, fill=p.ink, rx=3)
    c.phase_border(x + 3, y + h / 2 - 12, 32, 24, REGION_PHASE["R7"], sw=2.2)
    c.text(x + 19, y + h / 2 + 4, "R7", size=11, weight=700, anchor="middle", fill=p.paper)
    c.text(x + 40, y + h / 2 + 4, t("r_ext", lang).upper(), size=10.5, weight=700, spacing=0.6, fill=p.muted)
    if not st.extensions:
        c.text(x + w - 12, y + h / 2 + 4, t("no_ext", lang), size=11, italic=True, anchor="end", fill=p.muted)
        return
    ex = x + 420
    for e in st.extensions[:4]:
        c.add(f'<g transform="translate({ex:.1f},{y + 3:.1f})" data-extension="{esc(e.name)}">{e.svg}</g>')
        ex += 155


def _footer(c: Canvas, st: PanelState, y: float = 826) -> None:
    p, lang = c.p, st.lang
    x = 30
    c.text(x, y + 4, t("legend_bands", lang), size=10.5, weight=700, fill=p.muted)
    x += 44
    for b in range(1, 6):
        c.band_cell(x, y - 8, 18, 14, b, filled=True, label=str(b))
        x += 20
    c.text(x + 4, y + 4, f"{BANDS[lang][0]} → {BANDS[lang][4]}", size=10, fill=p.muted)
    x += 150
    c.band_cell(x, y - 8, 18, 14, 3, filled=True, secondary=True)
    c.text(x + 24, y + 4, t("legend_sec", lang), size=10, fill=p.muted)
    x += 132
    for state, key in ((True, "met"), (False, "not_met"), (None, "pend")):
        c.lamp(x + 7, y - 1, 7, state)
        c.text(x + 18, y + 4, t(key, lang), size=10, fill=p.muted)
        x += 32 + 6 * len(t(key, lang))
    c.diamond(x + 7, y - 1, 7, fill=p.accent, stroke=p.accent)
    c.text(x + 18, y + 4, t("attention", lang), size=10, fill=p.muted)
    canon = "" if st.ruleset_canonical else f" · {t('noncanon', lang)}"
    c.text(
        1070,
        y + 20,
        f"{t('generated', lang)} {st.software} · {t('ruleset', lang)} {st.ruleset_id} "
        f"{st.ruleset_sha256[:8]}{canon} · ← {st.prev_digest[:8]}",
        size=9.5,
        anchor="end",
        fill=p.muted,
    )


def render_panel(st: PanelState, theme: Theme | None = None, *, paper: bool = True) -> str:
    """Return the panel as an SVG document (1100 x 850 user units, fitted to the chosen paper)."""
    th = (theme or Theme()).with_lang(st.lang)
    c = Canvas(
        th,
        VIEW_W,
        VIEW_H,
        title=f"{t('brand', st.lang)} — {st.title} — {t('stage', st.lang)} {st.stage}",
        desc=f"digest {st.digest}",
    )
    _header(c, st)
    _track(c, st)
    _catalyst(c, st, 30, 150, 318, 266)
    _sizing(c, st, 360, 150, 710, 266)
    _waves(c, st, 30, 426, 510, 200)
    _gate(c, st, 552, 426, 518, 200)
    _response(c, st, 30, 636, 510, 136)
    _project(c, st, 552, 636, 518, 136)
    _extensions(c, st, 30, 782, 1040, 28)
    _footer(c, st)
    return c.svg(paper=paper)


# ---------------------------------------------------------------------------- focus view
# The archive sheet above keeps every region in a fixed place, so that printed sheets compare like
# successive readings of one gauge (Annex B.1). The focus view is a second rendering of the same
# snapshot for figures in running text: the region worked at the current stage is enlarged, finished
# regions shrink to a line each and regions still to come are only hinted at. Same data, same digest.
REGIONS: tuple[tuple[str, str, str, object, float, float], ...] = (
    ("catalyst", "R1", "r_catalyst", _catalyst, 318, 266),
    ("sizing", "R2", "r_sizing", _sizing, 710, 266),
    ("waves", "R3", "r_waves", _waves, 510, 200),
    ("gate", "R4", "r_gate", _gate, 518, 200),
    ("response", "R5", "r_response", _response, 510, 136),
    ("project", "R6", "r_project", _project, 518, 136),
)
FOCUS: dict[int, str] = {
    1: "catalyst",
    2: "sizing",
    3: "sizing",
    4: "waves",
    5: "gate",
    6: "sizing",
    7: "response",
    8: "project",
}


def _chip(c: Canvas, x: float, y: float, badge: str, label: str, state: bool | None) -> float:
    p = c.p
    w = 66 + 6.0 * len(label)
    c.rect(x, y, w, 26, fill=p.panel if state else p.paper, stroke=p.rule, rx=13, dash=None if state else "4 3")
    c.rect(x + 6, y + 4, 26, 18, fill=p.ink if state else p.muted, rx=3)
    c.text(x + 19, y + 17, badge, size=10.5, weight=700, anchor="middle", fill=p.paper)
    c.text(x + 38, y + 17.5, label, size=11, fill=p.ink if state else p.muted, italic=not state)
    c.lamp(x + w - 13, y + 13, 6, True if state else None)
    return w


def render_focus(st: PanelState, theme: Theme | None = None) -> str:
    """Focus view of a snapshot (for figures in running text); see the note above."""
    th = (theme or Theme()).with_lang(st.lang)
    lang = st.lang
    key = FOCUS[st.stage]
    spec = next(r for r in REGIONS if r[0] == key)
    _, _badge, _title, fn, nw, nh = spec
    top = 152
    slots = 3
    if key == "sizing" and st.gauges:
        slots = max(2, len(st.gauges))
        nw = 24 + (nw - 24) * slots / 3
        nh = 286
    elif key == "sizing":
        nh = 318
    scale = min(1040 / nw, 400 / nh)
    fw, fh = nw * scale, nh * scale
    c = Canvas(
        th,
        VIEW_W,
        850,
        title=f"{t('brand', lang)} — {st.title} — {t('stage', lang)} {st.stage}",
        desc=f"digest {st.digest}",
    )
    _header(c, st)
    _track(c, st)
    sub = Canvas(th, nw, nh)
    if key == "sizing":
        _sizing(sub, st, 0, 0, nw, nh, slots=slots)  # stage 2 draws the recognition cards
    else:
        fn(sub, st, 0, 0, nw, nh)  # type: ignore[operator]
    fx = 30 + (1040 - fw) / 2
    c.add(f'<g transform="translate({fx:.1f},{top:.1f}) scale({scale:.4f})">{"".join(sub.parts)}</g>')
    y = top + fh + 16
    done = [r for r in REGIONS if r[0] != key and _ready(st, r[0])]
    pend = [
        (REGION_STAGE[r[0]], r[1], f"{t(r[2], lang)} · {t('stage', lang).lower()} {REGION_STAGE[r[0]]}")
        for r in REGIONS
        if not _ready(st, r[0])
    ]
    if st.stage < 6:
        pend.append((6, "R2", t("hyb_chip", lang)))
    todo = [(b, label) for _, b, label in sorted(pend)]
    rows_all = (("done", [(r[1], t(r[2], lang)) for r in done], True), ("next", todo, False))
    for label_key, rows, state in rows_all:
        if not rows:
            continue
        c.text(30, y + 17.5, t(label_key, lang), size=10.5, weight=700, spacing=0.6, fill=c.p.muted)
        x: float = 130
        for b, label in rows:
            w = 66 + 6.0 * len(label)
            if x + w > 1070:
                x, y = 130, y + 32
            x += _chip(c, x, y, b, label, state) + 8
        y += 34
    c.h = y + 46
    _footer(c, st, y=c.h - 24)
    return c.svg()


__all__ = ["render_focus", "render_panel", "wrap"]
