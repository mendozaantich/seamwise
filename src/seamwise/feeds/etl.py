# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Extract, transform and load under a data contract (framework v1.7, Section 12.7).

Extract: only the fields the contract declares; any other column is dropped and counted, never stored.
Transform: types and units are checked, restricted fields must arrive encrypted at source, and every accepted
observation carries its provenance (source, channel, who recorded it, when, file and contract digests).
Load: append-only; a row that fails a check goes to QUARANTINE with its reason, so nothing disappears silently
and the quarantine rate is a data-quality signal (Table 13.4).

The checks are about form, never about magnitude: a very high or very low value is kept (rare values carry the
most information; Section 9.1), only a physically impossible one (for example a negative duration) is
quarantined."""

from __future__ import annotations

import contextlib
import csv
import hashlib
import io
import json
import math
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from ..errors import ValidationError
from ..security.fields import is_envelope
from ..serialization import encodable
from .contract import DataContract

PROVENANCE = ("source", "channel", "recorded_by", "recorded_at", "file_digest", "contract_digest", "origin")


@dataclass(frozen=True)
class Observation:
    contract_id: str
    observed_on: date
    value: float
    fields: dict[str, Any]
    provenance: dict[str, str]


@dataclass(frozen=True)
class Quarantined:
    row: int  # 1-based position in the batch
    reason: str


@dataclass
class Batch:
    contract_id: str
    contract_digest: str
    accepted: list[Observation] = field(default_factory=list)
    quarantined: list[Quarantined] = field(default_factory=list)
    dropped_fields: Counter[str] = field(default_factory=Counter)

    @property
    def rows(self) -> int:
        return len(self.accepted) + len(self.quarantined)

    @property
    def quarantine_rate(self) -> float:
        return round(len(self.quarantined) / self.rows, 3) if self.rows else 0.0

    def digest(self) -> str:
        body = [
            {"on": o.observed_on.isoformat(), "value": o.value, "fields": o.fields, "prov": o.provenance}
            for o in self.accepted
        ]
        return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()

    def report(self) -> dict[str, Any]:
        return {
            "contract": self.contract_id,
            "contract_digest": self.contract_digest[:16],
            "rows": self.rows,
            "accepted": len(self.accepted),
            "quarantined": [{"row": q.row, "reason": q.reason} for q in self.quarantined],
            "quarantine_rate": self.quarantine_rate,
            "dropped_fields": dict(sorted(self.dropped_fields.items(), key=lambda kv: str(kv[0]))),
            "batch_digest": self.digest()[:16],
        }


def file_digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _reject_unencodable(rows: list[dict[str, Any]], name: str) -> None:
    """Refuse a parsed feed that holds a string this package cannot write back out.

    `json.loads` accepts a lone surrogate escape, so a file parses cleanly and still carries a column
    name or a value that cannot be encoded as UTF-8. Nothing was raised: the batch transformed, the
    digest computed -- `json.dumps` escapes to ASCII by default, so it survived by accident -- and the
    column name travelled into `dropped_fields`, so `seamwise feeds` died with a `UnicodeEncodeError`
    while *printing* the report of the file it had just ingested, three steps from the file and in the
    one method whose job is to say what was wrong with it. Silent acceptance is the worse class
    precisely because of that distance.

    The walk is iterative. What it walks is the other system's structure, and recursing through that is
    the defect guarded one function below.

    The CSV path needs no such check: its text comes from `bytes.decode`, which cannot produce a lone
    surrogate."""
    stack: list[tuple[str, Any]] = [(f"row {i}", r) for i, r in enumerate(rows, start=1)]
    while stack:
        where, node = stack.pop()
        if isinstance(node, str):
            if not encodable(node):
                raise ValidationError(f"{name}: {where} holds text that is not valid UTF-8 (a lone surrogate)")
        elif isinstance(node, dict):
            for k, v in node.items():
                if isinstance(k, str) and not encodable(k):
                    raise ValidationError(
                        f"{name}: {where} has a column name that is not valid UTF-8 (a lone surrogate)"
                    )
                stack.append((f"{where}, column {k!r}", v))
        elif isinstance(node, list):
            stack.extend((f"{where}[{j}]", v) for j, v in enumerate(node))


def load_rows(data: bytes, name: str) -> list[dict[str, Any]]:
    """CSV (with a header) or a JSON array of objects.

    This is the boundary where another system's file enters, so every way a file can be malformed is a
    `ValidationError` that names the file and what is wrong with it. The three that actually arrive:
    a spreadsheet saved in the machine's local encoding rather than UTF-8, a header with the same
    column twice, and a row with more values than the header has columns.

    That claim was false in three cases of four until 7 December 2026 -- an over-long integer literal,
    nesting deeper than the parser's stack, and a lone surrogate escape -- and the claim being written
    here is what stopped anybody measuring it again. It is now checked by enumeration rather than
    asserted."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationError(
            f"{name}: the file is not UTF-8 (byte {exc.object[exc.start]:#04x} at position {exc.start}); "
            "save or export it as UTF-8"
        ) from exc
    if name.lower().endswith(".json"):
        try:
            rows = json.loads(text)
        except RecursionError as exc:
            # Where this is raised depends on the interpreter, so the same file is a parse error on two
            # of the versions CI runs and something else on the other two. CPython 3.10 and 3.11 exhaust
            # the parser's stack around 1000 levels; 3.12 and later parse 3000 without recursing through
            # Python frames, and nesting at the top level is then refused by the shape check below.
            # `RecursionError` is not a `ValueError`, so it escaped the clause under this one.
            raise ValidationError(f"{name}: the JSON is nested too deeply to read") from exc
        except ValueError as exc:
            # `JSONDecodeError` is a `ValueError`, and so is CPython's refusal to convert an integer
            # literal of more than 4300 digits -- its mitigation for CVE-2020-10735. Catching only the
            # decoder's own class let that second one out of this boundary bare, in every interpreter
            # version CI runs, so a caller could not tell "the file you gave me is malformed" from
            # "this module is broken". Line and column exist only on the decoder's class.
            if isinstance(exc, json.JSONDecodeError):
                raise ValidationError(
                    f"{name}: invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}"
                ) from exc
            raise ValidationError(f"{name}: invalid JSON: {exc}") from exc
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ValidationError(f"{name}: a JSON feed file is an array of objects")
        _reject_unencodable(rows, name)
        return rows
    if name.lower().endswith(".csv"):
        reader = csv.DictReader(io.StringIO(text))
        try:
            header = reader.fieldnames
        except csv.Error as exc:
            raise ValidationError(f"{name}: the header cannot be read: {exc}") from exc
        if header is None:
            return []
        repeated = sorted({h for h in header if header.count(h) > 1})
        if repeated:
            # The reader keeps the last column of each name, so a repeated header discards a column and
            # says nothing. A declared field would then be filled from whichever duplicate came last.
            raise ValidationError(f"{name}: the header repeats the column(s) {', '.join(repr(h) for h in repeated)}")
        out: list[dict[str, Any]] = []
        try:
            for i, r in enumerate(reader, start=2):  # row 1 is the header
                if None in r:
                    # csv puts the surplus values under the key None. A row longer than its header is a
                    # misaligned file -- a separator inside an unquoted value, a broken export -- and the
                    # misalignment is what would put the wrong value in a declared field.
                    raise ValidationError(
                        f"{name}: row {i} has more values than the header has columns ({len(header)})"
                    )
                out.append(dict(r))
        except csv.Error as exc:
            raise ValidationError(f"{name}: the file cannot be read as CSV: {exc}") from exc
        return out
    raise ValidationError(f"{name}: feed files are .csv or .json")


