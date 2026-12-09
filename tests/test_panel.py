# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Epicenter Panel (Annex B): the drawing shows exactly what the rule set produced, every stage, in
both languages; snapshots chain; the archive detects tampering; extensions cannot touch the method."""

import json
import sys
import xml.etree.ElementTree as ET
from dataclasses import replace

import pytest

from seamwise import ExtensionError, SeamwiseError, ValidationError
from seamwise.cli import main as cli
from seamwise.panel import Theme, counterexample_states, render_focus, render_panel, running_case_states
from seamwise.panel.archive import PanelArchive, verify
from seamwise.panel.extensions import KpiChip, apply_extensions, sanitize
from seamwise.panel.figures import FIGURES

SVG = "{http://www.w3.org/2000/svg}"


def _texts(svg: str) -> str:
    root = ET.fromstring(svg)  # noqa: S314 - our own output
    return " | ".join("".join(t.itertext()) for t in root.iter(f"{SVG}text"))


@pytest.mark.parametrize("lang", ["en", "es"])
def test_eight_stages_chain_and_render(lang):
    states = running_case_states(lang)
    assert [s.stage for s in states] == list(range(1, 9))
    prev = "0" * 64
    for s in states:
        assert s.prev_digest == prev
        prev = s.digest
        svg = render_panel(s, Theme(lang=lang))
        ET.fromstring(svg)  # noqa: S314 - well-formed
        assert s.digest[:12] in svg


def test_panel_values_come_from_the_rules():
    final = running_case_states("en")[-1]
    a, b, c = final.gauges
    assert (a.effective, b.effective, c.effective) == (4, 4, 5)
    assert c.hybrid and c.parents == ("A", "B") and c.root_cause == "process"
    assert (c.escalation_step, c.convergence, c.composite) == (1, 1, 4)
    assert final.gates[0].lamps == (True, True, True, True) and final.gates[0].outcome == "collision"
    assert final.catalyst.rule == "b" and final.catalyst.fired_at == 3
    resp_c = final.responses[2]
    assert (resp_c.required_tier, resp_c.actual_tier, resp_c.verdict) == (5, 2, "under-reaction")
    text = _texts(render_panel(final))
    for needle in ("B5", "Under-reaction", "Collision", "opens hybrid C", "cap B5", "rule fires (b)"):
        assert needle in text


def test_regions_are_pending_before_their_stage():
    first = _texts(render_panel(running_case_states("en")[0]))
    assert "filled at stage 2" in first and "filled at stage 5" in first and "filled at stage 8" in first
    es = _texts(render_panel(running_case_states("es")[0]))
    assert "se completa en la etapa 2 · Reconocer" in es and "Monitorear" in es


def test_counterexamples_on_the_panel():
    st = counterexample_states("en")
    assert st["D"].gates[0].outcome == "co_occurrence"
    assert st["E"].gates[0].outcome == "no_collision"
    assert st["E*"].gates[0].outcome == "collision"


def test_mono_and_paper():
    s = running_case_states("en")[-1]
    mono = render_panel(s, Theme(mono=True, paper="a4"))
    assert 'width="297mm"' in mono and "#B3261E" not in mono
    with pytest.raises(ValidationError):
        Theme(paper="tabloid")
    with pytest.raises(ValidationError):
        Theme(lang="fr")


def test_archive_chain_and_tampering(tmp_path):
    arch = PanelArchive(tmp_path / "a")
    states = running_case_states("en")
    for s in states:
        arch.append(s)
    ok, n, _ = verify(tmp_path / "a")
    assert ok and n == 8
    with pytest.raises(ValidationError):
        arch.append(states[0])  # does not continue the chain
    svg = sorted((tmp_path / "a" / "svg").iterdir())[2]
    svg.write_text(svg.read_text().replace("B4", "B2", 1))
    assert verify(tmp_path / "a")[0] is False


def test_archive_detects_edited_data(tmp_path):
    arch = PanelArchive(tmp_path / "a")
    for s in running_case_states("en")[:3]:
        arch.append(s)
    lines = arch.index.read_text().splitlines()
    e = json.loads(lines[1])
    e["state"]["recognition"][0]["composite"] = [2, 2, 2]
    lines[1] = json.dumps(e)
    arch.index.write_text("\n".join(lines) + "\n")
    assert verify(tmp_path / "a") == (False, 2, "snapshot 2: data does not match its digest")


def test_extensions_are_sanitized_and_read_only():
    s = running_case_states("en")[-1]
    s2 = apply_extensions(s, [KpiChip("k", "collisions")])
    assert s2.extensions[0].name == "k" and "collisions: 1" in s2.extensions[0].svg
    assert s2.digest != s.digest and s2.gauges == s.gauges
    assert "collisions: 1" in render_panel(s2)
    for bad in (
        "<script>alert(1)</script>",
        '<a href="x"><text>x</text></a>',
        '<rect onclick="x"/>',
        '<rect style="fill:url(http://x)"/>',
        "<rect",
        '<image href="x.png"/>',
    ):
        with pytest.raises(ValidationError):
            sanitize(bad)

    class Mutator:
        name = "m"

        def render(self, data, width, height):
            data["gauges"][0]["effective"] = 1  # read-only view: must fail
            return ""

    # Contract changed on 2026-12-09: the read-only view still refuses the write, but what reaches
    # the caller is an `ExtensionError` carrying the original `TypeError` as its cause.
    with pytest.raises(ExtensionError) as exc:
        apply_extensions(s, [Mutator()])
    assert isinstance(exc.value.__cause__, TypeError) and exc.value.extension == "m"
    with pytest.raises(ValidationError):
        apply_extensions(s, [object()])


@pytest.mark.parametrize("lang", ["en", "es"])
def test_all_figures_render(lang):
    for name, fn in FIGURES.items():
        svg = fn(Theme(lang=lang))
        ET.fromstring(svg)  # noqa: S314
        assert len(svg) > 1000, name


def test_state_validation():
    s = running_case_states("en")[0]
    with pytest.raises(ValidationError):
        replace(s, stage=9)


def test_cli_panel(tmp_path, capsys):
    assert cli(["panel", "render", "--stage", "6", "--lang", "es", "--out", str(tmp_path / "p")]) == 0
    assert (tmp_path / "p" / "panel-es-stage6.svg").exists()
    assert cli(["panel", "render", "--stage", "8", "--demo-extension", "--out", str(tmp_path / "p")]) == 0
    assert cli(["panel", "archive", str(tmp_path / "a")]) == 0
    assert cli(["panel", "archive", str(tmp_path / "a")]) == 2
    assert cli(["panel", "verify", str(tmp_path / "a")]) == 0
    (tmp_path / "a" / "panels.jsonl").write_text("{broken\n")
    assert cli(["panel", "verify", str(tmp_path / "a")]) == 5
    assert cli(["figures", "--lang", "es", "--out", str(tmp_path / "f")]) == 0
    assert len(list((tmp_path / "f").iterdir())) == len(FIGURES)
    capsys.readouterr()


def test_focus_view_enlarges_current_region_and_keeps_digest():
    from seamwise.panel import render_focus

    for st in running_case_states("es"):
        svg = render_focus(st)
        assert st.digest in svg  # same snapshot, same digest as the archive sheet
        assert "se completa en la etapa" not in svg  # no empty pending frames in the focus view
    st3 = running_case_states("es")[2]
    text = _texts(render_focus(st3))
    assert "MEDIDORES DE DIMENSIONAMIENTO" in text and "PRÓXIMAS" in text and "Mapa de ondas · etapa 4" in text
    st6 = running_case_states("en")[5]
    assert "Hybrid problem" not in _texts(render_focus(st6))  # hybrid exists at stage 6; no hint chip


def test_regions_use_square_badges_not_stage_circles():
    svg = render_panel(running_case_states("en")[0])
    assert ">R1<" in svg and ">R7<" in svg


def test_stage_track_shows_macro_phases_and_stage_7_transition():
    from seamwise.panel.i18n import STAGE_PHASE

    svg = _texts(render_panel(running_case_states("es")[0]))
    assert all(f"FASE {n}" in svg for n in (1, 2, 3, 4))
    assert STAGE_PHASE[7] == (3, 4) and STAGE_PHASE[6] == (3,) and STAGE_PHASE[8] == (4,)


def test_kanban_board_follows_sop_raci_and_rule_set():
    import json

    from seamwise.panel.board import export, running_case_board
    from seamwise.sop import canonical_pack

    cards = {c.record: c for c in running_case_board("en")}
    assert cards["C"].hybrid and cards["C"].parents == "A+B" and cards["C"].effective_band == 5
    assert cards["A"].effective_band == 4 and cards["D"].stage == 7
    sop06 = next(s for s in canonical_pack().data["sops"] if s["id"] == "SOP-06")
    assert cards["C"].governing_sop == "SOP-06" and sop06["raci"]["A"] == ["sponsor"]
    assert cards["C"].accountable == "Sponsor"
    rows = json.loads(export(list(cards.values()), "json"))
    assert {r["record"] for r in rows} == {"A", "B", "C", "D"}
    assert export(list(cards.values()), "csv").splitlines()[0].startswith("record,title,stage")


def test_stage_2_shows_recognition_with_ranges_containing_confirmed_bands():
    states = running_case_states("es")
    s2, s3 = states[1], states[2]
    assert s2.recognition and not s2.gauges
    for rec, g in zip(s2.recognition, s3.gauges, strict=True):
        assert rec.owner_signed and rec.hypothesis in ("technical", "structural")
        for m, (lo, li, hi) in rec.ranges.items():
            assert lo <= li <= hi and li == g.base_bands[m]  # the likely case is what stage 3 confirms
        assert rec.composite[1] == g.composite
    text = _texts(render_focus(s2))
    assert "Hipótesis" in text and "B2–B4" in text and "se confirma en la etapa 3" in text


def test_dimension_map_uses_position_only():
    from seamwise.panel import Theme
    from seamwise.panel.figures import FIGURES

    svg = FIGURES["dimension_map"](Theme(lang="es"))
    assert "Alcance (extensión)" in svg and "Impacto (profundidad)" in svg
    assert "convergencia primaria (Tabla 3.11)" in svg
    # every case marker has the same size: no bubble encodes a quantity
    import re

    radii = set(re.findall(r'<circle cx="[^"]+" cy="[^"]+" r="([^"]+)" fill="#1F3A5F" stroke="#FFFFFF"', svg))
    assert radii == {"13.0"}


def test_light_ui_uses_running_case_bands_and_prints_labels():
    from seamwise.panel import Theme
    from seamwise.panel.figures import FIGURES

    svg = FIGURES["light_ui"](Theme(lang="es"))
    assert svg.count("Severa · B4") == 4 and svg.count("Significativa · B3") >= 5
    assert "Escalar a Modo Deep" in svg and "Subreacción" in svg


def test_portfolio_figure_shows_order_and_keys():
    from seamwise.panel import Theme
    from seamwise.panel.figures import FIGURES

    svg = FIGURES["portfolio"](Theme(lang="es"))
    assert svg.index("P1 · Inmediata") < svg.index("P2 · Alta")
    assert "brecha de respuesta" in svg and "Cada clave solo desempata" in svg
    assert "Reversibility, then Reach" in FIGURES["portfolio"](Theme(lang="en"))


def test_deep_ui_figure_shows_the_four_matrices_and_closed_gates():
    """Figure of Section 7.2: values come from the running case, and with fewer observations than each
    threshold every statistical gate is closed, so no coefficient is drawn."""
    from seamwise.panel import Theme
    from seamwise.panel.figures import FIGURES

    es = FIGURES["deep_ui"](Theme(lang="es"))
    en = FIGURES["deep_ui"](Theme(lang="en"))
    for svg, closed in ((es, ">cerrada<"), (en, ">closed<")):
        assert svg.count(closed) == 5
        assert "ρ" not in svg and "r =" not in svg
        assert ">27<" in svg and ">B5<" in svg
    assert "SUBREACCIÓN: nivel 2 frente a 5" in es and "UNDER-REACTION: tier 2 against 5" in en
    assert "En resonancia" in es and "B3 · B3 · B4" in es
    assert "colisión detectada" in es and "Reach base band ≥ 4" in en
    mono = FIGURES["deep_ui"](Theme(lang="es", mono=True))
    assert "#B3261E" not in mono


def test_routine_history_matches_the_running_case_text():
    """Running case (Section 2.3): baseline 0.5 days = median of the routine values of the last 90 days,
    i.e. 13 weekly observations, fewer than the calibration minimum sample (3.3)."""
    import statistics

    from seamwise import running_case as rc
    from seamwise.ruleset import canonical

    assert len(rc.ROUTINE_WEEKLY_HOURS) == 13  # 90 days of weekly observations
    assert statistics.median(rc.ROUTINE_WEEKLY_HOURS) == rc.CATALYST.baseline_median == 12.0
    assert len(rc.ROUTINE_WEEKLY_HOURS) < canonical().section("calibration")["min_sample"]


def test_table_1_4_matches_the_panel():
    """Table 1.4 of the document (phase-stage-region correlation): first fill (F) and update (U) of
    regions R1-R6 per stage, derived from
    the running-case states. R3 is updated at stage 6 because the gate names the hybrid on its diamond."""
    import json
    from dataclasses import asdict

    from seamwise.panel import running_case_states
    from seamwise.panel.i18n import REGION_STAGE, STAGE_PHASE

    table_1_4 = {
        1: {"R1": "F"},
        2: {"R2": "F"},
        3: {"R2": "U"},
        4: {"R3": "F"},
        5: {"R4": "F"},
        6: {"R2": "U", "R3": "U", "R4": "U"},
        7: {"R5": "F"},
        8: {"R6": "F"},
    }
    assert STAGE_PHASE == {1: (1,), 2: (2,), 3: (3,), 4: (3,), 5: (3,), 6: (3,), 7: (3, 4), 8: (4,)}
    first = {"R1": "catalyst", "R2": "sizing", "R3": "waves", "R4": "gate", "R5": "response", "R6": "project"}
    for r, key in first.items():
        assert table_1_4[REGION_STAGE[key]][r] == "F"

    def dump(xs):
        return json.dumps([asdict(x) for x in xs], sort_keys=True, default=str)

    def view(s):
        hybrid_letter = s.gates[0].hybrid_id if s.gates else None
        return {
            "R1": json.dumps(asdict(s.catalyst), sort_keys=True, default=str) if s.catalyst else "",
            "R2": dump(s.gauges) + dump(s.recognition),
            "R3": dump(s.waves) + (f"|{hybrid_letter}" if s.waves and hybrid_letter else ""),
            "R4": dump(s.gates),
            "R5": dump(s.responses),
            "R6": dump(s.scenarios) + json.dumps(list(s.records)),
        }

    prev = dict.fromkeys(first, "[]")
    for s in running_case_states("es"):
        cur = view(s)
        got = {}
        for r in first:
            empty_before = prev[r] in ("", "[]", "[][]", "[][]")
            empty_now = cur[r] in ("", "[]", "[][]")
            if not empty_now and empty_before:
                got[r] = "F"
            elif not empty_now and cur[r] != prev[r]:
                got[r] = "U"
        assert got == table_1_4[s.stage], (s.stage, got)
        prev = cur


def test_phase_colour_propagates_to_stages_and_regions():
    """Visual grammar (Section 1.5): square/strip = phase, numbered circle = stage with a ring in its phase
    colour (split at stage 7), R badge = region with a border in the colour of the phase that first fills it."""
    from seamwise.panel import Theme, render_panel, running_case_states
    from seamwise.panel.i18n import REGION_PHASE
    from seamwise.panel.theme import Palette

    assert REGION_PHASE == {"R1": (1,), "R2": (2,), "R3": (3,), "R4": (3,), "R5": (3, 4), "R6": (4,), "R7": ()}
    svg = render_panel(running_case_states("es")[7], Theme(lang="es"))
    for colour in Palette().phases:
        assert svg.count(colour) >= 3  # phase strip, station rings and region badges
    assert "A15.5,15.5 0 0 0" in svg and "A15.5,15.5 0 0 1" in svg  # split ring of stage 7
    # every badge R1-R7 has a border: six in phase colours (R5 split in two paths) and R7 in grey
    grey = Palette().muted
    assert svg.count(f'stroke="{grey}" stroke-width="2.2"') >= 1  # R7


@pytest.mark.parametrize(
    "name,fragment,expected",
    [
        ("nested_1k", "<g>" * 1_000 + "</g>" * 1_000, "nests deeper"),
        ("huge_fragment", "<rect/>" * 3_000_000, "larger than"),
        ("huge_attribute", '<rect id="' + "A" * 5_000_000 + '"/>', "larger than"),
        ("too_many_elements", "<rect/>" * 501, "more than 500"),
        ("long_attribute", '<rect id="' + "A" * 5_000 + '"/>', "longer than"),
    ],
)
def test_the_sanitizer_bounds_what_an_extension_can_return(name, fragment, expected):
    """An extension draws into a slot of 150x22 and its output is not trusted, whoever wrote it. Before
    these bounds a fragment nested a thousand levels deep raised RecursionError out of the parser — the
    sanitizer crashing instead of refusing — and 20 MB of elements was accepted without a murmur."""
    with pytest.raises(ValidationError, match=expected):
        sanitize(fragment)


def test_the_sanitizer_still_accepts_an_ordinary_fragment():
    out = sanitize('<g><rect x="1" y="2" width="10" height="5"/><text x="3" y="4">ok</text></g>')
    assert "<rect" in out and "<text" in out and "xmlns" not in out


# --------------------------------------------------------------------------- the archive boundary
# `verify` runs on an archive somebody else holds, so it answers and never raises on the input it
# exists to judge. Every malformation below used to come out as an untyped exception, an out-of-
# archive read, or -- worse -- as "ok".


def _archive(root, n=3):
    arch = PanelArchive(root)
    for st in running_case_states("en")[:n]:
        arch.append(st)
    return arch


def _rewrite(arch, line_no, mutate):
    """Replace one index line with `mutate` applied to the parsed entry."""
    lines = arch.index.read_text(encoding="utf-8").splitlines()
    entry = json.loads(lines[line_no])
    mutate(entry)
    lines[line_no] = json.dumps(entry, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    arch.index.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _nested_line(levels: int) -> str:
    """Built as text: with `json.dumps` the preparation itself recurses on 3.10 and 3.11."""
    return "[" * levels + "1" + "]" * levels


def test_verify_reports_an_archive_that_is_not_there_and_creates_nothing(tmp_path):
    """It read the index through `PanelArchive`, whose constructor makes `<root>/svg`, so a path
    with a typo in it was created and then passed as an intact chain."""
    ok, n, msg = verify(tmp_path / "typo")
    assert (ok, n) == (False, 0) and "no panel index" in msg
    assert list(tmp_path.iterdir()) == []
    as_file = tmp_path / "not-a-dir"
    as_file.write_text("x", encoding="utf-8")
    assert verify(as_file)[0] is False


@pytest.mark.parametrize("line", ["7", '"x"', "null", "[]", "true", "{}{}", _nested_line(2000), "[" + "1" * 5000 + "]"])
def test_a_line_that_is_not_a_snapshot_is_answered(tmp_path, line):
    arch = _archive(tmp_path / "a")
    lines = arch.index.read_text(encoding="utf-8").splitlines()
    arch.index.write_text("\n".join([lines[0], line, lines[2]]) + "\n", encoding="utf-8")
    assert verify(tmp_path / "a")[0] is False
    with pytest.raises(ValidationError):
        arch.entries()


@pytest.mark.parametrize("missing", ["digest", "state", "prev", "svg", "svg_sha256"])
def test_an_entry_missing_a_field_this_module_reads_is_answered(tmp_path, missing):
    arch = _archive(tmp_path / "a")
    _rewrite(arch, 1, lambda e: e.pop(missing))
    ok, _i, msg = verify(tmp_path / "a")
    assert ok is False and missing in msg


@pytest.mark.parametrize("value", [7, None, ["a"], {"a": 1}, True])
def test_a_drawing_name_that_is_not_a_string_is_answered(tmp_path, value):
    arch = _archive(tmp_path / "a")
    _rewrite(arch, 1, lambda e: e.__setitem__("svg", value))
    assert verify(tmp_path / "a")[0] is False


@pytest.mark.parametrize(
    "name", ["/etc/hostname", "../../../../etc/hostname", "svg/x.svg", "", ".", "..", "a\x00b.svg"]
)
def test_the_verifier_only_reads_inside_the_archive(tmp_path, name):
    """A name joined onto `<root>/svg` with no check made `verify` hash a file elsewhere on the
    machine and answer about that file instead."""
    arch = _archive(tmp_path / "a")
    _rewrite(arch, 1, lambda e: e.__setitem__("svg", name))
    ok, _, msg = verify(tmp_path / "a")
    assert ok is False and "plain file name" in msg


def test_an_unreadable_index_or_drawing_is_answered(tmp_path):
    arch = _archive(tmp_path / "a")
    drawing = sorted((tmp_path / "a" / "svg").iterdir())[0]
    drawing.write_bytes(b"<svg>\xff\xfe</svg>")  # not UTF-8
    assert verify(tmp_path / "a")[0] is False
    arch.index.write_bytes(b'{"seq":1,"svg":"Jos\xe9"}\n')  # index not UTF-8
    assert verify(tmp_path / "a")[0] is False
    arch.index.write_bytes(b"\xef\xbb\xbf" + b'{"seq":1}\n')  # BOM
    assert verify(tmp_path / "a")[0] is False


def test_appending_onto_a_corrupted_index_is_refused_by_name(tmp_path):
    """`append` and `last_digest` read the index through the same place, so a corrupted last line
    was a `TypeError` from subscripting whatever it parsed to."""
    arch = _archive(tmp_path / "a")
    lines = arch.index.read_text(encoding="utf-8").splitlines()
    arch.index.write_text("\n".join([*lines[:2], "7"]) + "\n", encoding="utf-8")
    with pytest.raises(ValidationError):
        arch.last_digest()
    with pytest.raises(ValidationError):
        arch.append(running_case_states("en")[3])


def test_a_blank_line_is_tolerated_but_a_blanked_snapshot_is_not(tmp_path):
    """Skipping a blank line cannot hide a removed snapshot: the next entry's `prev` no longer
    matches. Measured here rather than asserted in a comment."""
    arch = _archive(tmp_path / "a")
    lines = arch.index.read_text(encoding="utf-8").splitlines()
    arch.index.write_text("\n".join([lines[0], "", lines[1], lines[2]]) + "\n", encoding="utf-8")
    assert verify(tmp_path / "a") == (True, 3, verify(tmp_path / "a")[2])
    assert verify(tmp_path / "a")[0] is True
    arch.index.write_text("\n".join([lines[0], "", lines[2]]) + "\n", encoding="utf-8")
    assert verify(tmp_path / "a") == (False, 2, "snapshot 2: chain broken")


@pytest.mark.parametrize("payload", ['"x": "\\udcff"', '"\\udcff": "x"'], ids=["in a value", "in a key"])
def test_a_snapshot_that_cannot_be_encoded_is_answered(tmp_path, payload):
    """The 6 December audit guarded `RecursionError` where the state is hashed and stopped there,
    because that was the case it had measured. A lone surrogate escape walks past every check --
    it parses, `state` is still an object -- and `_sha(_canon(...))` then raised
    `UnicodeEncodeError` out of the verifier on every runtime, with no interpreter dependency."""
    arch = _archive(tmp_path / "a")
    lines = arch.index.read_text(encoding="utf-8").splitlines()
    entry = json.loads(lines[-1])
    entry["state"] = {"prev_digest": entry["prev"], "bad": "placeholder"}
    lines[-1] = json.dumps(entry, sort_keys=True, ensure_ascii=False, separators=(",", ":")).replace(
        '"bad":"placeholder"', payload.replace(": ", ":")
    )
    arch.index.write_text("\n".join(lines) + "\n", encoding="utf-8")
    ok, _n, msg = verify(tmp_path / "a")
    assert ok is False and "not encodable as UTF-8" in msg
    with pytest.raises(ValidationError, match="not encodable as UTF-8"):
        arch.entries()


# --------------------------------------------------------------------------- the extension boundary
# What an extension returns is a third party's output. Measured on 8 December 2026: a `>` inside a
# quoted value let 499 levels past a depth bound of 100, a lone surrogate left the parser as
# UnicodeEncodeError, and a `render` that returned anything but a string left as TypeError.


def test_a_quoted_gt_does_not_hide_nesting_from_the_depth_bound():
    fragment = '<g a="/>">' * 101 + "</g>" * 101
    assert fragment.count('"/>"') == 101  # the fixture carries the shape that fooled the tag scan
    with pytest.raises(ValidationError, match="nests deeper"):
        sanitize(fragment)
    ok = '<g a="/>">' * 100 + "</g>" * 100  # exactly at the bound still passes
    assert sanitize(ok).count("<g") == 100


@pytest.mark.parametrize(
    "fragment",
    ["<text>\ud800</text>", '<rect id="\udfff"/>'],
    ids=["in_text", "in_attribute"],
)
def test_a_lone_surrogate_in_extension_output_is_refused(fragment):
    assert any(0xD800 <= ord(c) <= 0xDFFF for c in fragment)
    with pytest.raises(ValidationError, match="cannot be encoded"):
        sanitize(fragment)


class _Returns:
    def __init__(self, out, name="x"):
        self.name, self.out = name, out

    def render(self, data, width, height):
        return self.out


@pytest.mark.parametrize("out", [None, b"<rect/>", 3], ids=["none", "bytes", "int"])
def test_an_extension_that_returns_no_string_is_refused(out):
    s = running_case_states("en")[-1]
    with pytest.raises(ValidationError, match="must be a string"):
        apply_extensions(s, [_Returns(out)])


def test_an_extension_name_that_cannot_be_encoded_is_refused():
    s = running_case_states("en")[-1]
    with pytest.raises(ValidationError, match="name contains"):
        apply_extensions(s, [_Returns("<rect/>", name="\ud800")])


class _Raises:
    name = "boom"

    def __init__(self, exc):
        self.exc = exc

    def render(self, data, width, height):
        raise self.exc


@pytest.mark.parametrize(
    "exc", [KeyError("gates"), RuntimeError("down"), RecursionError("deep"), ValueError("x")], ids=type
)
def test_what_an_extension_raises_is_typed_at_the_boundary_and_keeps_its_cause(exc):
    """A `KeyError` from a plug-in used to leave seamwise looking exactly like one from seamwise."""
    s = running_case_states("en")[-1]
    with pytest.raises(ExtensionError) as caught:
        apply_extensions(s, [_Raises(exc)])
    assert caught.value.__cause__ is exc and caught.value.extension == "boom"
    assert isinstance(caught.value, SeamwiseError) and not isinstance(caught.value, ValidationError)
    assert type(exc).__name__ in str(caught.value)


def test_an_interrupt_inside_an_extension_is_not_swallowed():
    s = running_case_states("en")[-1]
    with pytest.raises(KeyboardInterrupt):
        apply_extensions(s, [_Raises(KeyboardInterrupt())])


def test_a_failing_extension_has_its_own_exit_code(tmp_path, monkeypatch, capsys):
    from seamwise.panel import extensions

    def broken(self, data, width, height):
        raise KeyError("gates")

    monkeypatch.setattr(extensions.KpiChip, "render", broken)
    assert cli(["panel", "render", "--stage", "8", "--demo-extension", "--out", str(tmp_path / "p")]) == 6
    err = json.loads(capsys.readouterr().err.strip().splitlines()[-1])
    assert err["error"] == "extension" and err["cause"] == "KeyError" and err["extension"] == "collisions"


def test_writing_the_tree_back_out_from_a_deep_stack_is_a_typed_error():
    """`ET.tostring` recurses once per level; the parse does not. Within the depth bound it can only
    run out of stack when the caller is already deep, so the test sweeps the caller's depth and
    requires that, where it does run out, the guard is what answers."""
    fragment = "<g>" * 100 + "</g>" * 100

    def at(n):
        if n > 0:
            return at(n - 1)
        try:
            sanitize(fragment)
        except ValidationError as exc:
            return str(exc)
        except RecursionError:
            return "stack exhausted before the write-back"
        return "ok"

    seen = set()
    for k in range(0, sys.getrecursionlimit(), 5):
        try:
            seen.add(at(k))
        except RecursionError:  # the descent itself ran out, before reaching the sanitizer
            break
    assert "extension output nests too deeply to write back out" in seen
