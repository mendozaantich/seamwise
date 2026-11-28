# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Visual history: every panel issued is archived with its data, its drawing and two hashes.

    <dir>/panels.jsonl          one line per snapshot: seq, case, stage, digest, prev, svg_sha256, state
    <dir>/svg/<seq>-<digest12>.svg

A printed sheet carries its digest; `verify` proves that the sheet, the data behind it and the
chain of earlier sheets have not been altered. Tampering is evident, not impossible: whoever
controls the files can rewrite the whole chain, so store the last digest in the case record."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..errors import ValidationError
from .render import render_panel
from .state import PanelState
from .theme import Theme

GENESIS = "0" * 64


def _canon(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


@dataclass
class PanelArchive:
    root: Path

    def __post_init__(self) -> None:
        self.root = Path(self.root)
        (self.root / "svg").mkdir(parents=True, exist_ok=True)
        self.index = self.root / "panels.jsonl"

    def entries(self) -> list[dict[str, Any]]:
        if not self.index.exists():
            return []
        return [json.loads(x) for x in self.index.read_text(encoding="utf-8").splitlines() if x.strip()]

    def last_digest(self) -> str:
        e = self.entries()
        return str(e[-1]["digest"]) if e else GENESIS

    def append(self, state: PanelState, theme: Theme | None = None) -> dict[str, Any]:
        """Archive a snapshot. Its prev_digest must equal the archive's last digest."""
        if state.prev_digest != self.last_digest():
            raise ValidationError("snapshot does not continue this archive (prev_digest mismatch)")
        svg = render_panel(state, theme)
        seq = len(self.entries()) + 1
        name = f"{seq:04d}-{state.digest[:12]}.svg"
        (self.root / "svg" / name).write_text(svg, encoding="utf-8")
        entry = {
            "seq": seq,
            "recorded_at": datetime.now(timezone.utc).isoformat(),
            "case_id": state.case_id,
            "stage": state.stage,
            "digest": state.digest,
            "prev": state.prev_digest,
            "svg": name,
            "svg_sha256": _sha(svg),
            "state": state.to_dict(),
        }
        with self.index.open("a", encoding="utf-8") as fh:
            fh.write(_canon(entry) + "\n")
        return entry


def verify(root: str | Path) -> tuple[bool, int, str]:
    """(ok, snapshots checked, message). Checks data digests, the chain and the stored drawings."""
    arch = PanelArchive(Path(root))
    prev = GENESIS
    try:
        entries = arch.entries()
    except json.JSONDecodeError:
        return False, 0, "unreadable index line"
    for i, e in enumerate(entries, start=1):
        if _sha(_canon(e["state"])) != e["digest"]:
            return False, i, f"snapshot {i}: data does not match its digest"
        if e["prev"] != prev or e["state"].get("prev_digest") != prev:
            return False, i, f"snapshot {i}: chain broken"
        svg_path = arch.root / "svg" / e["svg"]
        if not svg_path.exists() or _sha(svg_path.read_text(encoding="utf-8")) != e["svg_sha256"]:
            return False, i, f"snapshot {i}: drawing missing or altered"
        prev = e["digest"]
    return True, len(entries), f"ok · last digest {prev}"
