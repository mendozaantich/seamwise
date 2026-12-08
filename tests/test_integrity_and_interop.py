# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Rule set integrity, provenance, JSON interchange, JSON Schema conformance, CLI and HTTP API."""

import copy
import hashlib
import io
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

import seamwise
from seamwise import (
    Ruleset,
    RulesetIntegrityError,
    ValidationError,
    canonical,
    input_from_dict,
    input_to_dict,
    result_to_dict,
    size,
)
from seamwise import running_case as rc
from seamwise.audit import GENESIS, AuditLog, verify
from seamwise.cli import main as cli
from seamwise.ruleset import CANONICAL_SHA256
from seamwise.viewer import verify_view

ROOT = Path(__file__).resolve().parents[1]
IN_SCHEMA = Draft202012Validator(json.loads((ROOT / "schemas/sizing-input.v1.schema.json").read_text()))
OUT_SCHEMA = Draft202012Validator(json.loads((ROOT / "schemas/sizing-result.v1.schema.json").read_text()))


def _canonical_data():
    return copy.deepcopy(json.loads((ROOT / "src/seamwise/rulesets/wpc-ruleset-1.1.json").read_text(encoding="utf-8")))


# ---- integrity ----
def test_shipped_ruleset_matches_pinned_digest():
    rs = canonical()
    assert rs.canonical and rs.sha256 == CANONICAL_SHA256 and rs.ruleset_id == "wpc-1.1"


def test_tampered_ruleset_cannot_pass_as_canonical():
    data = _canonical_data()
    data["archetype_tables"]["time_hours"]["high_change"][1] = 25
    with pytest.raises(RulesetIntegrityError):
        Ruleset.from_mapping(data, expect_canonical=True)
    rs = Ruleset.from_mapping(data)  # allowed as a custom rule set ...
    assert not rs.canonical and rs.ruleset_id == "wpc-1.1+modified"  # ... but always disclosed
    r = size(rc.A, ruleset=rs)
    assert r.ruleset_canonical is False and r.ruleset_sha256 != CANONICAL_SHA256


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.pop("reach"),
        lambda d: d["archetype_tables"]["cost_pct"].__setitem__("startup", [1, 3, 3, 15]),
        lambda d: d["archetype_tables"]["cost_pct"].__setitem__("startup", [1, 3, 8]),
        lambda d: d.__setitem__("boundary_convention", "upper-inclusive"),
        lambda d: d["calibration"].__setitem__("robust_z_boundaries", [1, 0.5, 2, 3]),
        lambda d: d["response_tiers"].pop("5"),
    ],
)
def test_malformed_rulesets_rejected(mutate):
    data = _canonical_data()
    mutate(data)
    with pytest.raises(RulesetIntegrityError):
        Ruleset.from_mapping(data)


def test_ruleset_file_errors(tmp_path):
    bad = tmp_path / "r.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(RulesetIntegrityError):
        Ruleset.from_file(bad)


def test_results_are_reproducible_and_traceable():
    r1, r2 = size(rc.C), size(rc.C)
    assert r1 == r2 and r1.input_sha256 == r2.input_sha256
    assert size(rc.A).input_sha256 != r1.input_sha256


# ---- interchange and schemas ----
@pytest.mark.parametrize("case", [rc.A, rc.B, rc.C])
def test_roundtrip_and_schemas(case):
    d = input_to_dict(case)
    IN_SCHEMA.validate(d)
    assert input_from_dict(json.loads(json.dumps(d))) == case
    OUT_SCHEMA.validate(result_to_dict(size(case)))


@pytest.mark.parametrize(
    "bad",
    [
        {"problem_id": "x", "archetype": "high_change"},
        {"problem_id": "x", "archetype": "galactic", "root_cause": "human"},
        {"problem_id": "x", "archetype": "high_change", "root_cause": "human", "surprise": 1},
        {"problem_id": "x", "archetype": "high_change", "root_cause": "human", "schema_version": 2},
        {"problem_id": "x", "archetype": "high_change", "root_cause": "human", "band_overrides": {"mood": 3}},
        [],
    ],
)
def test_bad_json_inputs_rejected(bad):
    with pytest.raises(ValidationError):
        input_from_dict(bad)


