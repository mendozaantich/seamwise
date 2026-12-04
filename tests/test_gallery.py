# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The committed gallery must be what the code produces today, not what it once produced.

`docs/GALLERY.md` offers its images as evidence of what the software does, to readers who cannot run
it. That claim is only worth something if something checks it: a gallery nobody re-generates is a
statement about the software rather than output of it, which is the shape `docs/adr/0013` governs.

The panels embed the version that drew them, so a release that changes the version fails this test
until the files are regenerated. That is the intended cost, and `RELEASING.md` carries the command."""

from __future__ import annotations

from pathlib import Path

import pytest

from seamwise.cli import main

ROOT = Path(__file__).resolve().parents[1]
GALLERY = ROOT / "docs" / "gallery"
DOC = ROOT / "docs" / "GALLERY.md"
SITE = ROOT / "site" / "index.html"


def _render(out: Path) -> None:
    """Through the CLI, which is what `docs/GALLERY.md` tells a reader to run: comparing against
    anything else would compare the gallery with a path no one takes."""
    for lang in ("en", "es"):
        for argv in (
            ["panel", "render", "--stage", "all", "--lang", lang, "--out", str(out)],
            ["figures", "--lang", lang, "--out", str(out)],
        ):
            assert main(argv) == 0, f"{argv} failed"


@pytest.fixture(scope="module")
def regenerated(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("gallery")
    _render(out)
    return out


def test_the_gallery_holds_exactly_what_the_code_draws(regenerated: Path) -> None:
    fresh = {p.name: p.read_bytes() for p in regenerated.glob("*.svg")}
    stored = {p.name: p.read_bytes() for p in GALLERY.glob("*.svg")}
    assert fresh, "rendering produced nothing"
    missing = sorted(set(fresh) - set(stored))
    extra = sorted(set(stored) - set(fresh))
    drifted = sorted(n for n in set(fresh) & set(stored) if fresh[n] != stored[n])
    assert not (missing or extra or drifted), (
        f"docs/gallery is out of date — missing {missing}, unexpected {extra}, changed {drifted}. "
        "Regenerate it with the commands in docs/GALLERY.md."
    )


def test_every_image_the_gallery_page_offers_exists() -> None:
    """A gallery page is read by people who cannot run the code, so a broken link is the whole failure."""
    import re

    referenced = sorted(set(re.findall(r"gallery/([A-Za-z0-9_.-]+\.svg)", DOC.read_text(encoding="utf-8"))))
    assert referenced, "the gallery page references no images"
    assert [n for n in referenced if not (GALLERY / n).exists()] == []


def test_the_images_survive_a_sanitizing_renderer() -> None:
    """GitHub strips `<style>`, scripts and remote references from an SVG before rendering it. An image
    that carries its colours in a stylesheet renders unstyled there, which is why these must not."""
    for svg in sorted(GALLERY.glob("*.svg")):
        text = svg.read_text(encoding="utf-8")
        for forbidden in ("<style", "<script", "@import", 'href="http', "<foreignObject"):
            assert forbidden not in text, f"{svg.name} contains {forbidden!r}, which a sanitizer removes"


def test_every_image_the_public_page_offers_exists() -> None:
    """`site/index.html` is deployed beside a copy of `docs/gallery`, and it is read by people who
    cannot run the software: an image that 404s fails in their browser, where nobody sees it. The
    workflow repeats this check against the artifact it is about to publish; this one fails first,
    in CI, on the commit that broke it."""
    import re

    referenced = sorted(set(re.findall(r'src="gallery/([A-Za-z0-9_.-]+\.svg)"', SITE.read_text(encoding="utf-8"))))
    assert referenced, "the public page references no images"
    assert [n for n in referenced if not (GALLERY / n).exists()] == []
