# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Flat, tabular export for other people's tools (Section 12.6).

Seamwise is not a data platform and does not try to be one: it ships no database driver, because every
organization that would use it already owns an ETL stack, and a driver here would only duplicate it
while multiplying this package's dependencies and its attack surface. What it owes that stack is the
other half of the bargain — output boring enough that anything reads it without an adapter.

So: one row per fact, every column scalar, ISO-8601 dates, a dot for the decimal mark, `true`/`false`
for booleans, UTF-8. That is what Power BI, Excel, R, pandas, Tableau and a SQL bulk load all open with
no transformation step in between. Nested structure, where it matters, stays in the JSON Lines twin of
the same table rather than being flattened into column names nobody can guess.

A `datapackage.json` describes the tables beside them, in the Frictionless Data format. It is not a
loader — Power BI ignores it — but it carries the column types and the provenance of the run, which is
what lets a result be published as open data without someone writing the documentation twice.

The column sets are versioned (`SCHEMA_VERSION`). Adding a column is a minor change; removing or
renaming one is not, and gets a new version."""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .errors import ValidationError
from .model import Measure
from .serialization import result_to_dict

SCHEMA_VERSION = "1"
BOM = "﻿"  # Excel on Windows needs it to read UTF-8; everything else is happier without it

_SIZING_SCALARS = (
    "problem_id",
    "archetype",
    "root_cause",
    "composite_base_band",
    "driven_by_primary",
    "escalation_step",
    "escalation_deferred",
    "primary_convergence",
    "criticality_floor_applied",
    "effective_band",
    "label",
    "traffic_light",
    "deep_mode_mandatory",
    "ruleset_id",
    "ruleset_sha256",
    "ruleset_canonical",
    "input_sha256",
)
SIZING_COLUMNS: tuple[str, ...] = (
    *_SIZING_SCALARS[:3],
    *(f"base_band_{m.value}" for m in Measure),
    *_SIZING_SCALARS[3:],
)
AUDIT_COLUMNS: tuple[str, ...] = ("seq", "recorded_at", "sim_time", "event", "sop", "step", "actor", "hash", "prev")

_TYPES = {
    "integer": {
        "seq",
        "step",
        "escalation_step",
        "primary_convergence",  # a number of steps, not a yes or no
        "composite_base_band",
        "effective_band",
    }
    | {f"base_band_{m.value}" for m in Measure},
    "boolean": {
        "driven_by_primary",
        "escalation_deferred",
        "criticality_floor_applied",
        "deep_mode_mandatory",
        "ruleset_canonical",
    },
    "datetime": {"recorded_at"},
}


def _column_type(name: str) -> str:
    for kind, names in _TYPES.items():
        if name in names:
            return kind
    return "string"


def sizing_rows(results: Iterable[Any]) -> list[dict[str, Any]]:
    """One row per sizing. `base_bands` becomes one column per measure; `trace` is left out, because a
    narrative does not belong in a cell — the JSON Lines twin of this table keeps it."""
    rows: list[dict[str, Any]] = []
    for r in results:
        if isinstance(r, Mapping):
            d = dict(r)
        else:
            # result_to_dict carries what the API returns, which leaves out the provenance of the run;
            # those four columns are the point of exporting at all, so they are read off the result.
            d = result_to_dict(r)
            for col in ("ruleset_id", "ruleset_sha256", "ruleset_canonical", "input_sha256"):
                d.setdefault(col, getattr(r, col, None))
        bands = d.get("base_bands") or {}
        row: dict[str, Any] = {}
        for col in SIZING_COLUMNS:
            if col.startswith("base_band_"):
                row[col] = bands.get(col[len("base_band_") :])
            else:
                row[col] = d.get(col)
        rows.append(row)
    return rows


def audit_rows(log_path: str | Path) -> list[dict[str, Any]]:
    """One row per audit entry. `detail` varies by event and stays in the JSON Lines twin.

    The log is read through the judgement in `audit`, so a file that is missing, is a directory,
    is not UTF-8, or holds a line that is not an entry is a `ValidationError` naming it. This is
    the export an auditor is pointed at, and a traceback out of it says nothing about the file
    they were handed.
    """
    from .audit import read_entries

    return [{c: entry.get(c) for c in AUDIT_COLUMNS} for entry in read_entries(log_path)]


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):  # before int: bool is an int in Python, and 'True' is not a CSV boolean
        return "true" if value else "false"
    return str(value)


def to_csv(rows: Sequence[Mapping[str, Any]], columns: Sequence[str], *, bom: bool = False) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(columns), extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({c: _cell(row.get(c)) for c in columns})
    return (BOM if bom else "") + buf.getvalue()


def to_jsonl(rows: Iterable[Mapping[str, Any]]) -> str:
    return "".join(json.dumps(r, ensure_ascii=False, default=str) + "\n" for r in rows)


def data_package(
    tables: Mapping[str, Sequence[str]], *, name: str = "seamwise-export", at: datetime | None = None
) -> dict[str, Any]:
    """Frictionless Data descriptor for the tables beside it: what each column is called and what type
    it holds. Readers that understand it load the set without being told; readers that do not still have
    the CSV, and a person has the documentation."""
    when = (at or datetime.now(timezone.utc)).isoformat()
    return {
        "profile": "tabular-data-package",
        "name": name,
        "title": "Seamwise export",
        "created": when,
        "schema_version": SCHEMA_VERSION,
        "resources": [
            {
                "name": table,
                "path": f"{table}.csv",
                "profile": "tabular-data-resource",
                "format": "csv",
                "mediatype": "text/csv",
                "encoding": "utf-8",
                "schema": {"fields": [{"name": c, "type": _column_type(c)} for c in columns]},
            }
            for table, columns in tables.items()
        ],
    }


TABLES: dict[str, tuple[str, ...]] = {"sizings": SIZING_COLUMNS, "audit": AUDIT_COLUMNS}


def write_package(
    out_dir: str | Path, data: Mapping[str, Sequence[Mapping[str, Any]]], *, bom: bool = False
) -> list[Path]:
    """Write each table as CSV and as JSON Lines, with the descriptor beside them. The JSON Lines twin
    carries whatever the flat table left out, so nothing is lost by choosing the readable format."""
    unknown = set(data) - set(TABLES)
    if unknown:
        raise ValidationError(f"unknown table(s): {', '.join(sorted(unknown))}")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for table, rows in data.items():
        columns = TABLES[table]
        for suffix, text in ((".csv", to_csv(rows, columns, bom=bom)), (".jsonl", to_jsonl(rows))):
            path = out / f"{table}{suffix}"
            path.write_text(text, encoding="utf-8", newline="")
            written.append(path)
    descriptor = out / "datapackage.json"
    descriptor.write_text(
        json.dumps(data_package({t: TABLES[t] for t in data}), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    written.append(descriptor)
    return written
