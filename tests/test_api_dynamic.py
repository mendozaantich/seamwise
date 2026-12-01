# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""In-process dynamic tests of the HTTP API (quality scenario QS-5): random and hostile requests never
produce a server error, a stack trace or a missing security header. The OWASP ZAP scan in CI
(.github/workflows/dast.yml) runs the same idea against the container."""

import json

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from seamwise.api import SECURITY_HEADERS, create_app  # noqa: E402

CLIENT = TestClient(create_app(), raise_server_exceptions=False)
json_values = st.recursive(
    st.none() | st.booleans() | st.integers() | st.floats(allow_nan=False) | st.text(max_size=40),
    lambda inner: st.lists(inner, max_size=5) | st.dictionaries(st.text(max_size=20), inner, max_size=8),
    max_leaves=30,
)


@settings(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(body=json_values)
def test_random_json_never_causes_a_server_error(body):
    r = CLIENT.post("/v1/size", content=json.dumps(body))
    assert r.status_code < 500, r.text
    assert "Traceback" not in r.text
    for k in SECURITY_HEADERS:
        assert k in r.headers


@settings(max_examples=60, deadline=None)
@given(raw=st.binary(max_size=200))
def test_raw_bytes_are_rejected_cleanly(raw):
    r = CLIENT.post("/v1/size", content=raw)
    assert r.status_code < 500


@pytest.mark.parametrize("rid", ["abc-123", "x" * 65, "evil\r\nSet-Cookie: a=b", "<script>", "../../etc/passwd"])
def test_request_id_cannot_inject_headers_or_logs(rid):
    r = CLIENT.get(
        "/healthz", headers={"X-Request-ID": rid.encode("latin-1", "ignore").decode("latin-1").replace("\r\n", " ")}
    )
    out = r.headers["X-Request-ID"]
    assert out == rid if rid == "abc-123" else (out != rid and len(out) == 32)


HOSTILE_BODIES = [
    ("nested_lists", "[" * 20_000 + "]" * 20_000),
    ("nested_objects", '{"a":' * 20_000 + "1" + "}" * 20_000),
    # more than 4300 digits: CPython refuses the int conversion with a plain ValueError
    ("huge_integer", '{"severity": ' + "9" * 100_000 + "}"),
    ("infinity", '{"a":1e999}'),
    ("negative_infinity", '{"a":-1e999}'),
    ("nan", '{"a":NaN}'),
    ("null_byte_key", r'{"\u0000": 1}'),
    ("lone_surrogate", r'{"a":"\ud800"}'),
    ("byte_order_mark", '\ufeff{"a":1}'),
    ("duplicate_keys", '{"a":1,"a":2,"a":3}'),
    ("bare_null", "null"),
    ("bare_string", '"x"'),
    ("truncated", '{"a":'),
    ("control_characters", r'{"a":"\u0007\u001b[31m"}'),
]


@pytest.mark.parametrize("name,body", HOSTILE_BODIES, ids=[n for n, _ in HOSTILE_BODIES])
def test_hostile_bodies_never_reach_a_server_error(name, body):
    """Every one of these is a rejection, not a crash. The two that have bitten us were a deeply
    nested body (RecursionError) and a number past CPython's integer-conversion limit (ValueError):
    both escaped the handler and surfaced as 500 on some interpreter versions but not others."""
    r = CLIENT.post("/v1/size", content=body)
    assert r.status_code < 500, (name, r.status_code, r.text[:200])
    assert "Traceback" not in r.text


VALID_BODY = {
    "problem_id": "P1",
    "archetype": "steady_state",
    "root_cause": "process",
    "time_hours": 40,
    "cost_pct": 2.0,
    "impact_pct": 5.0,
    "additional_units": 1,
    "external_parties": 0,
    "enterprise_wide": False,
    "reversibility_band": 3,
    "escalation_test_met": False,
    "authority_change_across_units": False,
    "criticality": "none",
}


def test_the_canonical_body_is_actually_valid():
    """If this body ever stops sizing cleanly, the null sweep below is passing for the wrong reason."""
    assert CLIENT.post("/v1/size", json=VALID_BODY).status_code == 200


@pytest.mark.parametrize("field", sorted(VALID_BODY))
def test_a_null_in_any_single_field_is_rejected_not_a_server_error(field):
    """A caller that leaves a field out and a caller that sends it as null look the same in JSON, and
    both happen -- a serializer that writes every key, a spreadsheet with an empty cell, a BI tool
    exporting a blank. `external_parties: null` used to reach the engine's arithmetic as None and come
    back a 500: `.get(name, 0)` returns the default only when the key is absent, never when it is
    present and null. The random-body property test above cannot find this class, because it would
    have to generate the exact valid field set and then null one member of it."""
    r = CLIENT.post("/v1/size", json={**VALID_BODY, field: None})
    assert r.status_code < 500, (field, r.status_code, r.text[:200])
    assert "Traceback" not in r.text


def test_invalid_utf8_is_rejected_cleanly():
    r = CLIENT.post("/v1/size", content=b"\xff\xfe\x00{")
    assert r.status_code == 400


def test_deeply_nested_json_is_rejected_not_a_server_error():
    """How deep JSON has to be before the parser runs out of stack varies by interpreter version, so a
    body that parses on one Python is a RecursionError on another. Either way it must not be a 500."""
    r = CLIENT.post("/v1/size", content="[" * 20_000 + "]" * 20_000)
    assert r.status_code in (400, 413, 422), r.status_code
    assert "Traceback" not in r.text


def test_hostile_payloads():
    for body in ('{"problem_id": "' + "A" * 2_000_000 + '"}', "[" * 5000 + "]" * 5000, '{"a":1e999}'):
        r = CLIENT.post("/v1/size", content=body)
        assert r.status_code in (400, 413, 422), r.status_code
    r = CLIENT.post("/v1/size", content=json.dumps([{}] * 501))
    assert r.status_code == 413
    assert CLIENT.get("/v1/ruleset").headers["Content-Security-Policy"].startswith("default-src 'none'")
