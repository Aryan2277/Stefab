"""Stage 4 verification: security controls, lockout, headers, limits, DB integrity.

Requires a running API and the disposable database it points at. The script
creates its own throw-away users and never touches existing rows except the
login_attempts row of those users.

    venv\\Scripts\\python.exe scripts\\verify_stage4_security.py ^
        --base-url http://127.0.0.1:8010 ^
        --admin-email admin@stefab.in --admin-password TestAdmin!2026 ^
        --log-file /tmp/stefab_stage4_api.log
"""

from __future__ import annotations

import argparse
import os
import sys
import uuid
from pathlib import Path

import httpx

# Allow `python scripts/verify_stage4_security.py` to import the app package.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

PASS, FAIL, SKIP = "PASS", "FAIL", "SKIP"
RESULTS = []


def record(status, name, detail=""):
    RESULTS.append((status, name, detail))
    print(f"  [{status}] {name}" + (f" - {detail}" if detail else ""))


def dsn() -> str | None:
    raw = os.getenv("MIGRATION_DATABASE_URL") or os.getenv("DATABASE_URL")
    return raw.replace("postgresql+psycopg2://", "postgresql://") if raw else None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--admin-email", required=True)
    parser.add_argument("--admin-password", required=True)
    parser.add_argument("--log-file", default=None)
    parser.add_argument("--skip-db", action="store_true")
    args = parser.parse_args()

    base = args.base_url.rstrip("/")
    client = httpx.Client(base_url=base, timeout=30.0)
    tag = uuid.uuid4().hex[:8]
    lock_email = f"lock.test.{tag}@stefab.local"
    lock_password = "LockTest!2026Aa"

    print("Security headers")
    r = client.get("/health")
    required = {
        "x-content-type-options": "nosniff",
        "x-frame-options": "DENY",
        "referrer-policy": "no-referrer",
    }
    for header, expected in required.items():
        record(PASS if r.headers.get(header) == expected else FAIL, f"{header} is {expected}", r.headers.get(header))
    csp = r.headers.get("content-security-policy", "")
    record(PASS if "default-src 'none'" in csp else FAIL, "API responses use a restrictive CSP", csp[:60])
    record(PASS if "strict-transport-security" not in r.headers else FAIL, "HSTS is not sent over plain HTTP")
    docs = client.get("/docs")
    docs_csp = docs.headers.get("content-security-policy", "")
    record(PASS if "cdn.jsdelivr.net" in docs_csp else FAIL, "Swagger UI keeps a working CSP", docs_csp[:60])

    print("\nRequest body limit")
    big = "x" * (3 * 1024 * 1024)
    r = client.post("/auth/login", json={"email": "a@b.invalid", "password": big})
    record(PASS if r.status_code == 413 else FAIL, "3 MB JSON body rejected with 413", f"HTTP {r.status_code}")
    record(PASS if big not in r.text else FAIL, "413 response does not echo the body")

    print("\nPassword policy")
    admin = client.post("/auth/login", json={"email": args.admin_email, "password": args.admin_password})
    if admin.status_code != 200:
        record(FAIL, "admin login for setup", f"HTTP {admin.status_code}: {admin.text[:120]}")
        return finish()
    headers = {"Authorization": f"Bearer {admin.json()['access_token']}"}
    branches = client.get("/branches", headers=headers).json()
    branch_id = branches[0]["id"]

    weak_cases = {
        "short password": "Abc123!",
        "no upper case": "lowercase123",
        "no lower case": "UPPERCASE123",
        "no digit": "NoDigitsHere!",
    }
    for label, pw in weak_cases.items():
        r = client.post(
            "/auth/users",
            headers=headers,
            json={"email": f"weak.{tag}.{label.split()[0]}@stefab.local", "full_name": "Weak Case", "password": pw, "role": "sales", "branch_id": branch_id},
        )
        record(PASS if r.status_code == 422 else FAIL, f"rejects {label}", f"HTTP {r.status_code}")
        record(PASS if pw not in r.text else FAIL, f"422 for {label} does not echo the password")

    created = client.post(
        "/auth/users",
        headers=headers,
        json={"email": lock_email, "full_name": "Lockout Tester", "password": lock_password, "role": "sales", "branch_id": branch_id},
    )
    record(PASS if created.status_code == 201 else FAIL, "strong password accepted", f"HTTP {created.status_code}")

    print("\nAccount lockout")
    statuses = []
    for attempt in range(1, 6):
        r = client.post("/auth/login", json={"email": lock_email, "password": f"Wrong!Pass{attempt}"})
        statuses.append(r.status_code)
    record(PASS if statuses[:4] == [401, 401, 401, 401] else FAIL, "first four failures return 401", str(statuses[:4]))
    record(PASS if statuses[4] == 429 else FAIL, "fifth failure locks the account (429)", str(statuses[4]))
    locked = client.post("/auth/login", json={"email": lock_email, "password": lock_password})
    record(PASS if locked.status_code == 429 else FAIL, "correct password is refused while locked", f"HTTP {locked.status_code}")
    record(PASS if int(locked.headers.get("retry-after", "0")) > 0 else FAIL, "lockout sends Retry-After", locked.headers.get("retry-after"))

    unknown_locked = client.post("/auth/login", json={"email": f"nobody.{tag}@stefab.local", "password": "Wrong!Pass1"})
    record(PASS if unknown_locked.status_code == 401 else FAIL, "unknown email still returns 401, not a lockout hint", f"HTTP {unknown_locked.status_code}")

    conn = None
    if not args.skip_db:
        import psycopg2
        conn = psycopg2.connect(dsn())
        conn.autocommit = True
        cur = conn.cursor()
        cur.execute(
            "SELECT action, result FROM audit_logs WHERE resource = %s ORDER BY timestamp DESC",
            (f"auth:{lock_email}",),
        )
        actions = cur.fetchall()
        record(PASS if any(a == "LOGIN_LOCKED" and res == "failure" for a, res in actions) else FAIL, "lockout is recorded in the audit trail", str(actions[:4]))
        cur.execute("SELECT failed_count, locked_until FROM login_attempts WHERE email = %s", (lock_email,))
        row = cur.fetchone()
        record(PASS if row and row[0] == 5 and row[1] is not None else FAIL, "failed_count=5 with a lock expiry stored", str(row))

        # Test-only reset so the successful-login path can be verified now.
        cur.execute("UPDATE login_attempts SET failed_count = 0, locked_until = NULL WHERE email = %s", (lock_email,))
        cleared = client.post("/auth/login", json={"email": lock_email, "password": lock_password})
        record(PASS if cleared.status_code == 200 else FAIL, "login succeeds after the lock expires/is cleared", f"HTTP {cleared.status_code}")
        cur.execute("SELECT count(*) FROM login_attempts WHERE email = %s", (lock_email,))
        record(PASS if cur.fetchone()[0] == 0 else FAIL, "successful login clears the failure counter")

        client.post("/auth/login", json={"email": lock_email, "password": "Wrong!PassAgain"})
        cur.execute("SELECT failed_count FROM login_attempts WHERE email = %s", (lock_email,))
        counted = cur.fetchone()
        record(PASS if counted and counted[0] == 1 else FAIL, "a single failure is recorded as 1, not a lock", str(counted))
        ok = client.post("/auth/login", json={"email": lock_email, "password": lock_password})
        record(PASS if ok.status_code == 200 else FAIL, "success after one failure still works", f"HTTP {ok.status_code}")

        print("\nDatabase integrity")
        cur.execute(
            """
            SELECT conrelid::regclass::text AS tbl, a.attname AS col
            FROM pg_constraint con
            JOIN pg_attribute a ON a.attrelid = con.conrelid AND a.attnum = ANY(con.conkey)
            WHERE con.contype = 'f'
            """
        )
        fks = cur.fetchall()
        cur.execute("SELECT tablename, indexdef FROM pg_indexes WHERE schemaname = 'public'")
        indexes = cur.fetchall()
        missing = []
        for tbl, col in fks:
            covered = any(
                tbl == t and any(f"({c}" in d or f", {c}" in d or f" {c})" in d or f" {c}," in d for c in [col])
                for t, d in indexes
            )
            if not covered:
                missing.append(f"{tbl}.{col}")
        record(PASS if not missing else FAIL, f"all {len(fks)} FK columns are indexed", ", ".join(missing) or "0 missing")
        conn.close()

    print("\nConnection pool settings")
    from app.database import engine
    pool = engine.pool
    size = pool.size()
    overflow = getattr(pool, "_max_overflow", None)
    record(PASS if size >= 5 else FAIL, "runtime pool size configured", str(size))
    record(PASS if overflow is not None and overflow >= 0 else FAIL, "pool overflow configured", str(overflow))
    record(PASS if getattr(pool, "_pre_ping", False) else FAIL, "pool_pre_ping enabled (drops dead Neon connections)")
    record(PASS if engine.pool._recycle >= 60 else FAIL, "pool_recycle configured", str(engine.pool._recycle))

    if args.log_file:
        print("\nLog hygiene")
        try:
            log_text = open(args.log_file, "r", encoding="utf-8", errors="ignore").read()
        except OSError as exc:
            record(SKIP, "log file readable", str(exc))
        else:
            record(PASS if lock_password not in log_text else FAIL, "test password never appears in API logs")
            record(PASS if "Wrong!Pass" not in log_text else FAIL, "failed-attempt passwords never appear in API logs")
            token = admin.json()["access_token"]
            record(PASS if token not in log_text else FAIL, "access token never appears in API logs")
            record(PASS if "Authorization: Bearer" not in log_text else FAIL, "Authorization headers are not logged")

    return finish()


def finish() -> int:
    passed = sum(1 for s, _, _ in RESULTS if s == PASS)
    failed = sum(1 for s, _, _ in RESULTS if s == FAIL)
    skipped = sum(1 for s, _, _ in RESULTS if s == SKIP)
    print("\n" + "=" * 70)
    print(f"RESULT: passed={passed} failed={failed} skipped={skipped}")
    if failed:
        for status, name, detail in RESULTS:
            if status == FAIL:
                print(f"  FAILED: {name} ({detail})")
        return 1
    print("All executed Stage 4 checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
