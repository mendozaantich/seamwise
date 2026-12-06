# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Self-audit (Section 13.5): it reports and never corrects."""

from __future__ import annotations

import copy
import json
from datetime import date

import pytest

from seamwise.audit import AuditLog
from seamwise.cli import main
from seamwise.errors import ValidationError
from seamwise.selfaudit import (
    MIN_SAMPLE,
    calibration,
    data_quality,
    integrity,
    load_history,
    run,
    synthetic_history,
    wilson,
)

TODAY = date(2026, 3, 1)


def by(findings, check):
    return next(f for f in findings if f.check.startswith(check))


def test_wilson_interval_known_values() -> None:
    assert wilson(0, 0) == (0.0, 1.0)
    lo, hi = wilson(2, 12)
    assert (lo, hi) == (0.047, 0.448)
    lo, hi = wilson(50, 100)
    assert abs(lo - 0.404) < 0.002 and abs(hi - 0.596) < 0.002
    a, b = wilson(2, 12), wilson(20, 120)
    assert b[1] - b[0] < a[1] - a[0]


def test_integrity_passes_on_canonical_package() -> None:
    f = integrity()
    assert all(x.status == "ok" for x in f)
    assert {x.check for x in f} >= {"rule set digest", "SOP pack digest", "sizing invariants (running case)"}


def test_integrity_detects_tampered_audit_log(tmp_path) -> None:
    log = AuditLog(tmp_path / "a.jsonl")
    log.append("start", actor="ana")
    log.append("step", actor="ana")
    lines = (tmp_path / "a.jsonl").read_text().splitlines()
    e = json.loads(lines[0])
    e["actor"] = "eva"
    lines[0] = json.dumps(e)
    (tmp_path / "a.jsonl").write_text("\n".join(lines) + "\n")
    rep = run(audit_log=tmp_path / "a.jsonl")
    assert not rep.integrity_ok
    assert by(rep.findings, "audit log").status == "broken"


def test_data_quality_dimensions_flag_defects() -> None:
    h = synthetic_history()
    f = data_quality(h, TODAY)
    assert by(f, "completeness").status == "below_threshold"  # one record without source
    assert by(f, "traceability").value == pytest.approx(15 / 16, abs=1e-3)
    assert by(f, "accuracy").status == "ok"
    bad = copy.deepcopy(h)
    bad[0]["effective_band"] = 7
    bad[1]["closed"] = "2025-12-01"  # closed before opened
    bad[2]["origin"]["time"] = "guessed"
    f2 = data_quality(bad, TODAY)
    assert by(f2, "accuracy").value < 1 and by(f2, "consistency").value < 1


def test_duplicates_lower_consistency() -> None:
    h = synthetic_history()
    h.append(dict(h[0]))
    assert by(data_quality(h, TODAY), "consistency").value < 1


def test_currentness_uses_layer_cadence() -> None:
    rec = synthetic_history(n_closed=0, n_open=1)[0]
    rec["layer"], rec["last_observation"] = "micro", "2026-02-20"
    assert by(data_quality([rec], TODAY), "currentness").value == 0.0
    rec["layer"] = "macro"
    assert by(data_quality([rec], TODAY), "currentness").value == 1.0
    rec["last_observation"] = "2025-11-01"  # four months: too old for a monthly layer, current for a quarterly one
    assert by(data_quality([rec], TODAY), "currentness").value == 0.0
    for quarterly in ("macro_socioeconomic", "macro_political"):
        rec["layer"] = quarterly
        assert by(data_quality([rec], TODAY), "currentness").value == 1.0


def test_calibration_marks_small_samples() -> None:
    f = calibration(synthetic_history())
    err = by(f, "calibration error")
    assert err.status == "insufficient_sample" and err.n == 12 and err.value == pytest.approx(2 / 12, abs=1e-3)
    big = synthetic_history(n_closed=MIN_SAMPLE, n_open=0)
    assert by(calibration(big), "calibration error").status == "info"


def test_report_never_modifies_input() -> None:
    h = synthetic_history()
    before = copy.deepcopy(h)
    run(h, TODAY)
    assert h == before


def test_validity_is_left_to_reviewers() -> None:
    v = by(run().findings, "rule validity")
    assert v.loop == "validity" and v.role == "reviewer"