def test_public_api_is_explicit():
    assert set(seamwise.__all__) == {n for n in seamwise.__all__ if hasattr(seamwise, n)}
    assert seamwise.__version__ == "1.6.0" and seamwise.FRAMEWORK_VERSION == "1.7"


# ---- CLI ----
def test_cli_size_and_exit_codes(tmp_path, capsys, monkeypatch):
    f = tmp_path / "in.json"
    f.write_text(json.dumps([input_to_dict(rc.A), input_to_dict(rc.B)]), encoding="utf-8")
    assert cli(["size", str(f)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert [o["effective_band"] for o in out] == [4, 4]
    f.write_text(json.dumps({"problem_id": "x"}), encoding="utf-8")
    assert cli(["size", str(f)]) == 2
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(json.dumps(input_to_dict(rc.C)).encode())))
    assert cli(["size", "-"]) == 0
    assert json.loads(capsys.readouterr().out)["effective_band"] == 5


def test_cli_ruleset_require_canonical(tmp_path, capsys):
    assert cli(["ruleset", "--require-canonical"]) == 0
    data = _canonical_data()
    data["rhythm"]["cv_limit"] = 0.5
    f = tmp_path / "custom.json"
    f.write_text(json.dumps(data), encoding="utf-8")
    assert cli(["ruleset", str(f), "--require-canonical"]) == 3
    assert cli(["size", str(f)]) == 2  # a rule set is not an input: rejected, not guessed
    capsys.readouterr()


def test_cli_demo_runs(capsys):
    assert cli(["demo"]) == 0
    assert "collision" in capsys.readouterr().out


# ---- HTTP API (optional extra) ----
def test_api():
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from seamwise.api import create_app

    client = TestClient(create_app())
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/v1/ruleset").json()["canonical"] is True
    r = client.post("/v1/size", json=input_to_dict(rc.C))
    assert r.status_code == 200 and r.json()["effective_band"] == 5
    OUT_SCHEMA.validate(r.json())
    assert client.post("/v1/size", json={"problem_id": "x"}).status_code == 422
    assert client.post("/v1/size", content=b"{bad").status_code == 400
    assert client.post("/v1/size", json=[input_to_dict(rc.A)] * 501).status_code == 413


# ---- the tail of the audit log ----
def _log_with(tmp_path, n, detail_size=0):
    log = AuditLog(tmp_path / "a.jsonl")
    for i in range(n):
        log.append("step", sop="SOP-01", step=i, actor="ana", detail={"pad": "x" * detail_size})
    return log


@pytest.mark.parametrize("n,detail_size", [(1, 0), (5, 0), (3, 40_000), (50, 0)])
def test_the_tail_is_read_correctly_whatever_the_shape_of_the_log(tmp_path, n, detail_size):
    """`_tail` seeks back from the end instead of scanning the file. An entry longer than the block it
    reads has to be walked back over in several reads, which is the case most easily got wrong."""
    log = _log_with(tmp_path, n, detail_size)
    seq, h = log._tail(block=256)  # a small block forces several passes
    assert seq == n
    last = json.loads(log.path.read_text().splitlines()[-1])
    assert (seq, h) == (last["seq"], last["hash"])
    assert verify(log.path)[0]


def test_the_tail_of_an_empty_or_blank_log_is_the_genesis_hash(tmp_path):
    empty = AuditLog(tmp_path / "empty.jsonl")
    assert empty._tail() == (0, GENESIS)
    blank = tmp_path / "blank.jsonl"
    blank.write_text("\n\n   \n")
    assert AuditLog(blank)._tail() == (0, GENESIS)


def test_a_log_without_a_trailing_newline_still_chains(tmp_path):
    log = _log_with(tmp_path, 2)
    log.path.write_text(log.path.read_text().rstrip("\n"))  # no newline at the end
    assert log._tail()[0] == 2
    log.append("step", sop="SOP-01", step=9, actor="ana")
    assert verify(log.path)[0]


