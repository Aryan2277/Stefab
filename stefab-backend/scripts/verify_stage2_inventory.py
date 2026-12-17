"""Stage 2 verification: stock ledger, row-locked writes, transfers, scoping.

Runs against a migrated + seeded API (see STATUS.md for the recipe) and checks:

  * every stock change writes exactly one ledger row with a consistent
    before -> after chain (adjustments, component edits, CSV imports),
  * negative stock is rejected and never persisted,
  * the movement ledger honours branch scope (PM -> other branch = 403),
  * ADMIN branch transfers are atomic (two linked rows, source decremented,
    destination incremented, no in-transit state), and invalid transfers fail
    without changing stock,
  * concurrent writes serialise instead of losing updates,
  * the ADMIN company-wide inventory view exposes a branch breakdown, while the
    PM view stays single-branch,
  * /dashboard/summary reports scoped stock alerts.

Exit code 0 only when every executed check passes.
"""

from __future__ import annotations

import argparse
import os
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from typing import List, Tuple

import httpx

PASS = "PASS"
FAIL = "FAIL"
SKIP = "SKIP"

results: List[Tuple[str, str, str]] = []

try:  # Windows consoles default to cp1252; keep output encodable regardless of locale.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # pragma: no cover - older/embedded interpreters
    pass


def record(status: str, name: str, detail: str = "") -> None:
    results.append((status, name, detail))
    print(f"  [{status}] {name}" + (f" - {detail}" if detail else ""))


def section(title: str) -> None:
    print(f"\n{title}")


def _token(client: httpx.Client, email: str, password: str) -> str:
    response = client.post("/auth/login", json={"email": email, "password": password})
    if response.status_code != 200:
        raise SystemExit(
            f"ERROR: login failed for {email}: HTTP {response.status_code} {response.text[:200]}"
        )
    return response.json()["access_token"]


class Session:
    def __init__(self, base_url: str, token: str) -> None:
        self.client = httpx.Client(
            base_url=base_url,
            timeout=60,
            headers={"Authorization": f"Bearer {token}"},
        )

    def get(self, path: str, **kwargs) -> httpx.Response:
        return self.client.get(path, **kwargs)

    def put(self, path: str, **kwargs) -> httpx.Response:
        return self.client.put(path, **kwargs)

    def post(self, path: str, **kwargs) -> httpx.Response:
        return self.client.post(path, **kwargs)


def _machine_row(session: Session, machine_id: int) -> dict | None:
    response = session.get("/inventory")
    if response.status_code != 200:
        return None
    for row in response.json():
        if row.get("machine_id") == machine_id:
            return row
    return None


def _movements(session: Session, **params) -> List[dict]:
    query = "&".join(f"{k}={v}" for k, v in params.items() if v is not None)
    path = f"/inventory/movements?{query}" if query else "/inventory/movements"
    response = session.get(path)
    if response.status_code != 200:
        raise SystemExit(f"ERROR: movements fetch failed: HTTP {response.status_code} {response.text[:200]}")
    return response.json()


