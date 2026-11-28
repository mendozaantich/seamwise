# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Performance budgets (quality scenarios QS-1 and QS-2). Budgets sit well above the values measured in
docs/perf/results-0.9.0.json, so they fail on regressions, not on machine noise."""

import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from loadtest import cases

from seamwise import input_to_dict, size

ENGINE_BUDGET_MS = 2.0  # p95 per sizing (QS-1)
BATCH_BUDGET_MS = 1500.0  # one API request with 500 sizings (QS-2)


def test_engine_latency_budget():
    cs = cases(3000)
    lat = []
    for c in cs:
        a = time.perf_counter()
        size(c)
        lat.append((time.perf_counter() - a) * 1000)
    lat.sort()
    assert lat[int(0.95 * len(lat))] < ENGINE_BUDGET_MS


def test_api_batch_budget():
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from seamwise.api import create_app

    client = TestClient(create_app())
    body = [input_to_dict(c) for c in cases(500)]
    client.post("/v1/size", json=body[:5])  # warm-up
    a = time.perf_counter()
    r = client.post("/v1/size", json=body)
    elapsed = (time.perf_counter() - a) * 1000
    assert r.status_code == 200 and len(r.json()) == 500
    assert elapsed < BATCH_BUDGET_MS