# ---- the phone view, verified on a file somebody was sent ----
def _signed_shape(content, **kw):
    body = json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    view = {
        "content": content,
        "content_sha256": hashlib.sha256(body).hexdigest(),
        "valid_until": "2030-01-01T00:00:00+00:00",
    }
    view.update(kw)
    return view


MALFORMED_VIEWS = [
    ("not_a_mapping", "a string, not a view"),
    ("none", None),
    ("no_content", {"content_sha256": "a" * 64, "valid_until": "2030-01-01T00:00:00+00:00"}),
    ("unserializable_content", {"content": {"a": object()}, "content_sha256": "a" * 64}),
    ("no_valid_until", {"content": {"x": 1}, "content_sha256": hashlib.sha256(b'{"x":1}').hexdigest()}),
    ("date_is_not_a_date", _signed_shape({"x": 1}, valid_until="tomorrow")),
    ("date_is_a_number", _signed_shape({"x": 1}, valid_until=12345)),
    ("naive_timestamp", _signed_shape({"x": 1}, valid_until="2030-01-01T00:00:00")),
    ("signature_is_a_string", _signed_shape({"x": 1}, signature="x")),
    ("signature_has_no_keys", _signed_shape({"x": 1}, signature={})),
    ("signature_is_not_base64", _signed_shape({"x": 1}, signature={"public_key": "!!!", "value": "!!!"})),
]


@pytest.mark.parametrize("name,view", MALFORMED_VIEWS, ids=[n for n, _ in MALFORMED_VIEWS])
def test_a_malformed_view_is_answered_not_raised_on(name, view):
    """`verify_view` runs on a file somebody was sent, so its answer for a malformed one is no. Seven of
    these used to raise instead — a missing key, a date that is not a date, a naive timestamp compared
    against an aware one, a signature that is not an object. A verifier that throws cannot be called on
    the input it exists to judge, and the traceback is itself something to hand an attacker."""
    assert verify_view(view) is False


def test_a_well_formed_view_still_verifies():
    assert verify_view(_signed_shape({"x": 1})) is True
    assert verify_view(_signed_shape({"x": 1}, valid_until="2020-01-01T00:00:00+00:00")) is False, "expired"


@pytest.mark.parametrize(
    "label",
    ["nul in path", "over-long integer literal", "deep nesting", "not utf-8", "missing", "a directory"],
)
def test_the_cli_exit_codes_hold_for_every_malformed_input(tmp_path, capsys, label):
    """This module documents its exit codes as stable: 0 ok, 2 invalid input. `main` maps only
    `ValidationError`, the two framework errors and `OSError` onto one, so anything else out of
    `_read_json` is a traceback and an exit code that is not in the contract. Three escaped: a
    path holding a NUL byte and an integer literal above CPython's 4300-digit limit, both as bare
    `ValueError`s that `json.JSONDecodeError` does not cover, and deep nesting as a
    `RecursionError` on 3.10 and 3.11. Measured through `main`, which is the real surface: a
    missing file and a directory were already exit 2 through its io branch and stay so."""
    if label == "nul in path":
        target = str(tmp_path / "a\x00b.json")
    elif label == "missing":
        target = str(tmp_path / "nope.json")
    elif label == "a directory":
        (tmp_path / "d").mkdir()
        target = str(tmp_path / "d")
    else:
        f = tmp_path / "in.json"
        if label == "over-long integer literal":
            f.write_text('{"a": ' + "1" * 4400 + "}", encoding="utf-8")
        elif label == "deep nesting":
            # built as text: with `json.dumps` the preparation itself recurses on 3.10 and 3.11
            f.write_text("[" * 2000 + "1" + "]" * 2000, encoding="utf-8")
        else:
            f.write_bytes(b'{"a": "caf\xe9"}')
        target = str(f)
    assert cli(["size", target]) == 2
    capsys.readouterr()
