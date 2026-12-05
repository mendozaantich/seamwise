# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The documentation is checked the way the data boundaries are: by executing what it claims.

An audit on 5 December 2026 ran every command the docs offer in a fresh environment. Of thirty-three,
four did not work as written, and three of those were commands naming input files no document showed
how to build. The cheapest defects in this repository have never been in the engine; they are in the
page a newcomer reads first, where a line that does not work reads as the software being broken.

These tests cover the two classes that audit found, so that neither can return silently."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from seamwise.cli import main

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"

# A release version written into an install or verify command goes stale the day the next release is
# cut, and it goes stale in the one place that is read by someone who did not cut it. `CHANGELOG.md`
# and `PROVENANCE.md` are excluded on purpose: recording which version did what is their whole job.
VERSION_PINNED = re.compile(r"seamwise-\d+\.\d+\.\d+-py3-none-any\.whl")
INSTRUCTIONS = ("README.md", "RELEASING.md", "CONTRIBUTING.md", "SECURITY.md")


@pytest.mark.parametrize("name", INSTRUCTIONS)
def test_instructions_do_not_pin_a_release_version(name: str) -> None:
    text = (ROOT / name).read_text(encoding="utf-8")
    assert VERSION_PINNED.findall(text) == [], (
        f"{name} names a specific wheel; use seamwise-<version>-py3-none-any.whl so it cannot go stale"
    )


def test_the_readme_title_carries_no_version() -> None:
    """It carried `v1.5.1` while the software was 1.6.0 — the first line anyone reads, wrong, and
    wrong again after every release that forgets it. A title without a version cannot be wrong."""
    first = (ROOT / "README.md").read_text(encoding="utf-8").splitlines()[0]
    assert not re.search(r"v?\d+\.\d+\.\d+", first), f"the README title pins a version: {first!r}"


def test_the_shipped_examples_match_their_schemas() -> None:
    jsonschema = pytest.importorskip("jsonschema")
    for example, schema in (
        ("sizing-input.json", "sizing-input.v1.schema.json"),
        ("data-contract.json", "data-contract.v0.schema.json"),
    ):
        instance = json.loads((EXAMPLES / example).read_text(encoding="utf-8"))
        jsonschema.validate(instance, json.loads((ROOT / "schemas" / schema).read_text(encoding="utf-8")))


def test_the_commands_the_docs_offer_run_against_the_shipped_examples(tmp_path: Path) -> None:
    """Three documented commands named files — `input.json`, `in.json`, `contract.json` — that no
    document showed how to build, so the first thing a reader tried failed on a missing file. The
    examples exist now, and this fails if a command, an example or a schema drifts from the others."""
    sizing = str(EXAMPLES / "sizing-input.json")
    assert main(["size", sizing]) == 0
    assert main(["export", "--input", sizing, "--out", str(tmp_path / "pkg")]) == 0
    assert main(["feed", "check", "--contract", str(EXAMPLES / "data-contract.json"), str(EXAMPLES / "feed.csv")]) == 0


def test_every_example_the_docs_name_is_actually_shipped() -> None:
    """A command that points at `examples/…` is a promise that the file is there."""
    named = set()
    for doc in sorted(ROOT.glob("*.md")) + sorted((ROOT / "docs").glob("*.md")):
        named |= set(re.findall(r"examples/([A-Za-z0-9_.-]+)", doc.read_text(encoding="utf-8")))
    assert named, "no document points at an example"
    assert [n for n in sorted(named) if not (EXAMPLES / n).exists()] == []