def _parse(kind: str, raw: Any) -> Any:
    if kind == "number":
        if isinstance(raw, bool):
            raise ValueError("not a number")
        v = float(str(raw).strip().replace(",", "")) if isinstance(raw, str) else float(raw)
        if not math.isfinite(v):
            raise ValueError("not a finite number")
        return v
    if kind == "date":
        return raw if isinstance(raw, date) else date.fromisoformat(str(raw).strip()[:10])
    return raw if isinstance(raw, dict) else str(raw).strip()


def transform(
    rows: Iterable[Mapping[str, Any]],
    contract: DataContract,
    *,
    recorded_by: str,
    file_digest_hex: str = "",
    at: datetime | None = None,
) -> Batch:
    t = (at or datetime.now(timezone.utc)).isoformat(timespec="seconds")
    cd = contract.digest()
    batch = Batch(contract.contract_id, cd)
    seen: set[date] = set()
    declared = {f.name for f in contract.fields}
    for i, row in enumerate(rows, start=1):
        for k in row:
            if k not in declared:
                batch.dropped_fields[k] += 1  # filtered by field, never stored
        clean: dict[str, Any] = {}
        reason = ""
        for f in contract.fields:
            raw = row.get(f.name)
            if raw is None or (isinstance(raw, str) and not raw.strip()):
                if f.required:
                    reason = f"missing required field '{f.name}'"
                    break
                continue
            if f.restricted:
                if isinstance(raw, str) and raw.lstrip().startswith("{"):
                    with contextlib.suppress(json.JSONDecodeError):
                        raw = json.loads(raw)  # an envelope written into a CSV cell
                if not is_envelope(raw):
                    reason = f"restricted field '{f.name}' arrived in clear; it must be encrypted at source"
                    break
                clean[f.name] = raw
                continue
            try:
                v = _parse(f.kind, raw)
            except (ValueError, TypeError):
                reason = f"field '{f.name}' is not a valid {f.kind}"
                break
            if f.kind == "category" and v not in f.categories:
                reason = f"field '{f.name}': {v!r} is not one of {', '.join(f.categories)}"
                break
            if f.minimum is not None and v < f.minimum:
                reason = f"field '{f.name}': {v} is physically impossible (minimum {f.minimum} {f.unit})".rstrip()
                break
            clean[f.name] = v
        if not reason and clean["observed_on"] in seen:
            reason = f"duplicate observation for {clean['observed_on'].isoformat()}"
        if reason:
            batch.quarantined.append(Quarantined(i, reason))
            continue
        seen.add(clean["observed_on"])
        prov = {
            "source": contract.source,
            "channel": contract.channel.value,
            "recorded_by": recorded_by,
            "recorded_at": t,
            "file_digest": file_digest_hex[:16],
            "contract_digest": cd[:16],
            "origin": contract.origin,
        }
        extra = {k: v for k, v in clean.items() if k not in ("value", "observed_on")}
        batch.accepted.append(Observation(contract.contract_id, clean["observed_on"], clean["value"], extra, prov))
    return batch


def values_in_order(observations: Sequence[Observation]) -> list[float]:
    return [o.value for o in sorted(observations, key=lambda o: o.observed_on)]


def coverage(contracts: Sequence[DataContract], last_seen: Mapping[str, date | None], today: date) -> dict[str, Any]:
    """Share of contracted catalysts with an observation no older than two cycles of their layer. A low share
    means the monitoring is blind where it believes it is watching."""
    fresh: list[str] = []
    stale: list[str] = []
    for c in contracts:
        last = last_seen.get(c.contract_id)
        ok = last is not None and (today - last).days * 24 <= c.max_age_hours
        (fresh if ok else stale).append(c.contract_id)
    n = len(contracts)
    return {"contracts": n, "fresh": fresh, "stale": stale, "coverage": round(len(fresh) / n, 3) if n else 0.0}


def read_file(path: Path) -> tuple[list[dict[str, Any]], str]:
    data = path.read_bytes()
    return load_rows(data, path.name), file_digest(data)
