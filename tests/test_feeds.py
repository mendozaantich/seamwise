# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Data feeds (framework v1.7, Section 12.7): contracts filter by field, never by value; lockers and connectors
expose nothing beyond the contract; external items only propose; autonomy is earned and lost with evidence."""

import json
from datetime import date, timedelta
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from seamwise.ai.oversight import GovernanceDecision
from seamwise.audit import AuditLog, verify
from seamwise.errors import AccessDenied, ValidationError
from seamwise.feeds import (
    PROMOTE_AFTER,
    AllowList,
    Channel,
    ConnectorScope,
    DataContract,
    ExternalSource,
    FeedState,
    FieldSpec,
    Locker,
    Mode,
    coverage,
    decide,
    declared_event,
    from_dict,
    load_rows,
    propose,
    reconcile,
    transform,
)
from seamwise.feeds.demo import PRICES, T0, TENANT, WORK_ORDERS, _registry, run
from seamwise.monitoring import trigger
from seamwise.running_case import ARCH as CATALYST_ARCH
from seamwise.running_case import CATALYST

CHARTER = GovernanceDecision(
    {}, "Board", "CEO", "CIO", {"legal": "L", "operations": "O", "finance": "F"}, "minutes", date(2026, 1, 2),
    max_feed_mode="automatic",
)  # fmt: skip

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = Draft202012Validator(json.loads((ROOT / "schemas/data-contract.v0.schema.json").read_text()))


def rows(*vals):
    return [{"observed_on": f"2026-03-{i + 1:02d}", "value": v} for i, v in enumerate(vals)]


def test_contracts_validate_and_match_the_schema():
    for c in (WORK_ORDERS, PRICES):
        SCHEMA.validate(c.to_dict())
        assert from_dict(c.to_dict()) == c
    with pytest.raises(ValidationError):
        DataContract("C", "x", "s", "o", "meso", Mode.MANUAL, Channel.FORM, (FieldSpec("value", "number"),))
    with pytest.raises(ValidationError, match="layer"):
        DataContract("C", "x", "s", "o", "galactic", Mode.MANUAL, Channel.FORM, WORK_ORDERS.fields)
    with pytest.raises(ValidationError, match="automatic"):
        DataContract("C", "x", "s", "o", "meso", Mode.AUTOMATIC, Channel.LOCKER, WORK_ORDERS.fields)
    with pytest.raises(ValidationError, match="hours"):
        DataContract("C", "x", "s", "o", "meso", Mode.AUTOMATIC, Channel.CONNECTOR, WORK_ORDERS.fields)
    with pytest.raises(ValidationError, match="restricted"):
        DataContract(
            "C", "x", "s", "o", "macro", Mode.MANUAL, Channel.EXTERNAL,
            (*WORK_ORDERS.fields, FieldSpec("who", "text", restricted=True)), series_id="S",
        )  # fmt: skip


def test_filter_by_field_never_by_value():
    data = rows(12, 1e6, 0.0)
    for r in data:
        r["technician"] = "A. Rivera"
    b = transform(data, WORK_ORDERS, recorded_by="t")
    assert [o.value for o in b.accepted] == [12, 1e6, 0.0]  # an extreme value is kept
    assert b.dropped_fields["technician"] == 3 and all("technician" not in o.fields for o in b.accepted)


def test_quarantine_keeps_the_reason_and_nothing_disappears():
    data = [*rows(12, -1), {"observed_on": "2026-03-01", "value": 5}, {"observed_on": "bad", "value": 1},
            {"observed_on": "2026-03-09"}]  # fmt: skip
    b = transform(data, WORK_ORDERS, recorded_by="t")
    reasons = [q.reason for q in b.quarantined]
    assert b.rows == len(data) and len(b.accepted) == 1
    assert any("impossible" in r for r in reasons) and any("duplicate" in r for r in reasons)
    assert any("not a valid date" in r for r in reasons) and any("missing" in r for r in reasons)
    assert b.quarantine_rate == pytest.approx(0.8)


def test_provenance_on_every_accepted_observation():
    b = transform(rows(12), WORK_ORDERS, recorded_by="export-job", file_digest_hex="ab" * 32)
    prov = b.accepted[0].provenance
    assert prov["recorded_by"] == "export-job" and prov["contract_digest"] == WORK_ORDERS.digest()[:16]
    assert prov["origin"] == "measured" and prov["channel"] == "locker" and prov["file_digest"] == "ab" * 8


def test_restricted_fields_must_arrive_encrypted():
    base = WORK_ORDERS.to_dict()
    c = from_dict({**base, "fields": [*base["fields"], {"name": "reporter", "kind": "text", "restricted": True}]})
    clear = transform([{"observed_on": "2026-03-01", "value": 1, "reporter": "J. Doe"}], c, recorded_by="t")
    assert "encrypted at source" in clear.quarantined[0].reason
    env = json.dumps({"enc": "seamwise-enc-1", "kid": "k1", "n": "x", "ct": "y"})
    ok = transform([{"observed_on": "2026-03-01", "value": 1, "reporter": env}], c, recorded_by="t")
    assert len(ok.accepted) == 1 and ok.accepted[0].fields["reporter"]["enc"] == "seamwise-enc-1"


def test_csv_and_json_loading():
    assert load_rows(b"observed_on,value\n2026-03-01,12\n", "f.csv") == [{"observed_on": "2026-03-01", "value": "12"}]
    assert load_rows(b'[{"observed_on": "2026-03-01", "value": 12}]', "f.json")[0]["value"] == 12
    with pytest.raises(ValidationError):
        load_rows(b"x", "f.xlsx")


def test_locker_is_time_limited_named_and_contained(tmp_path):
    lk = Locker(tmp_path / "lk", WORK_ORDERS, frozenset({"job"}), T0, T0 + timedelta(hours=1))
    lk.deposit("job", "a.csv", b"observed_on,value\n2026-03-01,12\n", T0)
    with pytest.raises(AccessDenied):
        lk.deposit("intruder", "b.csv", b"", T0)
    with pytest.raises(AccessDenied, match="closed"):
        lk.deposit("job", "b.csv", b"", T0 + timedelta(hours=2))
    with pytest.raises(ValidationError):
        lk.deposit("job", "../escape.csv", b"", T0)
    with pytest.raises(ValidationError, match="append-only"):
        lk.deposit("job", "a.csv", b"", T0)
    (tmp_path / "outside.csv").write_text("observed_on,value\n2026-03-02,99\n")
    (tmp_path / "lk" / "sub").mkdir()
    (tmp_path / "lk" / "sub" / "x.csv").write_text("observed_on,value\n2026-03-03,1\n")
    (batch,) = lk.read("feed")
    assert [o.value for o in batch.accepted] == [12]  # only the locker's own files
    assert lk.read("feed", skip=["a.csv"]) == []


def test_connector_scope_is_read_only_declared_fields_and_window():
    auto = WORK_ORDERS.with_mode(Mode.AUTOMATIC, Channel.CONNECTOR, (1, 3))
    ConnectorScope(auto, frozenset({"value", "observed_on"}), True, "view wo_close_v").check(T0.replace(hour=2))
    with pytest.raises(AccessDenied, match="does not declare"):
        ConnectorScope(auto, frozenset({"value", "salary"}), True, "view").check()
    with pytest.raises(AccessDenied, match="read-only"):
        ConnectorScope(auto, frozenset({"value"}), False, "view").check()
    with pytest.raises(AccessDenied, match="window"):
        ConnectorScope(auto, frozenset({"value"}), True, "view").check(T0.replace(hour=12))


def test_external_series_need_the_allow_list_and_two_signatories():
    allow = AllowList(TENANT, _registry())
    src = ExternalSource(
        "s", "Stats", "stats.example.gov", "macro_socioeconomic", ("PRICE-INDEX-ALL",), "sponsor-1", "officer-1"
    )
    with pytest.raises(AccessDenied, match="not on the allow-list"):
        allow.ingest_series(PRICES, rows(100.0), at=T0)
    with pytest.raises(AccessDenied, match="two different"):
        allow.add(ExternalSource("x", "X", "x.gov", "macro", (), "sponsor-1", "sponsor-1"), T0)
    allow.add(src, T0)
    assert len(allow.ingest_series(PRICES, rows(100.0, 100.4), at=T0).accepted) == 2
    assert allow.allows_url("https://data.stats.example.gov/x") and not allow.allows_url(
        "https://stats.example.gov.evil.net"
    )


def test_candidate_events_only_propose_and_the_sponsor_decides():
    allow = AllowList(TENANT, _registry())
    allow.add(
        ExternalSource("g", "Gazette", "gazette.example.gov", "macro_political", (), "sponsor-1", "officer-1"), T0
    )
    cands, rejected = propose(allow, [
        {"url": "https://gazette.example.gov/n/1", "title": "New rule", "published_on": "2026-03-20"},
        {"url": "https://rumors.example.net/p", "title": "Rumor", "published_on": "2026-03-20"},
        {"url": "https://gazette.example.gov/n/2", "title": "Undated"}])  # fmt: skip
    assert len(cands) == 1 and len(rejected) == 2
    with pytest.raises(AccessDenied, match="until the sponsor declares"):
        declared_event(cands[0])
    with pytest.raises(AccessDenied):
        decide(allow, cands[0], "officer-1", True, "reason", T0)
    with pytest.raises(ValidationError):
        decide(allow, cands[0], "sponsor-1", True, " ", T0)
    dismissed = decide(allow, cands[0], "sponsor-1", False, "no effect on the depot", T0)
    with pytest.raises(AccessDenied):
        declared_event(dismissed)
    ok = decide(allow, cands[0], "sponsor-1", True, "affects approvals", T0)
    assert trigger(CATALYST, [], CATALYST_ARCH, declared_event=declared_event(ok)).rule.startswith("d:")


def _feed(tmp_path, name="feeds.jsonl"):
    """A feed that can be promoted carries a log: a move up the ladder has to leave a record."""
    return FeedState(WORK_ORDERS.with_mode(Mode.MANUAL, Channel.LOCKER), log=AuditLog(tmp_path / name))


def test_autonomy_is_earned_with_clean_cycles_and_lost_at_the_first_discrepancy(tmp_path):
    reg = _registry()
    st = _feed(tmp_path)
    d0 = date(2026, 1, 5)
    for k in range(PROMOTE_AFTER - 1):
        st.record(reconcile({d0: 1.0}, {d0: 1.0}, d0 + timedelta(weeks=k)))
    with pytest.raises(ValidationError, match="in a row"):
        st.promote(reg, TENANT, "sponsor-1", at=T0, charter=CHARTER)
    st.record(reconcile({d0: 1.0}, {d0: 1.0}, d0))
    with pytest.raises(AccessDenied):
        st.promote(reg, TENANT, "officer-1", at=T0, charter=CHARTER)
    assert st.promote(reg, TENANT, "sponsor-1", at=T0, charter=CHARTER).mode is Mode.SEMIAUTOMATIC
    for _ in range(PROMOTE_AFTER):
        st.record(reconcile({d0: 1.0}, {d0: 1.0}, d0))
    with pytest.raises(AccessDenied, match="governance and security officer"):
        st.promote(reg, TENANT, "sponsor-1", window_utc=(1, 3), at=T0, charter=CHARTER)
    auto = st.promote(reg, TENANT, "sponsor-1", "officer-1", window_utc=(1, 3), at=T0, charter=CHARTER)
    assert auto.mode is Mode.AUTOMATIC and auto.channel is Channel.CONNECTOR
    st.record(reconcile({d0: 1.0}, {d0: 1.1, d0 + timedelta(days=1): 2.0}, d0))  # mismatch and a missing date
    assert st.mode is Mode.SEMIAUTOMATIC and st.contract.channel is Channel.LOCKER and st.clean_cycles == 0
    with pytest.raises(ValidationError, match="already automatic"):
        FeedState(auto, log=AuditLog(tmp_path / "b.jsonl")).promote(
            reg, TENANT, "sponsor-1", "officer-1", at=T0, charter=CHARTER
        )


def test_coverage_shows_where_monitoring_is_blind():
    cov = coverage(
        [WORK_ORDERS, PRICES], {"FEED-WO-CLOSE": date(2026, 3, 1), "FEED-PRICE-INDEX": None}, date(2026, 3, 10)
    )
    assert cov["coverage"] == 0.5 and cov["stale"] == ["FEED-PRICE-INDEX"]
    assert coverage([], {}, date(2026, 3, 10))["coverage"] == 0.0


def test_demo_feeds_the_running_case_trigger():
    out = run()
    assert out["locker"]["series_h"] == [12.0, 12.0, 48.0, 48.0]  # the catalyst of Section 2.3
    assert out["locker"]["trigger"]["rule"].startswith("b:") and out["locker"]["dropped_fields"] == {"technician": 7}
    assert len(out["locker"]["quarantined"]) == 3 and "may not deposit" in out["locker"]["deposit_by_unknown_party"]
    assert out["external"]["rejected"][0]["reason"] == "publisher not on the allow-list"
    assert out["external"]["trigger"].startswith("d:") and out["autonomy"]["mode_now"] == "manual"
    assert out["coverage"]["coverage"] == 0.5


def test_cli_feed_check(tmp_path, capsys):
    from seamwise.cli import main

    (tmp_path / "c.json").write_text(json.dumps(WORK_ORDERS.to_dict()))
    (tmp_path / "f.csv").write_text("observed_on,value\n2026-03-01,12\n2026-03-02,-1\n")
    assert main(["feed", "check", "--contract", str(tmp_path / "c.json"), str(tmp_path / "f.csv")]) == 4
    assert json.loads(capsys.readouterr().out)["accepted"] == 1
    assert main(["feed", "demo"]) == 0


def test_feed_autonomy_stops_at_the_mode_set_by_the_three_instances(tmp_path):
    charter = GovernanceDecision(
        {}, "Board", "CEO", "CIO", {"legal": "L", "operations": "O", "finance": "F"}, "minutes", date(2026, 3, 1),
        max_feed_mode="manual",
    )  # fmt: skip
    st = _feed(tmp_path)
    d0 = date(2026, 1, 5)
    for _ in range(PROMOTE_AFTER):
        st.record(reconcile({d0: 1.0}, {d0: 1.0}, d0))
    with pytest.raises(AccessDenied, match="three validating instances"):
        st.promote(_registry(), TENANT, "sponsor-1", at=T0, charter=charter)


def test_the_charter_is_required_before_any_step_up_the_ladder(tmp_path):
    """12.8 and SOP-13 step 2: the three validating instances set the ceiling before any automation."""
    st = _feed(tmp_path)
    d0 = date(2026, 1, 5)
    for _ in range(PROMOTE_AFTER):
        st.record(reconcile({d0: 1.0}, {d0: 1.0}, d0))
    with pytest.raises(AccessDenied, match="three validating instances"):
        st.promote(_registry(), TENANT, "sponsor-1", at=T0)
    assert st.mode is Mode.MANUAL


def test_an_invented_observation_breaks_the_reconciliation():
    """A feed that only ever adds data must not earn autonomy: a date the source of record does not
    have is as much a failure as a missing one."""
    d0 = date(2026, 1, 5)
    record = {d0: 1.0, d0 + timedelta(days=4): 2.0}
    invented = {d0: 1.0, d0 + timedelta(days=2): 99.0, d0 + timedelta(days=4): 2.0}
    r = reconcile(invented, record, d0)
    assert r.spurious == ((d0 + timedelta(days=2)).isoformat(),)
    assert not r.clean and r.matched == 2 and not r.mismatched and not r.missing

    # a reading after the span the source of record covers is not spurious
    later = {d0: 1.0, d0 + timedelta(days=4): 2.0, d0 + timedelta(days=9): 3.0}
    assert reconcile(later, record, d0).clean

    # and it costs the feed its accumulated cycles
    st = FeedState(WORK_ORDERS.with_mode(Mode.MANUAL, Channel.LOCKER))
    for _ in range(PROMOTE_AFTER):
        st.record(reconcile({d0: 1.0}, {d0: 1.0}, d0))
    st.record(reconcile(invented, record, d0))
    assert st.clean_cycles == 0


def test_every_move_on_the_ladder_leaves_a_chained_record(tmp_path):
    """12.7 and 12.8: how much a feed is allowed to do on its own changes only on record. `history` is a
    plain list in memory and anything holding the object can rewrite it, so the evidence is the
    hash-chained log: a promotion carries who approved it and under whose minutes, and a step down
    carries what failed to reconcile."""
    path = tmp_path / "feeds.jsonl"
    st = _feed(tmp_path)
    d0 = date(2026, 1, 5)
    for _ in range(PROMOTE_AFTER):
        st.record(reconcile({d0: 1.0}, {d0: 1.0}, d0))
    assert not path.read_text().strip(), "a reconciled cycle is not a change of mode"

    st.promote(_registry(), TENANT, "sponsor-1", at=T0, charter=CHARTER)
    st.record(reconcile({d0: 1.0}, {d0: 1.1}, d0))  # a discrepancy sends it back down

    entries = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    assert [e["event"] for e in entries] == ["feed_promoted", "feed_demoted"]

    up, down = entries
    assert up["actor"] == "sponsor-1"
    assert (up["detail"]["from"], up["detail"]["to"]) == ("manual", "semiautomatic")
    assert up["detail"]["charter_minutes"] == CHARTER.minutes_ref
    assert up["detail"]["ceiling"] == CHARTER.max_feed_mode
    assert (down["detail"]["from"], down["detail"]["to"]) == ("semiautomatic", "manual")
    assert down["detail"]["mismatched"] == [d0.isoformat()]

    ok, n, _ = verify(path)
    assert ok and n == 2


def test_a_feed_without_a_log_cannot_be_promoted(tmp_path):
    """The record is not optional for a move up: an unrecorded grant of autonomy is the defect."""
    st = FeedState(WORK_ORDERS.with_mode(Mode.MANUAL, Channel.LOCKER))  # no log
    d0 = date(2026, 1, 5)
    for _ in range(PROMOTE_AFTER):
        st.record(reconcile({d0: 1.0}, {d0: 1.0}, d0))
    with pytest.raises(AccessDenied, match="leave a record"):
        st.promote(_registry(), TENANT, "sponsor-1", at=T0, charter=CHARTER)
    assert st.mode is Mode.MANUAL


@pytest.mark.parametrize(
    "url,allowed",
    [
        ("https://data.stats.example.gov/series.csv", True),
        ("https://stats.example.gov/series.csv", True),
        ("HTTPS://STATS.EXAMPLE.GOV/x", True),
        ("https://stats.example.gov:8443/x", True),
        ("file://stats.example.gov/etc/passwd", False),
        ("ftp://stats.example.gov/x", False),
        ("gopher://stats.example.gov:70/x", False),
        ("http://stats.example.gov/x", False),
        ("//stats.example.gov/x", False),
        ("https://stats.example.gov.evil.net/x", False),
        ("https://stats.example.gov@evil.net/x", False),
    ],
)
def test_the_allow_list_decides_on_the_scheme_before_the_host(url, allowed):
    """An allow-list names the publishers an installation may read, and only over https does the host
    decide what is actually read. `file://stats.example.gov/etc/passwd` parses with an allowed host and
    returns a local path, so a candidate built from it would carry the name of an approved publisher
    and the contents of this machine; `ftp` and `gopher` fail the same way, and a URL with no scheme
    is ambiguous. The host rules still hold on top: a sub-domain passes, a look-alike suffix does not,
    and user info before the host does not move it."""
    allow = AllowList(TENANT, _registry())
    allow.add(ExternalSource("s", "Stats Office", "stats.example.gov", "macro", (), "sponsor-1", "officer-1"), T0)
    assert bool(allow.allows_url(url)) is allowed


# Built as text rather than with `json.dumps`, which would exhaust the stack preparing the case on
# 3.10 and 3.11: a test has to build its input with what it tests, not with what it studies.
DEEPLY_NESTED_JSON = (("[" * 2000) + ("]" * 2000)).encode()

MALFORMED_FILES = [
    # (id, bytes, name) -- every one of these is a file another system actually produces
    ("latin1_csv", "observed_on,value\n2026-03-01,medición\n".encode("latin-1"), "f.csv"),
    ("latin1_json", '[{"observed_on":"2026-03-01","value":"medición"}]'.encode("latin-1"), "f.json"),
    ("repeated_header", b"observed_on,value,value\n2026-03-01,12,999\n", "f.csv"),
    ("row_longer_than_header", b"observed_on,value\n2026-03-01,12,extra\n", "f.csv"),
    ("broken_json", b'[{"observed_on":"2026-03-01"', "f.json"),
    ("json_not_an_array", b'{"observed_on":"2026-03-01"}', "f.json"),
    ("json_array_of_scalars", b"[1,2,3]", "f.json"),
    ("unsupported_extension", b"x", "f.xlsx"),
    # An integer literal CPython refuses to convert (CVE-2020-10735). `JSONDecodeError` does not cover
    # it, so it came out of this boundary as a bare `ValueError` in all four interpreters CI runs.
    ("json_oversized_int_literal", b'[{"value": ' + b"9" * 4400 + b"}]", "f.json"),
    # Refused for different reasons on different interpreters -- the parser's stack on 3.10 and 3.11,
    # the shape check on 3.12 and later -- and it has to be the same answer on all four.
    ("json_nested_too_deeply", DEEPLY_NESTED_JSON, "f.json"),
    # A lone surrogate escape parses, and the string it produces cannot be encoded as UTF-8. Accepted
    # in silence until 7 December 2026, in a column name and in a value alike.
    ("json_surrogate_in_column_name", b'[{"value": 1, "k\\ud800": 2}]', "f.json"),
    ("json_surrogate_in_value", b'[{"value": "v\\ud800"}]', "f.json"),
    ("json_surrogate_nested_in_value", b'[{"value": {"inner": ["v\\ud800"]}}]', "f.json"),
]


@pytest.mark.parametrize("name,data,filename", MALFORMED_FILES, ids=[i for i, _, _ in MALFORMED_FILES])
def test_a_malformed_feed_file_is_refused_by_name(name, data, filename):
    """`load_rows` is where another system's file enters, so a malformed one has to come back as a
    ValidationError that says which file and what is wrong with it -- not as a UnicodeDecodeError or a
    JSONDecodeError, which tell whoever sent the file nothing they can act on.

    Two of these were silent rather than loud, which is worse. A header that repeats a column made the
    reader keep only the last of them, so a declared field was filled from whichever duplicate came
    last and a whole column vanished with nothing reported. A row with more values than the header has
    columns had its surplus bagged under the key None -- and that misalignment, a separator inside an
    unquoted value or a broken export, is exactly what puts the wrong value in a declared field."""
    with pytest.raises(ValidationError) as exc:
        load_rows(data, filename)
    assert filename in str(exc.value)


def test_a_well_formed_feed_file_still_loads():
    assert load_rows(b"observed_on,value\n2026-03-01,12\n", "f.csv") == [{"observed_on": "2026-03-01", "value": "12"}]
    assert load_rows("﻿observed_on,value\n2026-03-01,12\n".encode(), "f.csv")[0]["observed_on"] == "2026-03-01"
    assert load_rows(b"observed_on,value\n", "f.csv") == []  # a header and no rows is an empty batch
    assert load_rows(b"", "f.csv") == []
    assert load_rows(b"observed_on,value\n2026-03-01\n", "f.csv") == [{"observed_on": "2026-03-01", "value": None}]
    assert load_rows(b'[{"observed_on":"2026-03-01","value":12}]', "f.json")[0]["value"] == 12


def test_the_report_of_a_loaded_feed_can_be_printed_the_way_the_cli_prints_it():
    """The property the surrogate check restores, stated as the command states it.

    `cli.py` ends `seamwise feeds` with `print(json.dumps(batch.report(), ensure_ascii=False))`, and
    the place a lone surrogate killed was that `print`, not the `dumps`: `ensure_ascii=False` hands
    back a string holding the surrogate without complaining, and encoding it to standard output is
    what raised. `digest()` survived by accident, because it dumps with `ensure_ascii` at its default
    and so escapes the surrogate to ASCII. So the file was ingested, the batch transformed and the
    digest computed -- and the command died showing the report of what it had just ingested.

    A probe that measures this with `repr` or with a default `json.dumps` reports success: both escape
    to ASCII. The string itself has to be encoded."""
    rows = load_rows(b'[{"observed_on": "2026-03-01", "value": 12, "spare": "x"}]', "f.json")
    batch = transform(rows, WORK_ORDERS, recorded_by="analyst")
    json.dumps(batch.report(), indent=2, ensure_ascii=False).encode("utf-8")
    assert batch.digest()


def test_the_batch_report_survives_an_undeclared_field_with_no_name():
    """`transform` takes rows from anywhere, not only from `load_rows`: a connector hands it dicts
    directly. One of those rows carrying a key of None put a None beside the column names in
    `dropped_fields`, and sorting them raised a TypeError inside `report()` -- a crash two steps away
    from the file that caused it, in the method whose job is to say what went wrong with the batch."""
    batch = transform(
        [{"observed_on": "2026-03-01", "value": 12, "spare": "x", None: ["surplus"]}],
        WORK_ORDERS,
        recorded_by="analyst",
    )
    assert set(batch.report()["dropped_fields"]) == {"spare", None}
