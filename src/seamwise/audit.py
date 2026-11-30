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

    def _tail(self, block: int = 8192) -> tuple[int, str]:
        """Sequence number and hash of the last entry, read by seeking back from the end of the file
        rather than scanning it. Appending used to read every line written so far, so the cost of a
        session grew with the square of its length. The file is still read on every append, so a log
        another process has extended is seen, which a cached tail would not be."""
        with self.path.open("rb") as fh:
            fh.seek(0, 2)
            pos = size = fh.tell()
            if size == 0:
                return 0, GENESIS
            buf = b""
            while pos > 0:
                step = min(block, pos)
                pos -= step
                fh.seek(pos)
                buf = fh.read(step) + buf
                # A newline left inside the buffer once the trailing ones are gone means the whole of
                # the last line is in hand; reaching the start of the file means the same.
                if b"\n" in buf.rstrip(b"\n") or pos == 0:
                    break
        last = buf.strip().rsplit(b"\n", 1)[-1].strip()
        if not last:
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
        with self.path.open("a+b") as fh:
            # A write cut short — a kill, a full disk — leaves the file without its final newline.
            # Appending straight onto that would run the new entry into the last one and merge two
            # records into a single malformed line, which breaks the chain beyond repair instead of
            # merely making the damage evident.
            if fh.tell() > 0:
                fh.seek(-1, 2)
                if fh.read(1) != b"\n":
                    fh.write(b"\n")
            fh.write(json.dumps(entry, ensure_ascii=False, sort_keys=True).encode("utf-8") + b"\n")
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
