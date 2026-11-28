# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read the head of a hash chain: an audit log (JSON Lines file) or a panel archive (directory).

The head is the hash of the last entry; it commits to every earlier entry, so sealing or anchoring
the head protects the whole prefix of the chain."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from ..errors import ValidationError

AUDIT_LOG = "audit-log"
PANEL_ARCHIVE = "panel-archive"


@dataclass(frozen=True)
class ChainState:
    kind: str
    entries: int
    head: str
    heads: tuple[str, ...]  # hash after each entry, so a seal over a prefix can still be checked


def read_chain(target: str | Path) -> ChainState:
    """Verify the chain with its own verifier, then return its length and head. Raises if broken."""
    path = Path(target)
    if path.is_dir():
        from ..panel.archive import verify as verify_panels

        ok, _, msg = verify_panels(path)
        if not ok:
            raise ValidationError(f"panel archive does not verify: {msg}")
        index, key, kind = path / "panels.jsonl", "digest", PANEL_ARCHIVE
    elif path.is_file():
        from ..audit import verify as verify_log

        ok, _, msg = verify_log(path)
        if not ok:
            raise ValidationError(f"audit log does not verify: {msg}")
        index, key, kind = path, "hash", AUDIT_LOG
    else:
        raise ValidationError(f"no audit log or panel archive at {path}")
    heads: list[str] = []
    if index.exists():
        for line in index.read_text(encoding="utf-8").splitlines():
            if line.strip():
                heads.append(str(json.loads(line)[key]))
    if not heads:
        raise ValidationError("the chain is empty: nothing to seal")
    return ChainState(kind, len(heads), heads[-1], tuple(heads))
