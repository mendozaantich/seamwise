# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Measure the quality-attribute scenarios (docs/QUALITY-SCENARIOS.md): engine latency and throughput, API
latency for single and batch requests, and a load and stress ramp against a real uvicorn server.

    python tools/loadtest.py --out docs/perf/results.json

Numbers depend on the machine; the file records it. The CI performance budgets (tests/test_performance.py)
are set well above the measured values so that they catch regressions, not machine noise."""

from __future__ import annotations

import argparse
import json
import os
import platform
import random
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from seamwise import input_to_dict, size
from seamwise import running_case as rc
from seamwise.model import SizingInput


def cases(n: int, seed: int = 7) -> list[SizingInput]:
    rnd = random.Random(seed)  # noqa: S311 - synthetic test data, not cryptography
    base = [rc.A, rc.B, rc.C, rc.D, rc.E]
    out = []
    for i in range(n):
        b = base[i % len(base)]
        out.append(
            SizingInput(
                f"P{i}",
                b.archetype,
                b.root_cause,
                time_hours=round(rnd.uniform(1, 200), 1),
                cost_pct=round(rnd.uniform(0.05, 9), 2),
                impact_pct=round(rnd.uniform(0.5, 45), 1),
                additional_units=rnd.randint(0, 6),
                external_parties=rnd.randint(0, 2),
                reversibility_band=rnd.randint(1, 5),
                escalation_test_met=rnd.random() < 0.5,
            )
        )
    return out


def pct(xs: list[float], p: float) -> float:
    s = sorted(xs)
    return round(s[min(len(s) - 1, round(p / 100 * (len(s) - 1)))], 3)


def engine(n: int) -> dict[str, float]:
    cs = cases(n)
    lat = []
    t0 = time.perf_counter()
    for c in cs:
        a = time.perf_counter()
        size(c)
        lat.append((time.perf_counter() - a) * 1000)
    total = time.perf_counter() - t0
    return {
        "n": n,
        "p50_ms": pct(lat, 50),
        "p95_ms": pct(lat, 95),
        "p99_ms": pct(lat, 99),
        "per_second": round(n / total),
    }


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def server(workers: int):
    port = _free_port()
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")}
    proc = subprocess.Popen(  # noqa: S603 - fixed arguments
        [
            sys.executable,
            "-m",
            "uvicorn",
            "--factory",
            "seamwise.api:create_app",
            "--port",
            str(port),
            "--workers",
            str(workers),
            "--log-level",
            "warning",
        ],
        env=env,
    )
    import httpx

    for _ in range(100):
        try:
            if httpx.get(f"http://127.0.0.1:{port}/healthz", timeout=1).status_code == 200:
                return proc, port
        except httpx.HTTPError:
            time.sleep(0.1)
    proc.terminate()
    raise RuntimeError("server did not start")


def load(port: int, concurrency: int, requests: int, batch: int = 1) -> dict[str, float]:
    import httpx

    payloads = [input_to_dict(c) for c in cases(max(requests, batch), seed=concurrency)]
    url = f"http://127.0.0.1:{port}/v1/size"
    lat: list[float] = []
    errors = 0
    with httpx.Client(limits=httpx.Limits(max_connections=concurrency)) as client:

        def one(i: int) -> None:
            nonlocal errors
            body = payloads[i % len(payloads)] if batch == 1 else payloads[:batch]
            a = time.perf_counter()
            try:
                r = client.post(url, json=body, timeout=10)
                ok = r.status_code == 200
            except httpx.HTTPError:
                ok = False
            lat.append((time.perf_counter() - a) * 1000)
            if not ok:
                errors += 1

        t0 = time.perf_counter()
        with ThreadPoolExecutor(concurrency) as ex:
            list(ex.map(one, range(requests)))
        total = time.perf_counter() - t0
    return {
        "concurrency": concurrency,
        "requests": requests,
        "batch": batch,
        "p50_ms": pct(lat, 50),
        "p95_ms": pct(lat, 95),
        "p99_ms": pct(lat, 99),
        "requests_per_second": round(requests / total, 1),
        "error_rate": round(errors / requests, 4),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="docs/perf/results.json")
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()
    res: dict[str, object] = {
        "measured_at": datetime.now(timezone.utc).isoformat(),
        "machine": {
            "python": platform.python_version(),
            "cpus": os.cpu_count(),
            "system": platform.system(),
            "machine": platform.machine(),
        },
        "engine": engine(20000),
    }
    proc, port = server(args.workers)
    try:
        res["api_single"] = load(port, 8, 2000)
        print("single done", file=sys.stderr, flush=True)
        res["api_batch_500"] = load(port, 4, 40, batch=500)
        print("batch done", file=sys.stderr, flush=True)
        res["stress_ramp"] = []
        for c in (10, 50, 100, 200):
            res["stress_ramp"].append(load(port, c, max(500, 20 * c)))  # type: ignore[union-attr]
            print("ramp", c, file=sys.stderr, flush=True)
        proc.kill()  # fault injection: the server disappears mid-test
        proc.wait(timeout=10)
        res["server_killed"] = load(port, 4, 40)
    finally:
        if proc.poll() is None:
            proc.terminate()
    Path(args.out).write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
