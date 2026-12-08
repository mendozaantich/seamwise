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

from .errors import ValidationError
from .ruleset import canonical_json
from .serialization import find_unencodable

GENESIS = "0" * 64


def _entry_from_line(line: str, where: str) -> dict[str, Any]:
    """One line of the log as an entry object, or a `ValidationError` naming where it came from.

    This is the one place a log line becomes an entry. The log is a JSON Lines file that whoever
    holds it can rewrite, so a line that will not parse, parses to something that is not an object,
    or is nested too deeply is refused by name -- not as a `json.JSONDecodeError`, a bare
    `ValueError`, a `RecursionError` or an `AttributeError`, none of which a caller can tell apart
    from a bug in this module.
    """
    try:
        entry: Any = json.loads(line)
    except ValueError as exc:
        # `ValueError`, not `json.JSONDecodeError`: an integer literal above CPython's 4300-digit
        # conversion limit raises a bare one (its CVE-2020-10735 mitigation).
        raise ValidationError(f"{where}: not valid JSON ({exc})") from exc
    except RecursionError as exc:
        # Measured through `verify` on all four CI runtimes, by sweeping the boundary rather than
        # picking one depth: the deepest line this reader accepts is 991 levels on 3.10 and 3.11
        # and about 9996 on 3.12 and 3.13. Past that the parser raises here. Just below it the
        # entry still has to be hashed, and on 3.10 and 3.11 that is where the stack runs out --
        # a one-level window `verify` answers separately. Picking a single deep value measures
        # neither: 2000 levels is refused here on 3.10 and accepted on 3.13.
        raise ValidationError(f"{where}: nested too deeply to read") from exc
    if not isinstance(entry, dict):
        raise ValidationError(f"{where}: {type(entry).__name__}, not a log entry object")
    bad = find_unencodable(entry)
    if bad is not None:
        # The line parses and the string it produced cannot be encoded as UTF-8, so the entry
        # cannot be hashed, re-exported or printed. Refused where the log is read, because the
        # readers downstream only find out at the write.
        what, at = bad
        raise ValidationError(f"{where}: {what} that is not encodable as UTF-8 (a lone surrogate){at and f' at {at}'}")
    return entry


def read_entries(path: str | Path) -> list[dict[str, Any]]:
    """Every entry in the log, each line judged, or a `ValidationError` naming the line.

    For readers that need the entries themselves rather than a verdict on the chain: the CSV twin,
    and a session resuming against its own log. `verify` streams the file instead of calling this,
    so that judging a log does not require holding all of it in memory at once.
    """
    log = Path(path)
    try:
        raw = log.read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        # `UnicodeDecodeError` is a `ValueError`, so a log saved in the machine's local encoding
        # arrives here together with a missing file, a directory and a NUL byte in the path.
        raise ValidationError(f"cannot read audit log {log}: {exc}") from exc
    return [
        _entry_from_line(line, f"audit log {log}: line {n}")
        for n, line in enumerate(raw.splitlines(), start=1)
        if line.strip()
    ]


def _entry_hash(entry: dict[str, Any]) -> str:
    body = {k: v for k, v in entry.items() if k != "hash"}
    return hashlib.sha256(canonical_json(body)).hexdigest()


