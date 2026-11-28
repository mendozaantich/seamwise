# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Presentation settings of the Epicenter Panel.

Everything here is configurable (paper, language, colours, monochrome printing). Nothing here can
change what the panel shows: bands, criteria and verdicts come from the rule set through
`seamwise.panel.build`, and the renderer only draws them (framework v1.7, Annex B)."""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from ..errors import ValidationError

# Paper sizes in millimetres (landscape). The drawing keeps a 1100 x 850 coordinate system and is
# fitted to the sheet, so the layout never changes with the paper.
PAPER_MM: dict[str, tuple[int, int]] = {"letter": (279, 216), "a4": (297, 210)}
VIEW_W, VIEW_H = 1100, 850
LANGS = ("en", "es")


@dataclass(frozen=True)
class Palette:
    ink: str = "#1F3A5F"  # text, lines, filled lamps
    muted: str = "#6B7A8C"  # secondary text, pending frames
    rule: str = "#C9D2DC"  # hairlines, grid
    paper: str = "#FFFFFF"
    panel: str = "#F6F8FA"  # region background
    accent: str = "#B3261E"  # attention: current stage, hybrid, under-reaction (always paired with a shape)
    # Band ramp: monotone in lightness, so it survives grayscale printing (B1 lightest, B5 darkest).
    bands: tuple[str, str, str, str, str] = ("#EEF2F7", "#C9D6E6", "#8FA7C4", "#4F6F96", "#1F3A5F")
    band_text: tuple[str, str, str, str, str] = ("#1F3A5F", "#1F3A5F", "#1F3A5F", "#FFFFFF", "#FFFFFF")
    # Macro-phases 1-4 (stage track and Figure 2). Distinct hues, each always printed with its label,
    # so colour is never the only signal; lightness falls from Phase 1 to Phase 4 for grayscale printing.
    phases: tuple[str, str, str, str] = ("#8DB5A6", "#C49A3A", "#4F6F96", "#5E4B7A")


MONO = Palette(
    ink="#000000",
    muted="#555555",
    rule="#BBBBBB",
    panel="#F4F4F4",
    accent="#000000",
    bands=("#F2F2F2", "#D0D0D0", "#9A9A9A", "#5E5E5E", "#1E1E1E"),
    band_text=("#000000", "#000000", "#000000", "#FFFFFF", "#FFFFFF"),
    phases=("#B5B5B5", "#8C8C8C", "#5E5E5E", "#2E2E2E"),
)


@dataclass(frozen=True)
class Theme:
    lang: str = "en"
    paper: str = "letter"
    palette: Palette = field(default_factory=Palette)
    font: str = "Inter, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif"
    mono: bool = False

    def __post_init__(self) -> None:
        if self.lang not in LANGS:
            raise ValidationError(f"lang must be one of {LANGS}")
        if self.paper not in PAPER_MM:
            raise ValidationError(f"paper must be one of {tuple(PAPER_MM)}")
        if self.mono and self.palette != MONO:
            object.__setattr__(self, "palette", MONO)

    def with_lang(self, lang: str) -> Theme:
        return replace(self, lang=lang)
