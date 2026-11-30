# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Flat export for other people's tools (Section 12.6).

The point of these tests is not that the files appear: it is that they open in what the organization
already runs, with no transformation step in between. So they read what was written back with the
standard library's own CSV and JSON readers, the way Power BI, Excel, pandas or a SQL bulk load would,
and check the values survive the trip."""

from __future__ import annotations

import csv
import io
import json

import pytest

from seamwise import SizingInput, ValidationError, size
from seamwise.audit import AuditLog
from seamwise.cli import main as cli
from seamwise.exporting import (
    AUDIT_COLUMNS,
    BOM,
    SIZING_COLUMNS,
    audit_rows,
    data_package,
    sizing_rows,
    to_csv,
    to_jsonl,
    write_package,
)
from seamwise.model import Archetype, Criticality, RootCause


def _result(pid: str = "P-1", **kw):
    base = {
        "problem_id": pid,
        "archetype": Archetype.HIGH_CHANGE,
        "root_cause": RootCause.PROCESS,
        "time_hours": 40.0,
        "cost_pct": 3.0,
        "impact_pct": 12.0,
        "additional_units": 2,
        "reversibility_band": 3,
    }
    return size(SizingInput(**{**base, **kw}))


def test_every_cell_is_scalar_and_the_provenance_travels_with_the_row():
    """A cell holding a dict or a list is a cell no spreadsheet can use, so `base_bands` becomes one
    column per measure and the narrative `trace` is left to the JSON Lines twin. The four provenance
    columns are not in what the API returns and are read off the result: without them a row says what
    the band was but not which rule set decided it, which is the only reason to export at all."""
    (row,) = sizing_rows([_result()])
    assert list(row) == list(SIZING_COLUMNS)
    assert all(not isinstance(v, (dict, list)) for v in row.values()), row
    assert row["base_band_time"] == 3 and row["effective_band"] == 4
    assert row["ruleset_id"] == "wpc-1.1" and len(row["ruleset_sha256"]) == 64
    assert row["ruleset_canonical"] is True and len(row["input_sha256"]) == 64
    assert row["label"] and row["traffic_light"]


def test_the_csv_reads_back_with_an_ordinary_csv_reader():
    rows = sizing_rows([_result("P-1"), _result("P-2", criticality=Criticality.SAFETY_HARM)])
    back = list(csv.DictReader(io.StringIO(to_csv(rows, SIZING_COLUMNS))))
    assert [r["problem_id"] for r in back] == ["P-1", "P-2"]
    assert back[0]["ruleset_canonical"] == "true", "booleans are true/false, not Python's True/False"
    assert back[1]["criticality_floor_applied"] == "true"
    assert int(back[0]["effective_band"]) >= 1


def test_a_none_becomes_an_empty_cell_not_the_word_none():
    assert to_csv([{"a": None, "b": 0, "c": False}], ("a", "b", "c")).splitlines()[1] == ",0,false"


def test_the_json_lines_twin_is_one_object_per_line():
    rows = sizing_rows([_result("P-1"), _result("P-2")])
    objects = [json.loads(line) for line in to_jsonl(rows).splitlines()]
    assert len(objects) == 2 and objects[0]["problem_id"] == "P-1"


def test_the_audit_log_flattens_one_row_per_entry(tmp_path):
    log = AuditLog(tmp_path / "a.jsonl")
    for i in range(3):
        log.append("step", sop="SOP-01", step=i, actor="ana")
    rows = audit_rows(log.path)
    assert [r["seq"] for r in rows] == [1, 2, 3]
    assert list(rows[0]) == list(AUDIT_COLUMNS)
    assert rows[0]["prev"] and rows[1]["prev"] == rows[0]["hash"], "the chain is visible in the export"


def test_the_descriptor_types_every_column():
    package = data_package({"sizings": SIZING_COLUMNS})
    (resource,) = package["resources"]
    types = {f["name"]: f["type"] for f in resource["schema"]["fields"]}
    assert resource["path"] == "sizings.csv" and resource["encoding"] == "utf-8"
    assert types["effective_band"] == "integer"
    assert types["ruleset_canonical"] == "boolean"
    assert types["primary_convergence"] == "integer", "a number of steps, not a yes or no"
    assert types["problem_id"] == "string"
    assert set(types) == set(SIZING_COLUMNS)


def test_a_written_package_holds_both_formats_and_its_descriptor(tmp_path):
    log = AuditLog(tmp_path / "a.jsonl")
    log.append("step", sop="SOP-01", step=1, actor="ana")
    written = write_package(tmp_path / "out", {"sizings": sizing_rows([_result()]), "audit": audit_rows(log.path)})
    assert {p.name for p in written} == {
        "sizings.csv",
        "sizings.jsonl",
        "audit.csv",
        "audit.jsonl",
        "datapackage.json",
    }
    package = json.loads((tmp_path / "out" / "datapackage.json").read_text(encoding="utf-8"))
    assert {r["name"] for r in package["resources"]} == {"sizings", "audit"}


def test_an_unknown_table_is_refused(tmp_path):
    with pytest.raises(ValidationError, match="unknown table"):
        write_package(tmp_path / "out", {"invented": []})


def test_the_bom_is_opt_in():
    """Excel on Windows needs it to read UTF-8; pandas and Power BI are happier without it, so the
    standards-correct form is the default and the workaround is asked for."""
    assert not to_csv([{"a": 1}], ("a",)).startswith(BOM)
    assert to_csv([{"a": 1}], ("a",), bom=True).startswith(BOM)


def test_export_through_the_cli(tmp_path, capsys):
    source = tmp_path / "inputs.json"
    source.write_text(
        json.dumps(
            [
                {
                    "problem_id": "P-1",
                    "archetype": "high_change",
                    "root_cause": "process",
                    "time_hours": 40,
                    "cost_pct": 3,
                    "impact_pct": 12,
                    "additional_units": 2,
                    "reversibility_band": 3,
                }
            ]
        ),
        encoding="utf-8",
    )
    out = tmp_path / "pkg"
    assert cli(["export", "--input", str(source), "--out", str(out)]) == 0
    assert "sizings.csv" in capsys.readouterr().out
    (row,) = list(csv.DictReader((out / "sizings.csv").open(encoding="utf-8")))
    assert row["problem_id"] == "P-1"


def test_the_cli_refuses_an_export_with_no_source(tmp_path, capsys):
    """Exit code 2 is the CLI's contract for a validation error, and the reason goes to stderr as JSON
    so a pipeline can act on it."""
    assert cli(["export", "--out", str(tmp_path / "pkg")]) == 2
    assert "nothing to export" in json.loads(capsys.readouterr().err)["detail"]