@dataclass
class AuditLog:
    path: Path

    def __post_init__(self) -> None:
        self.path = Path(self.path)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.touch(exist_ok=True)
        except (OSError, ValueError) as exc:
            # A path that is a directory, or holds a NUL byte, is not a log this can be appended
            # to. Reported as such rather than as `IsADirectoryError` or the bare `ValueError`
            # that `touch` raises from `utime`.
            raise ValidationError(f"cannot open audit log {str(self.path)!r}: {exc}") from exc

    def _tail(self, block: int = 8192) -> tuple[int, str]:
        """Sequence number and hash of the last entry, read by seeking back from the end of the file
        rather than scanning it. Appending used to read every line written so far, so the cost of a
        session grew with the square of its length. The file is still read on every append, so a log
        another process has extended is seen, which a cached tail would not be."""
        try:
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
                    # A newline left inside the buffer once the trailing ones are gone means the
                    # whole of the last line is in hand; reaching the start of the file means the
                    # same.
                    if b"\n" in buf.rstrip(b"\n") or pos == 0:
                        break
        except OSError as exc:
            raise ValidationError(f"cannot read audit log {self.path}: {exc}") from exc
        last = buf.strip().rsplit(b"\n", 1)[-1].strip()
        if not last:
            return 0, GENESIS
        where = f"audit log {self.path}: last line"
        try:
            text = last.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValidationError(f"{where} is not UTF-8") from exc
        entry = _entry_from_line(text, where)
        seq, head = entry.get("seq"), entry.get("hash")
        # `isinstance(seq, bool)` is excluded on purpose: a bool is an int in Python, so `True`
        # would otherwise pass as the sequence number 1.
        if not isinstance(seq, int) or isinstance(seq, bool) or not isinstance(head, str):
            raise ValidationError(f"{where} has no usable seq and hash to chain this entry onto")
        return seq, head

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
    """(ok, entries checked, message).

    Answers; it does not raise on the log it is judging. This is a file somebody else holds, so a
    verifier that throws cannot be called on the input it exists to judge -- and the traceback is
    itself something to hand whoever sent the file. `selfaudit` turns this answer into a finding
    read as "audit log hash chain: ok", so a log that is absent, unreadable or not a log at all is
    reported as such rather than escaping as an `OSError` or an `AttributeError`.
    """
    log = Path(path)
    if not log.is_file():
        # A log that is not there is not an intact log. `is_file` answers False for a directory
        # and for a path holding a NUL byte, so both arrive here instead of as an `OSError` or a
        # bare `ValueError` from deeper down.
        return False, 0, f"no audit log at {log}"
    prev, n = GENESIS, 0
    try:
        with log.open(encoding="utf-8") as fh:
            for lineno, line in enumerate(fh, start=1):
                if not line.strip():
                    # A blank line holds no entry, and skipping it cannot hide a removed one: the
                    # next entry's `prev` would no longer match, reported below as a broken chain.
                    continue
                try:
                    entry = _entry_from_line(line, f"line {lineno}")
                except ValidationError as exc:
                    return False, n, str(exc)
                if entry.get("prev") != prev:
                    return False, n, f"line {lineno}: chain broken (previous hash mismatch)"
                if entry.get("seq") != n + 1:
                    return False, n, f"line {lineno}: sequence gap"
                try:
                    altered = entry.get("hash") != _entry_hash(entry)
                except RecursionError:
                    # This fires, and the 8 December note that said it could not was measuring the
                    # wrong depth. Swept across the boundary on all four CI runtimes: on 3.10 and
                    # 3.11 a line nested to 991 levels is read fine and raises here, one level
                    # below where the reader starts refusing -- a window exactly one level wide,
                    # because the two ceilings are C-level stack budgets a couple of frames apart
                    # rather than counts of Python frames. On 3.12 and 3.13 the window is empty:
                    # the deepest line the reader accepts still hashes. The earlier probe used
                    # 2000 levels, which on 3.10 never gets past the read and on 3.13 is nowhere
                    # near the ceiling, so it exercised neither side.
                    return False, n, f"line {lineno}: nested too deeply to hash"
                if altered:
                    return False, n, f"line {lineno}: content altered (hash mismatch)"
                prev, n = str(entry["hash"]), n + 1
    except (OSError, UnicodeDecodeError) as exc:
        # The file is decoded lazily as it is read, so a log saved in the machine's local encoding
        # raises here and not at `open`.
        return False, n, f"cannot read audit log {log}: {exc}"
    return True, n, f"{n} entries verified; final hash {prev}"
