# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Minimal, dependency-free SVG writer shared by the panel and the document figures."""

from __future__ import annotations

from xml.sax.saxutils import escape

from .theme import PAPER_MM, Theme

CHAR_W = 0.56  # average glyph width as a fraction of the font size (sans-serif); used for wrapping


def esc(s: object) -> str:
    return escape(str(s), {'"': "&quot;"})


def _attrs(**kw: object) -> str:
    out = []
    for k, v in kw.items():
        if v is None:
            continue
        out.append(f'{k.rstrip("_").replace("_", "-")}="{esc(v)}"')
    return " ".join(out)


def wrap(text: str, width: float, size: float) -> list[str]:
    """Greedy word wrap by estimated glyph width."""
    max_chars = max(4, int(width / (size * CHAR_W)))
    lines: list[str] = []
    for para in str(text).split("\n"):
        line = ""
        for word in para.split():
            cand = f"{line} {word}".strip()
            if len(cand) <= max_chars or not line:
                line = cand
            else:
                lines.append(line)
                line = word
        lines.append(line)
    return lines


class Canvas:
    """Accumulates SVG elements in a fixed coordinate system."""

    def __init__(self, theme: Theme, width: float, height: float, *, title: str = "", desc: str = "") -> None:
        self.t = theme
        self.p = theme.palette
        self.w = width
        self.h = height
        self.parts: list[str] = []
        self.defs: list[str] = []
        self.title = title
        self.desc = desc
        self._hatch()

    # ------------------------------------------------------------------ defs
    def _hatch(self) -> None:
        p = self.p
        self.defs.append(
            '<pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            f'<line x1="0" y1="0" x2="0" y2="6" stroke="{p.paper}" stroke-width="2.2" stroke-opacity="0.85"/></pattern>'
        )
        self.defs.append(
            '<pattern id="lens" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(-45)">'
            f'<line x1="0" y1="0" x2="0" y2="7" stroke="{p.accent}" stroke-width="1.4" stroke-opacity="0.55"/></pattern>'
        )
        self.defs.append(
            '<marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
            f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{p.ink}"/></marker>'
        )
        self.defs.append(
            '<marker id="arrowA" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
            f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{p.accent}"/></marker>'
        )

    # ------------------------------------------------------------- primitives
    def add(self, raw: str) -> None:
        self.parts.append(raw)

    def rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        *,
        fill: str | None = None,
        stroke: str | None = None,
        sw: float = 1,
        rx: float = 0,
        dash: str | None = None,
        opacity: float | None = None,
    ) -> None:
        self.add(
            f"<rect {_attrs(x=f'{x:.1f}', y=f'{y:.1f}', width=f'{w:.1f}', height=f'{h:.1f}', rx=rx, fill=fill or 'none', stroke=stroke, stroke_width=sw if stroke else None, stroke_dasharray=dash, opacity=opacity)}/>"
        )

    def line(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        *,
        stroke: str | None = None,
        sw: float = 1,
        dash: str | None = None,
        marker: str | None = None,
    ) -> None:
        self.add(
            f"<line {_attrs(x1=f'{x1:.1f}', y1=f'{y1:.1f}', x2=f'{x2:.1f}', y2=f'{y2:.1f}', stroke=stroke or self.p.ink, stroke_width=sw, stroke_dasharray=dash, marker_end=f'url(#{marker})' if marker else None)}/>"
        )

    def path(
        self,
        d: str,
        *,
        fill: str = "none",
        stroke: str | None = None,
        sw: float = 1,
        dash: str | None = None,
        marker: str | None = None,
    ) -> None:
        self.add(
            f"<path {_attrs(d=d, fill=fill, stroke=stroke, stroke_width=sw if stroke else None, stroke_dasharray=dash, marker_end=f'url(#{marker})' if marker else None)}/>"
        )

    def circle(
        self,
        cx: float,
        cy: float,
        r: float,
        *,
        fill: str | None = None,
        stroke: str | None = None,
        sw: float = 1,
        dash: str | None = None,
        opacity: float | None = None,
    ) -> None:
        self.add(
            f"<circle {_attrs(cx=f'{cx:.1f}', cy=f'{cy:.1f}', r=f'{r:.1f}', fill=fill or 'none', stroke=stroke, stroke_width=sw if stroke else None, stroke_dasharray=dash, fill_opacity=opacity)}/>"
        )

    def text(
        self,
        x: float,
        y: float,
        s: object,
        *,
        size: float = 13,
        weight: int | str = 400,
        fill: str | None = None,
        anchor: str = "start",
        italic: bool = False,
        spacing: float | None = None,
        baseline: str | None = None,
    ) -> None:
        self.add(
            f"<text {_attrs(x=f'{x:.1f}', y=f'{y:.1f}', font_size=size, font_weight=weight, fill=fill or self.p.ink, text_anchor=anchor, font_style='italic' if italic else None, letter_spacing=spacing, dominant_baseline=baseline)}>{esc(s)}</text>"
        )

    def para(
        self,
        x: float,
        y: float,
        s: str,
        width: float,
        *,
        size: float = 12,
        lh: float = 1.3,
        max_lines: int = 99,
        **kw: object,
    ) -> float:
        """Wrapped text; returns the y below the last line."""
        lines = wrap(s, width, size)
        if len(lines) > max_lines:
            lines = [*lines[: max_lines - 1], lines[max_lines - 1].rstrip(".,;") + "…"]
        for i, ln in enumerate(lines):
            self.text(x, y + i * size * lh, ln, size=size, **kw)  # type: ignore[arg-type]
        return y + len(lines) * size * lh

    def check(self, cx: float, cy: float, r: float, color: str) -> None:
        self.path(
            f"M{cx - r * 0.45:.1f},{cy:.1f} L{cx - r * 0.1:.1f},{cy + r * 0.38:.1f} L{cx + r * 0.5:.1f},{cy - r * 0.38:.1f}",
            stroke=color,
            sw=max(1.6, r * 0.22),
        )

    def cross(self, cx: float, cy: float, r: float, color: str) -> None:
        k = r * 0.4
        self.path(
            f"M{cx - k:.1f},{cy - k:.1f} L{cx + k:.1f},{cy + k:.1f} M{cx + k:.1f},{cy - k:.1f} L{cx - k:.1f},{cy + k:.1f}",
            stroke=color,
            sw=max(1.5, r * 0.18),
        )

    def lamp(self, cx: float, cy: float, r: float, state: bool | None) -> None:
        """Criterion lamp: True met (filled, check), False not met (open, cross), None pending (dashed)."""
        p = self.p
        if state is True:
            self.circle(cx, cy, r, fill=p.ink, stroke=p.ink, sw=1.5)
            self.check(cx, cy, r, p.paper)
        elif state is False:
            self.circle(cx, cy, r, fill=p.paper, stroke=p.ink, sw=1.8)
            self.cross(cx, cy, r, p.ink)
        else:
            self.circle(cx, cy, r, fill=p.paper, stroke=p.muted, sw=1.2, dash="3 3")

    def diamond(self, cx: float, cy: float, r: float, *, fill: str, stroke: str, sw: float = 1.5) -> None:
        self.path(
            f"M{cx:.1f},{cy - r:.1f} L{cx + r:.1f},{cy:.1f} L{cx:.1f},{cy + r:.1f} L{cx - r:.1f},{cy:.1f} Z",
            fill=fill,
            stroke=stroke,
            sw=sw,
        )

    def band_cell(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        band: int,
        *,
        filled: bool,
        secondary: bool = False,
        label: str | None = None,
        outline: str | None = None,
        dash: str | None = None,
    ) -> None:
        p = self.p
        if filled:
            self.rect(
                x, y, w, h, fill=p.bands[band - 1], stroke=outline or p.ink, sw=0.8 if not outline else 1.6, dash=dash
            )
            if secondary:
                self.rect(x, y, w, h, fill="url(#hatch)")
            if label:
                self.text(
                    x + w / 2, y + h / 2 + 4, label, size=11, weight=700, anchor="middle", fill=p.band_text[band - 1]
                )
        else:
            self.rect(x, y, w, h, fill=p.paper, stroke=p.rule, sw=0.8, dash=dash)

    def phase_ring(
        self, cx: float, cy: float, r: float, phases: tuple[int, ...], *, sw: float = 3, opacity: float | None = None
    ) -> None:
        """Ring in the colour of the stage's phase; a transition stage (two phases) gets a split ring,
        left half in the first phase's colour and right half in the second's."""
        cols = [self.p.phases[ph - 1] for ph in phases]
        if len(cols) == 1:
            self.circle(cx, cy, r, stroke=cols[0], sw=sw, opacity=opacity)
            return
        op = f' stroke-opacity="{opacity}"' if opacity is not None else ""
        for col, sweep in ((cols[0], 0), (cols[1], 1)):
            self.add(
                f'<path d="M{cx:.1f},{cy - r:.1f} A{r:.1f},{r:.1f} 0 0 {sweep} {cx:.1f},{cy + r:.1f}" '
                f'fill="none" stroke="{col}" stroke-width="{sw}"{op}/>'
            )

    def phase_border(self, x: float, y: float, w: float, h: float, phases: tuple[int, ...], *, sw: float = 2.5) -> None:
        """Border of a region badge in the colour of the phase in which the region is first filled;
        split for a transition (left/right halves); grey when outside the rule set (no phase)."""
        if not phases:
            self.rect(x, y, w, h, stroke=self.p.muted, sw=sw, rx=3)
            return
        cols = [self.p.phases[ph - 1] for ph in phases]
        if len(cols) == 1:
            self.rect(x, y, w, h, stroke=cols[0], sw=sw, rx=3)
            return
        m = x + w / 2
        self.add(
            f'<path d="M{m:.1f},{y:.1f} L{x:.1f},{y:.1f} L{x:.1f},{y + h:.1f} L{m:.1f},{y + h:.1f}" fill="none" stroke="{cols[0]}" stroke-width="{sw}"/>'
        )
        self.add(
            f'<path d="M{m:.1f},{y:.1f} L{x + w:.1f},{y:.1f} L{x + w:.1f},{y + h:.1f} L{m:.1f},{y + h:.1f}" fill="none" stroke="{cols[1]}" stroke-width="{sw}"/>'
        )

    def frame(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        title: str,
        *,
        number: str | None = None,
        pending: str | None = None,
    ) -> None:
        """A region of the instrument: rounded frame, small-caps title, optional callout number."""
        p = self.p
        self.rect(
            x,
            y,
            w,
            h,
            fill=p.panel if not pending else p.paper,
            stroke=p.rule,
            sw=1,
            rx=8,
            dash="5 4" if pending else None,
        )
        tx = x + 12
        if number:
            # Regions carry a square "R" badge; circles are reserved for the stage track. The badge keeps
            # the ink fill (contrast) and takes a border in the colour of the phase that first fills it.
            from .i18n import REGION_PHASE

            self.rect(x + 8, y + 8, 30, 19, fill=p.ink, rx=3)
            if number in REGION_PHASE:  # outside the badge, with a light gap so the colour reads against paper
                self.phase_border(x + 5, y + 5, 36, 25, REGION_PHASE[number], sw=2.2)
            self.text(x + 23, y + 22, number, size=12, weight=700, anchor="middle", fill=p.paper)
            tx = x + 46
        self.text(tx, y + 22, title.upper(), size=12.5, weight=700, spacing=0.8, fill=p.muted if pending else p.ink)
        if pending:
            self.text(x + w / 2, y + h / 2 + 5, pending, size=13, anchor="middle", fill=p.muted, italic=True)

    # ----------------------------------------------------------------- output
    def svg(self, *, paper: bool = False) -> str:
        size = ""
        if paper:
            mm_w, mm_h = PAPER_MM[self.t.paper]
            size = f'width="{mm_w}mm" height="{mm_h}mm" '
        else:
            size = f'width="{self.w:.0f}" height="{self.h:.0f}" '
        head = (
            f'<svg xmlns="http://www.w3.org/2000/svg" {size}viewBox="0 0 {self.w:.0f} {self.h:.0f}" '
            f'font-family="{esc(self.t.font)}" role="img" lang="{self.t.lang}">'
        )
        meta = f"<title>{esc(self.title)}</title>" + (f"<desc>{esc(self.desc)}</desc>" if self.desc else "")
        bg = f'<rect width="{self.w:.0f}" height="{self.h:.0f}" fill="{self.p.paper}"/>'
        return head + meta + "<defs>" + "".join(self.defs) + "</defs>" + bg + "".join(self.parts) + "</svg>\n"
