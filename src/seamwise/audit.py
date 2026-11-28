# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Append-only, hash-chained audit log (JSON Lines).

Each entry stores the SHA-256 of the previous entry, so deleting, inserting, reordering or editing any
line breaks the chain and `verify` reports the first bad line. This makes tampering evident; it does
not make it impossible (anyone who controls the file can rewrite the whole chain). For legal-grade
evidence, anchor the final hash externally, e.g. in the case record or a time-stamping service."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .ruleset import canonical_json

GENESIS = "0" * 64


def _entry_hash(entry: dict[str, Any]) -> str:
    body = {k: v for k, v in entry.items() if k != "hash"}
    return hashlib.sha256(canonical_json(body)).hexdigest()


@dataclass
class AuditLog:
    path: Path

    def __post_init__(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch(exist_ok=True)

    def _tail(self) -> tuple[int, str]:
        last = None
        with self.path.open(encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    last = line
        if last is None:
            return 0, GENESIS
        entry = json.loads(last)
        return int(entry["seq"]), str(entry["hash"])

    def append(
        self,
        event: str,
        *,
        sop: str = "",
        step: int = 0,
        actor: str = "",
        sim_time: str = "",
        detail: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        seq, prev = self._tail()
        entry: dict[str, Any] = {
            "seq": seq + 1,
            "recorded_at": datetime.now(timezone.utc).isoformat(),
            "sim_time": sim_time,
            "event": event,
            "sop": sop,
            "step": step,
            "actor": actor,
            "detail": detail or {},
            "prev": prev,
        }
        entry["hash"] = _entry_hash(entry)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
        return entry


def verify(path: str | Path) -> tuple[bool, int, str]:
    """Returns (ok, entries_checked, message)."""
    prev, n = GENESIS, 0
    with Path(path).open(encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, start=1):
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                return False, n, f"line {lineno}: not valid JSON"
            if entry.get("prev") != prev:
                return False, n, f"line {lineno}: chain broken (previous hash mismatch)"
            if entry.get("seq") != n + 1:
                return False, n, f"line {lineno}: sequence gap"
            if entry.get("hash") != _entry_hash(entry):
                return False, n, f"line {lineno}: content altered (hash mismatch)"
            prev, n = entry["hash"], n + 1
    return True, n, f"{n} entries verified; final hash {prev}"