def test_cli(capsys: pytest.CaptureFixture[str], tmp_path) -> None:
    assert main(["audit", "--demo"]) == 0
    out = capsys.readouterr().out
    assert "insufficient_sample" in out and "completeness" in out
    p = tmp_path / "h.json"
    p.write_text(json.dumps(synthetic_history()))
    assert main(["audit", "--history", str(p), "--today", "2026-03-01", "--format", "json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["integrity_ok"] is True


def test_history_schema_is_a_subset_of_table_9_1():
    """Every field of case-history.v0 belongs to a group of the document's per-event record (Table 9.1)."""
    import json
    from pathlib import Path

    table_9_1 = {
        "record": "Identification",
        "opened": "Identification",
        "closed": "Identification",
        "last_observation": "Identification",
        "layer": "Epicenter",
        "origin": "Measures",
        "effective_band": "Sizing",
        "criticality_floor": "Sizing",
        "reordered": "Response",
        "realized_band": "Outcome",
        "recurred": "Outcome",
        "source": "Provenance",
        "recorded_by": "Provenance",
        "recorded_at": "Provenance",
    }
    schema = json.loads((Path(__file__).parents[1] / "schemas" / "case-history.v0.schema.json").read_text())
    props = schema["properties"].get("records", {}).get("items", {}).get("properties") or schema["properties"]
    assert set(props) <= set(table_9_1), set(props) - set(table_9_1)
    assert "Table 9.1" in schema["description"]


# --------------------------------------------------------------------------- the history boundary
# `load_history` is where the audited data enters: a file whoever runs the audit points at. Every
# way it can be wrong has to be refused by name, because the caller cannot otherwise tell a broken
# file from a broken module -- and the answer is a report somebody has to act on.


def _nested(levels: int) -> str:
    """A deeply nested document built as text, not with `json.dumps`.

    Built with the encoder, the preparation itself raises `RecursionError` on 3.10 and 3.11, so the
    test would fail before reaching the boundary it exists to exercise.
    """
    return "[" * levels + "1" + "]" * levels


@pytest.mark.parametrize(
    ("label", "raw"),
    [
        ("broken json", '[{"record":'),
        ("bom then array", "\ufeff[]"),
        ("integer literal above the conversion limit", "[" + "1" * 5000 + "]"),
        ("nested too deeply", _nested(2000)),
        ("top level is an object", "{}"),
        ("top level is a string", '"x"'),
        ("top level is a number", "7"),
        ("top level is null", "null"),
        ("top level is a boolean", "true"),
        ("array of numbers", "[1, 2, 3]"),
        ("array of strings", '["a"]'),
        ("array of nulls", "[null]"),
        ("array of arrays", "[[1]]"),
        ("array of booleans", "[true]"),
    ],
)
def test_malformed_history_is_refused_by_name(tmp_path, label, raw) -> None:
    path = tmp_path / "h.json"
    path.write_text(raw, encoding="utf-8")
    with pytest.raises(ValidationError):
        load_history(path)


def test_unreadable_history_file_is_refused_by_name(tmp_path) -> None:
    with pytest.raises(ValidationError):
        load_history(tmp_path / "absent.json")  # OSError
    with pytest.raises(ValidationError):
        load_history(tmp_path)  # a directory: IsADirectoryError
    with pytest.raises(ValidationError):
        load_history(str(tmp_path / "a\x00b.json"))  # ValueError out of Path itself
    latin1 = tmp_path / "latin1.json"
    latin1.write_bytes(b'[{"record":"Jos\xe9"}]')
    with pytest.raises(ValidationError):
        load_history(latin1)  # UnicodeDecodeError


def test_a_valid_history_still_loads(tmp_path) -> None:
    path = tmp_path / "h.json"
    path.write_text(json.dumps(synthetic_history()), encoding="utf-8")
    assert load_history(path) == synthetic_history()
    empty = tmp_path / "e.json"
    empty.write_text("[]", encoding="utf-8")
    assert load_history(empty) == []


@pytest.mark.parametrize("bad_id", [[], {}, [1, 2], {"a": 1}, "", 7, None, True])
def test_a_record_id_that_is_not_a_string_does_not_break_the_report(bad_id) -> None:
    """The duplicate count used `set(ids)`, so an unhashable id raised `TypeError` from inside
    the one report whose purpose is to surface records like that one."""
    findings = data_quality([{"record": bad_id}], TODAY)
    assert {f.check for f in findings} >= {"completeness", "accuracy", "consistency"}
    assert next(f for f in findings if f.check == "accuracy").value == 0.0