def _latest_movement(session: Session, item_type: str, item_id: int) -> dict | None:
    rows = _movements(session, item_type=item_type, item_id=item_id, limit=1)
    return rows[0] if rows else None


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify Stage 2 stock ledger, locking and transfers.")
    parser.add_argument("--base-url", default=os.getenv("STEFAB_BASE_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--admin-email", default=os.getenv("STEFAB_ADMIN_EMAIL", ""))
    parser.add_argument("--admin-password", default=os.getenv("STEFAB_ADMIN_PASSWORD", ""))
    parser.add_argument("--pm-a-email", default=os.getenv("STEFAB_PM_A_EMAIL", ""))
    parser.add_argument("--pm-a-password", default=os.getenv("STEFAB_PM_A_PASSWORD", ""))
    parser.add_argument("--pm-b-email", default=os.getenv("STEFAB_PM_B_EMAIL", ""))
    parser.add_argument("--pm-b-password", default=os.getenv("STEFAB_PM_B_PASSWORD", ""))
    parser.add_argument("--machine-id", type=int, default=1)
    parser.add_argument("--component-id", type=int, default=1)
    parser.add_argument("--skip-concurrency", action="store_true")
    args = parser.parse_args()

    missing = [
        name
        for name, value in [
            ("admin email", args.admin_email),
            ("admin password", args.admin_password),
            ("PM A email", args.pm_a_email),
            ("PM A password", args.pm_a_password),
            ("PM B email", args.pm_b_email),
            ("PM B password", args.pm_b_password),
        ]
        if not value
    ]
    if missing:
        print(f"ERROR: missing credentials: {', '.join(missing)}")
        return 2

    print(f"Stage 2 inventory verification against {args.base_url}")
    anon = httpx.Client(base_url=args.base_url, timeout=30)
    try:
        anon.get("/health").raise_for_status()
    except Exception as exc:
        print(f"ERROR: cannot reach the API at {args.base_url} ({exc}).")
        print("Start it first: uvicorn app.main:app --port 8000")
        return 2

    admin = Session(args.base_url, _token(anon, args.admin_email, args.admin_password))
    pm_a = Session(args.base_url, _token(anon, args.pm_a_email, args.pm_a_password))
    pm_b = Session(args.base_url, _token(anon, args.pm_b_email, args.pm_b_password))

    # ------------------------------------------------------------------ identity
    section("Scope identity")
    me_a = pm_a.get("/auth/me")
    me_b = pm_b.get("/auth/me")
    record(PASS if me_a.status_code == 200 else FAIL, "PM A session resolves", f"branch {me_a.json().get('branch_code')}")
    branch_a = me_a.json().get("branch_id")
    branch_b = me_b.json().get("branch_id")
    record(
        PASS if branch_a and branch_b and branch_a != branch_b else FAIL,
        "two distinct branches resolved",
        f"{me_a.json().get('branch_code')}={branch_a}, {me_b.json().get('branch_code')}={branch_b}",
    )

    machine = _machine_row(pm_a, args.machine_id)
    if machine is None:
        print("ERROR: PM A cannot see the inventory overview; seed data missing.")
        return 2

    # ------------------------------------------------------- adjustment + ledger
    section("Adjustment writes a ledger row")
    base_stock = int(machine["current_stock"])
    target = base_stock + 3
    response = pm_a.put(
        f"/inventory/{args.machine_id}",
        json={"current_stock": target, "reason": "stage2 verification adjustment"},
    )
    record(PASS if response.status_code == 200 else FAIL, "PM A updates own-branch stock", f"HTTP {response.status_code}")
    if response.status_code == 200:
        record(
            PASS if response.json()["current_stock"] == target else FAIL,
            "response reflects written stock",
            f"{response.json()['current_stock']} == {target}",
        )
    movement = _latest_movement(pm_a, "machine", args.machine_id)
    if movement:
        ok = (
            movement["movement_type"] == "adjustment"
            and movement["quantity_before"] == base_stock
            and movement["quantity_after"] == target
            and movement["quantity_delta"] == 3
            and movement["reason"] == "stage2 verification adjustment"
        )
        record(PASS if ok else FAIL, "adjustment ledger row matches write", f"{movement['quantity_before']} -> {movement['quantity_after']}")

    # ------------------------------------------------------------ negative stock
    section("Negative stock is rejected")
    negative = pm_a.put(f"/inventory/{args.machine_id}", json={"current_stock": -1})
    record(PASS if negative.status_code == 422 else FAIL, "negative machine stock refused", f"HTTP {negative.status_code}")
    negative_comp = pm_a.put(f"/inventory/components/{args.component_id}", json={"current_stock": -5})
    record(PASS if negative_comp.status_code == 422 else FAIL, "negative component stock refused", f"HTTP {negative_comp.status_code}")
    still = _machine_row(pm_a, args.machine_id)
    record(
        PASS if still and int(still["current_stock"]) == target else FAIL,
        "rejected writes left stock unchanged",
        f"{still['current_stock'] if still else '?'} == {target}",
    )

    # ------------------------------------------------------- component movement
    section("Component edit writes a ledger row")
    comps = pm_a.get("/inventory/components")
    comp_stock = None
    if comps.status_code == 200:
        for comp in comps.json():
            if comp.get("id") == args.component_id:
                comp_stock = int(comp["current_stock"])
    if comp_stock is None:
        record(SKIP, "component edit ledger row", "component not visible in PM scope")
    else:
        new_comp_stock = comp_stock + 2
        comp_response = pm_a.put(
            f"/inventory/components/{args.component_id}",
            json={"current_stock": new_comp_stock, "reason": "stage2 verification component edit"},
        )
        record(PASS if comp_response.status_code == 200 else FAIL, "PM A edits component stock", f"HTTP {comp_response.status_code}")
        comp_movement = _latest_movement(pm_a, "component", args.component_id)
        ok = bool(
            comp_movement
            and comp_movement["item_type"] == "component"
            and comp_movement["quantity_delta"] == 2
            and comp_movement["quantity_after"] == new_comp_stock
        )
        record(PASS if ok else FAIL, "component ledger row matches write", f"delta {comp_movement['quantity_delta'] if comp_movement else '?'}")

    # ------------------------------------------------------- ledger branch scope
    section("Ledger honours branch scope")
    cross = pm_a.get(f"/inventory/movements?branch_id={branch_b}")
    record(PASS if cross.status_code == 403 else FAIL, "PM A cannot read branch B ledger", f"HTTP {cross.status_code}")
    own = pm_a.get("/inventory/movements?limit=5")
    own_rows = own.json() if own.status_code == 200 else []
    foreign = [row for row in own_rows if row.get("branch_id") not in (None, branch_a)]
    record(
        PASS if own.status_code == 200 and not foreign else FAIL,
        "PM A ledger rows are own-branch only",
        f"{len(own_rows)} rows, {len(foreign)} foreign",
    )

    # -------------------------------------------------------------- transfers
    section("ADMIN branch transfer is atomic")
    before_a = int(_machine_row(pm_a, args.machine_id)["current_stock"])
    before_b = int(_machine_row(pm_b, args.machine_id)["current_stock"])
    if before_b < 2:
        # Source stock is a precondition of the transfer, not part of what is
        # being asserted: seed it so a fresh database can run the suite too.
        seed = pm_b.put(
            f"/inventory/{args.machine_id}",
            json={
                "current_stock": before_b + 5,
                "reason": "stage2 transfer precondition",
            },
        )
        record(
            PASS if seed.status_code == 200 else FAIL,
            "source branch has stock for the transfer",
            f"HTTP {seed.status_code}",
        )
        before_b = int(_machine_row(pm_b, args.machine_id)["current_stock"])
    transfer = admin.post(
        "/inventory/transfers",
        json={
            "item_type": "machine",
            "item_id": args.machine_id,
            "from_branch_id": branch_b,
            "to_branch_id": branch_a,
            "quantity": 1,
            "reason": "stage2 verification transfer",
        },
    )
    record(PASS if transfer.status_code == 201 else FAIL, "ADMIN transfer accepted", f"HTTP {transfer.status_code}")
    if transfer.status_code == 201:
        payload = transfer.json()
        out_row, in_row = payload["out_movement"], payload["in_movement"]
        record(
            PASS if out_row["quantity_delta"] == -1 and in_row["quantity_delta"] == 1 else FAIL,
            "transfer writes paired out/in movements",
            f"{out_row['quantity_before']}->{out_row['quantity_after']} / {in_row['quantity_before']}->{in_row['quantity_after']}",
        )
        record(
            PASS
            if out_row["reference_id"]
            and out_row["reference_id"] == in_row["reference_id"]
            and out_row["reference_type"] == in_row["reference_type"] == "branch_transfer"
            else FAIL,
            "transfer rows share one pair token",
            f"{out_row['reference_id']} / {in_row['reference_id']}",
        )
        after_a = int(_machine_row(pm_a, args.machine_id)["current_stock"])
        after_b = int(_machine_row(pm_b, args.machine_id)["current_stock"])
        record(
            PASS if after_a == before_a + 1 and after_b == before_b - 1 else FAIL,
            "transfer moves exactly the quantity",
            f"A {before_a}->{after_a}, B {before_b}->{after_b}",
        )
        pm_a_moves = _movements(pm_a, item_type="machine", item_id=args.machine_id, limit=3)
        top = pm_a_moves[0] if pm_a_moves else {}
        record(
            PASS if top.get("movement_type") == "transfer_in" and top.get("related_branch_id") == branch_b else FAIL,
            "PM A sees the inbound transfer only",
            f"{top.get('movement_type')} from {top.get('related_branch_code')}",
        )
        pm_b_moves = _movements(pm_b, item_type="machine", item_id=args.machine_id, limit=3)
        top_b = pm_b_moves[0] if pm_b_moves else {}
        record(
            PASS if top_b.get("movement_type") == "transfer_out" and top_b.get("related_branch_id") == branch_a else FAIL,
            "PM B sees the outbound transfer only",
            f"{top_b.get('movement_type')} to {top_b.get('related_branch_code')}",
        )

    section("Invalid transfers fail without changing stock")
    same = admin.post(
        "/inventory/transfers",
        json={
            "item_type": "machine",
            "item_id": args.machine_id,
            "from_branch_id": branch_a,
            "to_branch_id": branch_a,
            "quantity": 1,
        },
    )
    record(PASS if same.status_code == 400 else FAIL, "same-branch transfer refused", f"HTTP {same.status_code}")
    too_much = admin.post(
        "/inventory/transfers",
        json={
            "item_type": "machine",
            "item_id": args.machine_id,
            "from_branch_id": branch_b,
            "to_branch_id": branch_a,
            "quantity": 10_000_000,
        },
    )
    record(PASS if too_much.status_code == 409 else FAIL, "insufficient source stock refused", f"HTTP {too_much.status_code}")
    unknown = admin.post(
        "/inventory/transfers",
        json={
            "item_type": "machine",
            "item_id": 999_999,
            "from_branch_id": branch_b,
            "to_branch_id": branch_a,
            "quantity": 1,
        },
    )
    record(PASS if unknown.status_code == 404 else FAIL, "unknown item refused", f"HTTP {unknown.status_code}")
    pm_transfer = pm_a.post(
        "/inventory/transfers",
        json={
            "item_type": "machine",
            "item_id": args.machine_id,
            "from_branch_id": branch_a,
            "to_branch_id": branch_b,
            "quantity": 1,
        },
    )
    record(PASS if pm_transfer.status_code == 403 else FAIL, "PM cannot transfer between branches", f"HTTP {pm_transfer.status_code}")
    unchanged = _machine_row(pm_b, args.machine_id)
    record(
        PASS if unchanged and int(unchanged["current_stock"]) == before_b - 1 else FAIL,
        "failed transfers left branch B unchanged",
        f"{unchanged['current_stock'] if unchanged else '?'}",
    )

    # --------------------------------------------------------------- CSV import
    section("CSV inventory import writes ledger rows")
    row = _machine_row(pm_a, args.machine_id)
    csv_body = (
        "machine_code,current_stock,in_production,safety_stock,as_of_date\n"
        f"{row['machine_code']},{row['current_stock']},{row['in_production']},{row['safety_stock']},{date.today().isoformat()}\n"
    )
    upload = pm_a.client.post(
        "/upload/inventory",
        files={"file": ("stage2_verify.csv", csv_body.encode("utf-8"), "text/csv")},
    )
    record(PASS if upload.status_code == 200 else FAIL, "PM A inventory import accepted", f"HTTP {upload.status_code}")
    import_rows = _movements(pm_a, item_type="machine", item_id=args.machine_id, movement_type="import", limit=1)
    record(
        PASS if import_rows and import_rows[0]["reference_type"] == "data_import" else FAIL,
        "import produced a ledger row",
        f"delta {import_rows[0]['quantity_delta'] if import_rows else '?'} ref {import_rows[0]['reference_id'] if import_rows else '?'}",
    )

    # -------------------------------------------------------------- concurrency
    if args.skip_concurrency:
        record(SKIP, "concurrent writes serialise", "disabled by --skip-concurrency")
    else:
        section("Concurrent writes serialise")
        start = int(_machine_row(pm_a, args.machine_id)["current_stock"])
        values = [start + offset for offset in range(10, 18)]
        probe_reason = f"stage2 concurrency probe {uuid.uuid4().hex[:8]}"

        def write(value: int) -> int:
            client = httpx.Client(
                base_url=args.base_url,
                timeout=60,
                headers={"Authorization": pm_a.client.headers["Authorization"]},
            )
            try:
                return client.put(
                    f"/inventory/{args.machine_id}",
                    json={"current_stock": value, "reason": probe_reason},
                ).status_code
            finally:
                client.close()

        with ThreadPoolExecutor(max_workers=len(values)) as pool:
            statuses = list(pool.map(write, values))
        record(
            PASS if all(code == 200 for code in statuses) else FAIL,
            "all concurrent writes accepted",
            f"{statuses.count(200)}/{len(statuses)} HTTP 200",
        )

        rows = _movements(pm_a, item_type="machine", item_id=args.machine_id, limit=64)
        probe_rows = [r for r in rows if r.get("reason") == probe_reason]
        record(
            PASS if len(probe_rows) == len(values) else FAIL,
            "every concurrent write produced one ledger row",
            f"{len(probe_rows)} == {len(values)}",
        )
        chain_rows = sorted(probe_rows, key=lambda r: r["id"])
        broken = [
            (prev["quantity_after"], curr["quantity_before"])
            for prev, curr in zip(chain_rows, chain_rows[1:])
            if prev["quantity_after"] != curr["quantity_before"]
        ]
        record(PASS if not broken else FAIL, "ledger before/after chain is unbroken", f"{len(chain_rows)} rows")
        final = int(_machine_row(pm_a, args.machine_id)["current_stock"])
        record(PASS if final in values else FAIL, "final stock is one of the written values", f"{final}")

    # ------------------------------------------------------- consolidated views
    section("Branch views and alerts")
    admin_inventory = admin.get("/inventory")
    admin_rows = admin_inventory.json() if admin_inventory.status_code == 200 else []
    breakdown = next((r for r in admin_rows if r.get("machine_id") == args.machine_id), {})
    record(
        PASS if breakdown.get("branch_breakdown") else FAIL,
        "ADMIN company-wide view exposes branch breakdown",
        f"{len(breakdown.get('branch_breakdown') or [])} branches",
    )
    pm_row = _machine_row(pm_a, args.machine_id) or {}
    record(
        PASS if pm_row.get("branch_breakdown") in (None, []) else FAIL,
        "PM view has no cross-branch breakdown",
        str(pm_row.get("branch_breakdown")),
    )
    record(
        PASS if pm_row.get("alert") in ("OK", "Low", "Out of Stock") else FAIL,
        "inventory row carries a stock alert",
        str(pm_row.get("alert")),
    )
    summary = pm_a.get("/dashboard/summary")
    alerts = (summary.json() or {}).get("inventoryAlerts") if summary.status_code == 200 else None
    record(
        PASS if isinstance(alerts, dict) and "outOfStock" in alerts and "lowStock" in alerts else FAIL,
        "dashboard reports scoped stock alerts",
        str(alerts),
    )

    # ------------------------------------------------------------------- summary
    passed = sum(1 for status, _, _ in results if status == PASS)
    failed = sum(1 for status, _, _ in results if status == FAIL)
    skipped = sum(1 for status, _, _ in results if status == SKIP)
    print("\n" + "=" * 70)
    print(f"RESULT: passed={passed} failed={failed} skipped={skipped}")
    for status, name, detail in results:
        if status == FAIL:
            print(f"  FAILED: {name} ({detail})")
    if failed:
        print("Stage 2 verification FAILED.")
        return 1
    print("All executed Stage 2 checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
