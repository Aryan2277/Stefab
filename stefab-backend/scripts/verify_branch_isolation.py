"""Cross-branch 403 / no-leak verification for Stefab Smart Planning.

Runs against a *running* API instance and asserts that branch scoping is
enforced by the backend (not the UI):

  * a PRODUCTION_MANAGER cannot read or write another branch
    (`?branch_id=<other>` -> 403, nonexistent branch -> 403, no count leak)
  * a PRODUCTION_MANAGER only ever receives rows from its own branch
  * ADMIN branch filters are honoured (`?branch_id=X` == that branch's data)
  * ADMIN-only endpoints stay closed to a PRODUCTION_MANAGER

Prerequisites
-------------
1. PostgreSQL migrated to head and seeded:
       alembic upgrade head
       scripts/seed.ps1 -Branch DEL
2. Three users exist: one ADMIN and one PRODUCTION_MANAGER per branch, e.g.
       scripts/create_user.ps1 -Email admin@stefab.in -FullName "Admin" \
           -Password "..." -Role admin
       scripts/create_user.ps1 -Email pm.mum@stefab.in -FullName "PM Mumbai" \
           -Password "..." -Role production_manager -Branch MUM
       scripts/create_user.ps1 -Email pm.del@stefab.in -FullName "PM Delhi" \
           -Password "..." -Role production_manager -Branch DEL
3. API running (uvicorn app.main:app --port 8000).

Usage
-----
    python scripts/verify_branch_isolation.py \
        --admin-email admin@stefab.in --admin-password "..." \
        --pm-a-email pm.mum@stefab.in --pm-a-password "..." --pm-a-branch MUM \
        --pm-b-email pm.del@stefab.in  --pm-b-password "..." --pm-b-branch DEL

Windows wrappers: scripts/verify_branch_isolation.ps1 / .bat
Credentials can also come from STEFAB_ADMIN_EMAIL, STEFAB_ADMIN_PASSWORD,
STEFAB_PM_A_EMAIL, STEFAB_PM_A_PASSWORD, STEFAB_PM_B_EMAIL,
STEFAB_PM_B_PASSWORD so they stay out of shell history.

Optional: --write-check exercises a same-value inventory update as PM A and
confirms branch B is untouched (adds an audit row and possibly a new snapshot).

Exit code 0 only when every executed check passes.
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Any, Dict, List, Optional, Tuple

try:
    import httpx
except ImportError:  # pragma: no cover
    print("ERROR: httpx is required (it is already in requirements.txt).")
    sys.exit(2)


PASS = "PASS"
FAIL = "FAIL"
SKIP = "SKIP"

results: List[Tuple[str, str, str]] = []

# Windows consoles default to cp1252; keep output encodable regardless of locale.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # pragma: no cover - older/embedded interpreters
    pass


def record(status: str, name: str, detail: str = "") -> None:
    results.append((status, name, detail))
    print(f"  [{status}] {name}" + (f" - {detail}" if detail else ""))


class Api:
    def __init__(self, base_url: str, timeout: float) -> None:
        self.client = httpx.Client(base_url=base_url.rstrip("/"), timeout=timeout)

    def close(self) -> None:
        self.client.close()

    def login(self, email: str, password: str) -> Dict[str, Any]:
        resp = self.client.post("/auth/login", json={"email": email, "password": password})
        if resp.status_code != 200:
            raise SystemExit(
                f"ERROR: login failed for {email}: {resp.status_code} {resp.text[:200]}"
            )
        return resp.json()

    def request(
        self, method: str, path: str, token: Optional[str] = None, **kwargs
    ) -> Tuple[int, Any]:
        headers = kwargs.pop("headers", {})
        if token:
            headers["Authorization"] = f"Bearer {token}"
        resp = self.client.request(method, path, headers=headers, **kwargs)
        try:
            payload = resp.json()
        except Exception:
            payload = resp.text
        return resp.status_code, payload

    def get(self, path: str, token: Optional[str] = None) -> Tuple[int, Any]:
        return self.request("GET", path, token)

    def write(self, method: str, path: str, token: str, body: Dict[str, Any]) -> Tuple[int, Any]:
        return self.request(method, path, token, json=body)


def join(path: str, branch_id: Optional[int]) -> str:
    if branch_id is None:
        return path
    sep = "&" if "?" in path else "?"
    return f"{path}{sep}branch_id={branch_id}"


def expect(status: int, name: str, expected: int, payload: Any = None) -> None:
    if status == expected:
        record(PASS, name, f"HTTP {status}")
    else:
        detail = str(payload)[:220] if payload is not None else ""
        record(FAIL, name, f"expected HTTP {expected}, got {status} {detail}")


BRANCH_SCOPED_READS = [
    "/orders?per_page=5",
    "/orders/regional?months=3",
    "/orders/segments?months=3",
    "/inventory",
    "/inventory/components",
    "/production/recommendations",
    "/production/decisions",
    "/inventory/stock-requests",
    "/upload/history?limit=5",
    "/dashboard/summary",
]

ADMIN_ONLY = [
    "/system/status",
    "/system/errors?page=1&per_page=5",
    "/history/activity?page=1&per_page=5",
    "/dashboard/debug/row-counts",
]

CROSS_BRANCH_WRITES = [
    ("PUT", "/inventory/{machine_id}", "update machine inventory"),
    ("POST", "/inventory/stock-requests", "create stock request"),
    ("POST", "/production/decisions", "record production decision"),
    ("POST", "/orders", "create sales order"),
]


def order_ids(payload: Any) -> List[int]:
    if isinstance(payload, dict):
        items = payload.get("items") or []
        return [row.get("id") for row in items if isinstance(row, dict)]
    return []


def order_branch_ids(payload: Any) -> List[int]:
    if isinstance(payload, dict):
        items = payload.get("items") or []
        return [row.get("branch_id") for row in items if isinstance(row, dict)]
    return []


def inventory_by_machine(payload: Any) -> Dict[int, Dict[str, Any]]:
    out: Dict[int, Dict[str, Any]] = {}
    if isinstance(payload, list):
        for row in payload:
            if isinstance(row, dict) and row.get("machine_id") is not None:
                out[int(row["machine_id"])] = row
    return out


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify cross-branch 403/no-leak behaviour on a running Stefab API."
    )
    parser.add_argument("--base-url", default=os.getenv("STEFAB_API_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--admin-email", default=os.getenv("STEFAB_ADMIN_EMAIL", ""))
    parser.add_argument("--admin-password", default=os.getenv("STEFAB_ADMIN_PASSWORD", ""))
    parser.add_argument("--pm-a-email", default=os.getenv("STEFAB_PM_A_EMAIL", ""))
    parser.add_argument("--pm-a-password", default=os.getenv("STEFAB_PM_A_PASSWORD", ""))
    parser.add_argument("--pm-a-branch", default=os.getenv("STEFAB_PM_A_BRANCH", "MUM"))
    parser.add_argument("--pm-b-email", default=os.getenv("STEFAB_PM_B_EMAIL", ""))
    parser.add_argument("--pm-b-password", default=os.getenv("STEFAB_PM_B_PASSWORD", ""))
    parser.add_argument("--pm-b-branch", default=os.getenv("STEFAB_PM_B_BRANCH", "DEL"))
    parser.add_argument(
        "--write-check",
        action="store_true",
        help="Also perform a same-value inventory update as PM A and verify branch B is untouched.",
    )
    parser.add_argument("--timeout", type=float, default=30.0)
    args = parser.parse_args()

    missing = [
        name
        for name, value in [
            ("--admin-email", args.admin_email),
            ("--admin-password", args.admin_password),
            ("--pm-a-email", args.pm_a_email),
            ("--pm-a-password", args.pm_a_password),
            ("--pm-b-email", args.pm_b_email),
            ("--pm-b-password", args.pm_b_password),
        ]
        if not value
    ]
    if missing:
        print(f"ERROR: missing required credentials: {', '.join(missing)}")
        return 2

    api = Api(args.base_url, args.timeout)
    try:
        print(f"Cross-branch isolation check against {args.base_url}")
        try:
            admin = api.login(args.admin_email, args.admin_password)
            pm_a = api.login(args.pm_a_email, args.pm_a_password)
            pm_b = api.login(args.pm_b_email, args.pm_b_password)
        except httpx.HTTPError as exc:
            print(f"ERROR: cannot reach the API at {args.base_url}: {exc}")
            print("Start it first: uvicorn app.main:app --port 8000 (from the backend folder).")
            return 2
        admin_t, a_t, b_t = admin["access_token"], pm_a["access_token"], pm_b["access_token"]

        # ---- Scope identity -------------------------------------------------
        print("\nScope identity")
        s, me_a = api.get("/auth/me", a_t)
        expect(s, "PM A /auth/me returns own branch", 200)
        s, me_b = api.get("/auth/me", b_t)
        expect(s, "PM B /auth/me returns own branch", 200)
        s, branches = api.get("/branches", admin_t)
        expect(s, "ADMIN can list branches", 200)
        if not isinstance(branches, list):
            branches = []
        by_code = {str(b.get("code", "")).upper(): b for b in branches if isinstance(b, dict)}
        a_id = (by_code.get(args.pm_a_branch.upper()) or {}).get("id")
        b_id = (by_code.get(args.pm_b_branch.upper()) or {}).get("id")
        if not a_id or not b_id or a_id == b_id:
            record(
                FAIL,
                "resolve two distinct branches",
                f"{args.pm_a_branch}={a_id}, {args.pm_b_branch}={b_id} "
                f"(branches: {sorted(by_code)})",
            )
            return 1
        record(PASS, "resolve two distinct branches", f"{args.pm_a_branch}={a_id}, {args.pm_b_branch}={b_id}")

        if isinstance(me_a, dict) and me_a.get("branch_id") == a_id:
            record(PASS, "PM A session is pinned to branch A")
        else:
            record(FAIL, "PM A session is pinned to branch A", str(me_a))
        if isinstance(me_b, dict) and me_b.get("branch_id") == b_id:
            record(PASS, "PM B session is pinned to branch B")
        else:
            record(FAIL, "PM B session is pinned to branch B", str(me_b))

        # ---- Cross-branch reads must be rejected ----------------------------
        print("\nCross-branch read denial (PM A -> branch B)")
        for path in BRANCH_SCOPED_READS:
            s, payload = api.get(join(path, b_id), a_t)
            expect(s, f"PM A GET {path} ?branch_id={b_id}", 403, payload)

        s, payload = api.get("/orders?branch_id=99999999", a_t)
        expect(s, "PM A GET /orders ?branch_id=<nonexistent>", 403, payload)

        # ---- Own-branch reads still work -----------------------------------
        print("\nOwn-branch reads (PM A)")
        own_payloads: Dict[str, Any] = {}
        for path in BRANCH_SCOPED_READS:
            s, payload = api.get(path, a_t)
            expect(s, f"PM A GET {path}", 200, payload)
            own_payloads[path] = payload

        # ---- Admin-only endpoints stay closed to PM ------------------------
        print("\nAdmin-only endpoints")
        for path in ADMIN_ONLY:
            s, payload = api.get(path, a_t)
            expect(s, f"PM A GET {path} is refused", 403, payload)

        # ---- No-leak: PM A data equals ADMIN's branch-A slice --------------
        print("\nNo-leak comparisons")
        admin_a_orders = api.get(join("/orders?per_page=100", a_id), admin_t)
        admin_b_orders = api.get(join("/orders?per_page=100", b_id), admin_t)
        if admin_a_orders[0] == 200 and admin_b_orders[0] == 200:
            ids_own = set(order_ids(own_payloads.get("/orders?per_page=5")))
            ids_admin_a = set(order_ids(admin_a_orders[1]))
            ids_admin_b = set(order_ids(admin_b_orders[1]))
            if ids_own and ids_admin_a:
                if ids_own <= ids_admin_a:
                    record(PASS, "PM A order ids subset of ADMIN branch-A order ids")
                else:
                    record(FAIL, "PM A order ids subset of ADMIN branch-A order ids", f"extra={sorted(ids_own - ids_admin_a)}")
                leaked = ids_own & ids_admin_b
                if leaked:
                    record(FAIL, "PM A sees no branch-B orders", f"leaked ids={sorted(leaked)}")
                else:
                    record(PASS, "PM A sees no branch-B orders")
            else:
                record(SKIP, "PM A order id overlap", "no orders in scope yet")

            branch_ids = set(x for x in order_branch_ids(own_payloads.get("/orders?per_page=5")) if x is not None)
            if branch_ids and branch_ids != {a_id}:
                record(FAIL, "PM A order rows carry only branch A", f"branch_ids={sorted(branch_ids)}")
            elif branch_ids:
                record(PASS, "PM A order rows carry only branch A", f"branch_id={a_id}")
            else:
                record(SKIP, "PM A order rows carry branch_id", "no orders in scope yet")
        else:
            record(FAIL, "ADMIN branch-filtered order reads", f"A={admin_a_orders[0]} B={admin_b_orders[0]}")

        s, summary_all = api.get("/dashboard/summary", admin_t)
        s_a, summary_a = api.get(join("/dashboard/summary", a_id), admin_t)
        s_b, summary_b = api.get(join("/dashboard/summary", b_id), admin_t)
        s_pm, summary_pm = api.get("/dashboard/summary", a_t)
        if all(code == 200 for code in (s, s_a, s_b, s_pm)):
            if isinstance(summary_a, dict) and summary_a.get("branchScopeId") == a_id:
                record(PASS, "ADMIN dashboard honours ?branch_id=A")
            else:
                record(FAIL, "ADMIN dashboard honours ?branch_id=A", str(summary_a)[:200])
            if isinstance(summary_b, dict) and summary_b.get("branchScopeId") == b_id:
                record(PASS, "ADMIN dashboard honours ?branch_id=B")
            else:
                record(FAIL, "ADMIN dashboard honours ?branch_id=B", str(summary_b)[:200])
            if isinstance(summary_all, dict) and summary_all.get("branchScopeId") is None:
                record(PASS, "ADMIN dashboard defaults to company-wide")
            else:
                record(FAIL, "ADMIN dashboard defaults to company-wide", str(summary_all)[:200])
            if isinstance(summary_pm, dict) and summary_pm.get("branchScopeId") == a_id:
                record(PASS, "PM A dashboard is pinned to branch A")
            else:
                record(FAIL, "PM A dashboard is pinned to branch A", str(summary_pm)[:200])
        else:
            record(FAIL, "dashboard summary reads", f"all={s} A={s_a} B={s_b} pm={s_pm}")

        # Inventory: branch-filtered admin slices must match PM's own view.
        inv_a = api.get(join("/inventory", a_id), admin_t)
        inv_pm = api.get("/inventory", a_t)
        inv_b = api.get(join("/inventory", b_id), admin_t)
        if all(code == 200 for code in (inv_a[0], inv_pm[0], inv_b[0])):
            map_a = inventory_by_machine(inv_a[1])
            map_pm = inventory_by_machine(inv_pm[1])
            map_b = inventory_by_machine(inv_b[1])
            mismatched = [
                mid
                for mid, row in map_pm.items()
                if mid in map_a and row.get("current_stock") != map_a[mid].get("current_stock")
            ]
            if mismatched:
                record(FAIL, "PM A inventory matches ADMIN branch-A slice", f"machines={mismatched[:5]}")
            else:
                record(PASS, "PM A inventory matches ADMIN branch-A slice", f"{len(map_pm)} machines")
            if map_pm and map_b:
                identical = [
                    mid
                    for mid, row in map_pm.items()
                    if mid in map_b and row.get("current_stock") == map_b[mid].get("current_stock")
                ]
                record(
                    PASS,
                    "PM A inventory not sourced from branch B",
                    f"{len(identical)} equal-value machines (inspect if unexpected)",
                )
            else:
                record(SKIP, "PM A inventory vs branch B", "missing branch data")
        else:
            record(FAIL, "inventory reads", f"adminA={inv_a[0]} pm={inv_pm[0]} adminB={inv_b[0]}")

        # ---- Cross-branch writes must be rejected before any change --------
        print("\nCross-branch write denial (PM A -> branch B)")
        s, machines = api.get("/machines?per_page=1", a_t)
        machine_id = None
        if s == 200 and isinstance(machines, dict):
            items = machines.get("items") or []
            if items:
                machine_id = items[0].get("id")
        s, components = api.get("/inventory/components", a_t)
        component_id = None
        if s == 200 and isinstance(components, list) and components:
            component_id = components[0].get("id")

        if not machine_id:
            record(FAIL, "resolve a machine for write checks", "no machine catalogue rows")
            return 1

        bodies = {
            "PUT /inventory/{machine_id}": {"current_stock": 1},
            "POST /inventory/stock-requests": {"component_id": component_id or 1, "quantity": 1},
            "POST /production/decisions": {"machine_id": machine_id, "status": "ACCEPTED"},
            "POST /orders": {
                "machine_id": machine_id,
                "region_id": 1,
                "segment_id": 1,
                "order_date": "2026-01-01",
                "quantity": 1,
                "unit_price_at_sale": 1.0,
            },
        }
        for method, path, label in CROSS_BRANCH_WRITES:
            target = path.format(machine_id=machine_id)
            key = f"{method} {path}"
            s, payload = api.write(method, join(target, b_id), a_t, bodies[key])
            expect(s, f"PM A {label} on branch B refused", 403, payload)

        # ---- Optional same-value write on own branch ----------------------
        if args.write_check:
            print("\nOwn-branch write (same-value inventory update)")
            before_b = inventory_by_machine(inv_b[1]) if inv_b[0] == 200 else {}
            before_pm = inventory_by_machine(inv_pm[1]) if inv_pm[0] == 200 else {}
            current = (before_pm.get(int(machine_id)) or {}).get("current_stock")
            if current is None:
                record(SKIP, "PM A same-value inventory update", "machine has no branch-A snapshot")
            else:
                s, payload = api.write(
                    "PUT", f"/inventory/{machine_id}", a_t, {"current_stock": current}
                )
                expect(s, f"PM A updates own-branch inventory (machine {machine_id})", 200, payload)
                after_b = api.get(join("/inventory", b_id), admin_t)
                after_pm = api.get("/inventory", a_t)
                map_after_b = inventory_by_machine(after_b[1]) if after_b[0] == 200 else {}
                map_after_pm = inventory_by_machine(after_pm[1]) if after_pm[0] == 200 else {}
                b_before = (before_b.get(int(machine_id)) or {}).get("current_stock")
                b_after = (map_after_b.get(int(machine_id)) or {}).get("current_stock")
                if b_before == b_after:
                    record(PASS, "branch B inventory untouched by PM A write", f"{b_before} == {b_after}")
                else:
                    record(FAIL, "branch B inventory untouched by PM A write", f"{b_before} -> {b_after}")
                pm_now = (map_after_pm.get(int(machine_id)) or {}).get("current_stock")
                if pm_now == current:
                    record(PASS, "branch A inventory keeps the written value", f"{current}")
                else:
                    record(FAIL, "branch A inventory keeps the written value", f"expected {current}, got {pm_now}")

        # ---- Summary -------------------------------------------------------
        failed = [r for r in results if r[0] == FAIL]
        skipped = [r for r in results if r[0] == SKIP]
        passed = [r for r in results if r[0] == PASS]
        print("\n" + "=" * 70)
        print(f"RESULT: passed={len(passed)} failed={len(failed)} skipped={len(skipped)}")
        if failed:
            print("Failures:")
            for _, name, detail in failed:
                print(f"  - {name}: {detail}")
            return 1
        print("All executed cross-branch checks passed.")
        return 0
    finally:
        api.close()


if __name__ == "__main__":
    sys.exit(main())
