"""
Minimal 50-user concurrent load test for Stefab API (stdlib-only).

Measures login + key read endpoints under concurrent load and reports counts,
error rate, and latency percentiles (p50/p95/p99/max). Runs against an
isolated environment; does not modify live Neon.

Usage (example):
  TEST_BASE_URL=http://127.0.0.1:8013 \
  TEST_ADMIN_EMAIL=admin@stefab.in TEST_ADMIN_PASSWORD=TestAdmin!2026 \
  TEST_PM_EMAIL=production@stefab.in TEST_PM_PASSWORD=TestProd!2026 \
  python scripts/load_test_50users.py
"""
from __future__ import annotations

import json
import os
import statistics
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE_URL = os.environ.get("TEST_BASE_URL", "http://127.0.0.1:8013").rstrip("/")
ADMIN_EMAIL = os.environ.get("TEST_ADMIN_EMAIL", "admin@stefab.in")
ADMIN_PASSWORD = os.environ.get("TEST_ADMIN_PASSWORD", "TestAdmin!2026")
PM_EMAIL = os.environ.get("TEST_PM_EMAIL", "production@stefab.in")
PM_PASSWORD = os.environ.get("TEST_PM_PASSWORD", "TestProd!2026")
USERS = int(os.environ.get("LOAD_USERS", "50"))
ROUNDS = int(os.environ.get("LOAD_ROUNDS", "2"))  # requests per user per endpoint group

_lock = threading.Lock()
latencies_ms: list[float] = []
errors: list[str] = []
status_counts: dict[int, int] = {}


def record(lat_ms: float, status: int, err: str | None = None):
    with _lock:
        latencies_ms.append(lat_ms)
        status_counts[status] = status_counts.get(status, 0) + 1
        if err:
            errors.append(err)


def req(method: str, path: str, data=None, token: str | None = None, timeout: float = 30.0):
    url = BASE_URL + path
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = json.dumps(data).encode() if data is not None else None
    r = urllib.request.Request(url, data=body, headers=headers, method=method)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            resp.read()
            ms = (time.perf_counter() - t0) * 1000
            record(ms, resp.status)
            return resp.status, None
    except urllib.error.HTTPError as e:
        try:
            e.read()
        except Exception:
            pass
        ms = (time.perf_counter() - t0) * 1000
        record(ms, e.code, f"HTTP {e.code} {method} {path}")
        return e.code, str(e.code)
    except Exception as e:
        ms = (time.perf_counter() - t0) * 1000
        record(ms, 0, f"ERR {method} {path}: {e}")
        return 0, str(e)


def user_flow(idx: int):
    # Alternate admin/pm to exercise both roles; login each flow (real auth load)
    if idx % 2 == 0:
        email, password, role = ADMIN_EMAIL, ADMIN_PASSWORD, "admin"
    else:
        email, password, role = PM_EMAIL, PM_PASSWORD, "pm"

    # login
    url = BASE_URL + "/auth/login"
    headers = {"Content-Type": "application/json"}
    body = json.dumps({"email": email, "password": password}).encode()
    t0 = time.perf_counter()
    token = None
    try:
        r = urllib.request.Request(url, data=body, headers=headers, method="POST")
        with urllib.request.urlopen(r, timeout=30) as resp:
            payload = json.loads(resp.read().decode() or "{}")
            token = payload.get("access_token")
            record((time.perf_counter() - t0) * 1000, resp.status)
    except urllib.error.HTTPError as e:
        try:
            e.read()
        except Exception:
            pass
        record((time.perf_counter() - t0) * 1000, e.code, f"HTTP {e.code} login {role}")
        return
    except Exception as e:
        record((time.perf_counter() - t0) * 1000, 0, f"ERR login {role}: {e}")
        return

    if not token:
        record(0, 0, f"no token {role}")
        return

    for _ in range(ROUNDS):
        req("GET", "/health")
        req("GET", "/auth/me", token=token)
        req("GET", "/dashboard/summary", token=token)
        req("GET", "/forecast/status", token=token)
        if role == "admin":
            req("GET", "/system/status", token=token)
        # branch-scoped reads (client normally adds branch_id; endpoint still exercises scope logic)
        req("GET", "/orders?limit=10", token=token)
        req("GET", "/inventory/components", token=token)


def percentile(sorted_vals, p):
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    if f == c:
        return sorted_vals[f]
    return sorted_vals[f] + (k - f) * (sorted_vals[c] - sorted_vals[f])


def main():
    print(f"LOAD_TEST_START base={BASE_URL} users={USERS} rounds={ROUNDS}")
    # warmup/health
    s, _ = req("GET", "/health")
    if s != 200:
        print(f"WARN health={s}")

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=USERS) as ex:
        futures = [ex.submit(user_flow, i) for i in range(USERS)]
        for f in as_completed(futures):
            f.result()
    wall = time.perf_counter() - t0

    vals = sorted(latencies_ms)
    total = len(vals)
    ok = sum(1 for c in status_counts if 200 <= c < 400)  # by status bucket count below instead
    success = sum(n for code, n in status_counts.items() if 200 <= code < 300)
    failed = total - success
    err_rate = (failed / total * 100.0) if total else 0.0

    print(f"LOAD_TEST_DONE wall_s={wall:.2f} total_requests={total} success={success} failed={failed} error_rate_pct={err_rate:.2f}")
    print(f"latency_ms p50={percentile(vals,50):.1f} p95={percentile(vals,95):.1f} p99={percentile(vals,99):.1f} max={max(vals) if vals else 0:.1f} avg={statistics.mean(vals) if vals else 0:.1f}")
    print("status_counts=" + json.dumps(dict(sorted(status_counts.items())), sort_keys=True))
    # sample unique errors (capped)
    uniq = []
    seen = set()
    for e in errors:
        if e not in seen:
            seen.add(e)
            uniq.append(e)
        if len(uniq) >= 10:
            break
    print("error_samples=" + json.dumps(uniq))
    # basic pass criteria: server stayed up and error rate not dominated by 5xx
    server_errors = sum(n for code, n in status_counts.items() if code >= 500 or code == 0)
    print(f"server_5xx_or_transport={server_errors}")
    if server_errors == 0 and err_rate < 5.0:
        print("LOAD_TEST_RESULT=PASS")
    else:
        print("LOAD_TEST_RESULT=REVIEW")


if __name__ == "__main__":
    main()
