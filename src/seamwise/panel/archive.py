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
from ..serialization import find_unencodable
from .render import render_panel
from .state import PanelState
from .theme import Theme

GENESIS = "0" * 64


def _canon(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _read_index(index: Path) -> list[dict[str, Any]]:
    """Every snapshot in the index, judged line by line.

    This is the one place the index is read, and it is a JSONL file that whoever holds the archive
    can rewrite. A line that will not parse, parses to something that is not an object, or lacks a
    field this module reads is a `ValidationError` naming the line -- not a `KeyError`,
    `TypeError`, `UnicodeDecodeError` or `RecursionError`, none of which a caller can tell apart
    from a bug in this code.
    """
    if not index.is_file():
        return []
    try:
        raw = index.read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        raise ValidationError(f"cannot read index {index}: {exc}") from exc
    out: list[dict[str, Any]] = []
    for n, line in enumerate(raw.splitlines(), start=1):
        if not line.strip():
            # A blank line holds no snapshot, and skipping it cannot hide a removed one: the next
            # entry's `prev` would no longer match, which `verify` reports as a broken chain.
            continue
        try:
            entry = json.loads(line)
        except ValueError as exc:
            # `ValueError`, not `json.JSONDecodeError`: an integer literal above CPython's
            # 4300-digit conversion limit raises a bare one.
            raise ValidationError(f"index line {n} will not parse: {exc}") from exc
        except RecursionError as exc:
            # Measured through `verify` on all four CI runtimes: the deepest index line this
            # reader accepts is 990 levels on 3.10 and 3.11 and about 9995 on 3.12 and 3.13.
            # What catches a line past that depends on where the nesting sits, so neither answer
            # can be assumed: nesting at the root is refused by the shape check below, while
            # nesting inside `state` leaves the entry a perfectly well-shaped object and lands
            # here instead.
            raise ValidationError(f"index line {n} is nested too deeply to read") from exc
        if not isinstance(entry, dict):
            raise ValidationError(f"index line {n} is {type(entry).__name__}, not a snapshot object")
        for name in ("digest", "prev", "svg", "svg_sha256"):
            if not isinstance(entry.get(name), str):
                raise ValidationError(f"index line {n}: {name} is missing or not a string")
        if not isinstance(entry.get("state"), dict):
            raise ValidationError(f"index line {n}: state is missing or not an object")
        bad = find_unencodable(entry)
        if bad is not None:
            # The 6 December audit guarded `RecursionError` where the state is hashed and stopped
            # there, because that was the case it had measured. A lone surrogate escape walks
            # straight past every check above -- it parses, `state` is still an object -- and then
            # `_sha(_canon(...))` raises `UnicodeEncodeError` out of the verifier, in all four
            # versions. A guard belongs where the question is asked, not where one case landed.
            what, at = bad
            raise ValidationError(
                f"index line {n}: {what} that is not encodable as UTF-8 (a lone surrogate){at and f' at {at}'}"
            )
        name = entry["svg"]
        # `Path("..").name` is `".."`, not `""`, so a lone `..` passes the comparison below and has
        # to be named: it resolves to the archive root, a directory. `.` and the empty name resolve
        # to the `svg` directory itself.
        if "\x00" in name or name in ("", ".", "..") or name != Path(name).name:
            # The name is joined onto `<root>/svg` and read, so an absolute path or a `..`
            # segment made the verifier read a file somewhere else on the machine and answer
            # about that file instead. A verifier may only read inside the archive it was handed:
            # otherwise its answer is about something the caller never named, and the size of
            # what gets read into memory is chosen by whoever wrote the index.
            raise ValidationError(f"index line {n}: drawing name {name!r} is not a plain file name")
        out.append(entry)
    return out


@dataclass
class PanelArchive:
    root: Path

    def __post_init__(self) -> None:
        self.root = Path(self.root)
        (self.root / "svg").mkdir(parents=True, exist_ok=True)
        self.index = self.root / "panels.jsonl"

    def entries(self) -> list[dict[str, Any]]:
        """Every snapshot in the index. `ValidationError` if the index cannot be read as one."""
        return _read_index(self.index)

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
    """(ok, snapshots checked, message). Checks data digests, the chain and the stored drawings.

    Answers; it does not raise on the archive it is judging. These are files somebody else holds,
    so a verifier that throws cannot be called on the input it exists to judge -- and the
    traceback is itself something to hand whoever sent the files.
    """
    root = Path(root)
    index = root / "panels.jsonl"
    if not index.is_file():
        # Reported, not passed, and nothing is created on the way. `PanelArchive` makes
        # `<root>/svg` when it is constructed, so reading the archive through the writer meant
        # that verifying a path with a typo in it created that directory and then answered
        # "ok, 0 snapshots" -- a verifier manufacturing the thing it verifies and then passing
        # it. An archive that is not there is not an intact archive, and `selfaudit` turns this
        # answer into a finding somebody reads as "panel archive hash chain: ok".
        return False, 0, f"no panel index at {index}"
    prev = GENESIS
    try:
        entries = _read_index(index)
    except ValidationError as exc:
        return False, 0, str(exc)
    for i, e in enumerate(entries, start=1):
        try:
            mismatch = _sha(_canon(e["state"])) != e["digest"]
        except RecursionError:
            # Unreachable on all four CI runtimes, and that is now a measurement rather than the
            # gap it was: swept across the boundary with the nesting inside `state`, where the
            # shape checks cannot intercept it, the deepest state the reader accepts still hashes
            # on 3.10, 3.11, 3.12 and 3.13. Its twin in `audit.verify` does fire, in a window one
            # level wide, which is the reason to keep this one: the two differ only by a frame or
            # two of stack on the way in, and both ceilings are C-level budgets this package does
            # not control. So it stays, with no test able to reach it on these four.
            return False, i, f"snapshot {i}: state is nested too deeply to hash"
        if mismatch:
            return False, i, f"snapshot {i}: data does not match its digest"
        if e["prev"] != prev or e["state"].get("prev_digest") != prev:
            return False, i, f"snapshot {i}: chain broken"
        try:
            drawing = (root / "svg" / e["svg"]).read_text(encoding="utf-8")
        except (OSError, ValueError):
            # A drawing that is absent, unreadable or not UTF-8 is the same answer: this snapshot
            # cannot be shown to be the one that was issued.
            return False, i, f"snapshot {i}: drawing missing or altered"
        if _sha(drawing) != e["svg_sha256"]:
            return False, i, f"snapshot {i}: drawing missing or altered"
        prev = e["digest"]
    return True, len(entries), f"ok · last digest {prev}"
