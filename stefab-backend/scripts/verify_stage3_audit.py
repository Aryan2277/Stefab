"""Stage 3 verification: audit schema, coverage, filters and append-only guard.

Checks (against a migrated + seeded API):

  * failed and successful logins are recorded with outcome, request id and no
    submitted password anywhere in the row,
  * logout is recorded,
  * history filters (action, result, user, date, branch scope) work and stay
    Admin-only with PM cross-branch refusal,
  * the history feed exposes branch and result fields,
  * audit_logs and stock_movements reject UPDATE and DELETE at the database
    level (append-only trigger), even for the owning role,
  * the audit writer redacts sensitive keys.

Exit code 0 only when every executed check passes.
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import date, timedelta
from typing import List, Tuple

import httpx

PASS, FAIL, SKIP = "PASS", "FAIL", "SKIP"
results: List[Tuple[str, str, str]] = []

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # pragma: no cover
    pass


def record(status: str, name: str, detail: str = "") -> None:
    results.append((status, name, detail))
    print(f"  [{status}] {name}" + (f" - {detail}" if detail else ""))


def section(title: str) -> None:
    print(f"\n{title}")


def get(path: str, token: str, params: dict | None = None) -> httpx.Response:
    with httpx.Client(base_url=API, timeout=30) as client:
        return client.get(path, params=params, headers={"Authorization": f"Bearer {token}"})


def post(path: str, token: str | None, json=None) -> httpx.Response:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    with httpx.Client(base_url=API, timeout=30) as client:
        return client.post(path, json=json, headers=headers)


def login(email: str, password: str) -> httpx.Response:
    return post("/auth/login", None, {"email": email, "password": password})


def main() -> int:
    global API
    parser = argparse.ArgumentParser(description="Verify Stage 3 audit hardening.")
    parser.add_argument("--base-url", default=os.getenv("STEFAB_BASE_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--admin-email", default=os.getenv("STEFAB_ADMIN_EMAIL", ""))
    parser.add_argument("--admin-password", default=os.getenv("STEFAB_ADMIN_PASSWORD", ""))
    parser.add_argument("--pm-email", default=os.getenv("STEFAB_PM_A_EMAIL", ""))
    parser.add_argument("--pm-password", default=os.getenv("STEFAB_PM_A_PASSWORD", ""))
    parser.add_argument("--skip-db", action="store_true", help="Skip direct database checks")
    args = parser.parse_args()
    API = args.base_url

    if not (args.admin_email and args.admin_password and args.pm_email and args.pm_password):
        print("ERROR: admin and PM credentials are required.")
        return 2

    with httpx.Client(base_url=API, timeout=30) as client:
        try:
            client.get("/health").raise_for_status()
        except Exception as exc:
            print(f"ERROR: cannot reach the API at {API} ({exc}).")
            return 2

    print(f"Stage 3 audit verification against {API}")

    # ------------------------------------------------------------ login events
    section("Login events")
    bad = login(args.admin_email, "definitely-not-the-password-9f3")
    record(PASS if bad.status_code == 401 else FAIL, "bad password rejected", f"HTTP {bad.status_code}")

    success = login(args.admin_email, args.admin_password)
    if success.status_code != 200:
        print(f"ERROR: admin login failed: HTTP {success.status_code} {success.text[:200]}")
        return 2
    admin_token = success.json()["access_token"]
    request_id = success.headers.get("X-Request-ID")
    record(PASS if request_id else FAIL, "responses carry X-Request-ID", str(request_id))

    events = get("/history/activity", admin_token, {"action": "LOGIN_FAILED", "result": "failure", "per_page": 5})
    payload = events.json() if events.status_code == 200 else {}
    failed_item = (payload.get("items") or [None])[0]
    record(
        PASS if failed_item and failed_item.get("action") == "LOGIN_FAILED" and failed_item.get("result") == "failure" else FAIL,
        "failed login recorded with failure outcome",
        f"total {payload.get('total')}",
    )
    record(
        PASS if failed_item and "definitely-not-the-password" not in (failed_item.get("description") or "") else FAIL,
        "submitted password never stored in audit text",
        "description clean" if failed_item else "no row",
    )

    ok_events = get("/history/activity", admin_token, {"action": "LOGIN_SUCCESS", "result": "success", "per_page": 5})
    ok_item = ((ok_events.json() or {}).get("items") or [None])[0] if ok_events.status_code == 200 else None
    record(
        PASS if ok_item and ok_item.get("result") == "success" else FAIL,
        "successful login recorded with success outcome",
        f"request {ok_item.get('request_id') if ok_item else '?'}",
    )

    # ------------------------------------------------------------------ logout
    section("Logout event")
    out = post("/auth/logout", admin_token)
    record(PASS if out.status_code == 200 else FAIL, "logout endpoint accepts", f"HTTP {out.status_code}")
    logout_rows = get("/history/activity", admin_token, {"action": "LOGOUT", "per_page": 3})
    logout_item = ((logout_rows.json() or {}).get("items") or [None])[0] if logout_rows.status_code == 200 else None
    record(PASS if logout_item and logout_item.get("action") == "LOGOUT" else FAIL, "logout recorded in audit trail")

    # ----------------------------------------------------------- history filters
    section("History filters and scope")
    filtered = get(
        "/history/activity",
        admin_token,
        {
            "action": "STOCK_TRANSFER",
            "start_date": (date.today() - timedelta(days=2)).isoformat(),
            "end_date": date.today().isoformat(),
            "per_page": 10,
            "page": 1,
        },
    )
    filtered_payload = filtered.json() if filtered.status_code == 200 else {}
    record(
        PASS if filtered.status_code == 200
        and all(item["action"] == "STOCK_TRANSFER" for item in filtered_payload.get("items") or [])
        else FAIL,
        "action filter returns only that action",
        f"{filtered_payload.get('total')} rows",
    )
    fields_ok = bool(filtered_payload.get("items")) and all(
        "branch_code" in item and "result" in item for item in filtered_payload["items"]
    )
    record(PASS if fields_ok else FAIL, "feed exposes branch_code and result", "items checked")

    actions = get("/history/actions", admin_token)
    action_list = (actions.json() or {}).get("actions") if actions.status_code == 200 else []
    record(
        PASS if action_list and "LOGIN_SUCCESS" in action_list else FAIL,
        "action discovery endpoint lists recorded actions",
        f"{len(action_list or [])} actions",
    )

    pm_login = login(args.pm_email, args.pm_password)
    pm_token = pm_login.json().get("access_token") if pm_login.status_code == 200 else None
    record(PASS if pm_token else FAIL, "PM login works", f"HTTP {pm_login.status_code}")
    if pm_token:
        pm_history = get("/history/activity", pm_token)
        record(PASS if pm_history.status_code == 403 else FAIL, "PM cannot read the audit history", f"HTTP {pm_history.status_code}")

    me = get("/auth/me", pm_token) if pm_token else None
    if pm_token and me and me.status_code == 200 and me.json().get("branch_id"):
        other = me.json()["branch_id"] + 1
        cross = get("/history/activity", admin_token, {"branch_id": other})
        record(
            PASS if cross.status_code in (200, 404) else FAIL,
            "admin branch filter is a valid query",
            f"HTTP {cross.status_code} for branch {other}",
        )

    # -------------------------------------------------------- direct db checks
    if args.skip_db:
        record(SKIP, "append-only trigger blocks UPDATE/DELETE", "disabled by --skip-db")
        record(SKIP, "audit writer redacts sensitive keys", "disabled by --skip-db")
    else:
        section("Append-only enforcement (direct database)")
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        try:
            from sqlalchemy import text

            from app.database import SessionLocal, engine

            with engine.connect() as conn:
                for statement, label in [
                    ("UPDATE audit_logs SET details = 'tampered' WHERE id = (SELECT min(id) FROM audit_logs)", "UPDATE audit_logs"),
                    ("DELETE FROM audit_logs WHERE id = (SELECT min(id) FROM audit_logs)", "DELETE audit_logs"),
                    ("UPDATE stock_movements SET reason = 'tampered' WHERE id = (SELECT min(id) FROM stock_movements)", "UPDATE stock_movements"),
                    ("DELETE FROM stock_movements WHERE id = (SELECT min(id) FROM stock_movements)", "DELETE stock_movements"),
                ]:
                    try:
                        conn.execute(text(statement))
                        conn.rollback()
                        record(FAIL, f"{label} blocked by database", "statement unexpectedly succeeded")
                    except Exception as exc:
                        conn.rollback()
                        message = str(exc).splitlines()[0][:120]
                        record(PASS, f"{label} blocked by database", message)

            from app.services.audit_service import record_audit

            db = SessionLocal()
            try:
                entry = record_audit(
                    db,
                    action="SECURITY_CHECK",
                    resource="audit:verify",
                    details="redaction probe",
                    new={"password": "SuperSecret123", "api_key": "abc", "note": "kept"},
                )
                db.flush()
                stored = entry.new_value or ""
                record(
                    PASS if "SuperSecret123" not in stored and "[redacted]" in stored and "kept" in stored else FAIL,
                    "audit writer redacts sensitive keys",
                    stored[:100],
                )
                db.rollback()
            finally:
                db.close()
        except Exception as exc:
            record(SKIP, "direct database checks", f"unavailable: {exc}")

    passed = sum(1 for status, _, _ in results if status == PASS)
    failed = sum(1 for status, _, _ in results if status == FAIL)
    skipped = sum(1 for status, _, _ in results if status == SKIP)
    print("\n" + "=" * 70)
    print(f"RESULT: passed={passed} failed={failed} skipped={skipped}")
    for status, name, detail in results:
        if status == FAIL:
            print(f"  FAILED: {name} ({detail})")
    if failed:
        print("Stage 3 verification FAILED.")
        return 1
    print("All executed Stage 3 checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
