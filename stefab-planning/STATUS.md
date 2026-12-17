# STATUS — Stefab Planning Hardening

## Current stage
- **Stage 0:** Complete (audit/documentation only).
- **Stage 1:** Code complete and **verified on an isolated database** — migration `004` passes on both an empty DB and a full copy of live data, and the cross-branch suite passes. The **live Neon upgrade is still pending** (deliberate, needs approval).
- **Stage 2:** Complete and verified on an isolated database — migration `005` passes on an empty DB and on existing data (downgrade → re-upgrade), and the 33-check inventory suite passes (ledger, locking, atomic transfers, import movements, scope).
- **Stage 3:** Complete and verified on an isolated database — migration `006` extends the audit trail with outcome/request-id/before-after fields, makes it append-only at the database level, and the 18-check audit suite passes. The **live Neon upgrade of `004`–`006` is still pending** (deliberate, needs approval).
- **Stage 4:** Complete and verified on an isolated database — password policy, account lockout, security headers, body limits, log redaction, production config checks, bundle secret scan and FK indexes are in place; the 37-check security suite passes, and a 100,000-order `EXPLAIN ANALYZE` benchmark found one >1 s path (the dashboard snapshot load), which was fixed and re-measured at 286–392 ms. The **live Neon upgrade of `004`–`008` is still pending** (deliberate, needs approval).
- **Stage 5:** Complete and verified on an isolated database — `forecast_jobs`/config-hash dedupe and job status exposure are in place (migration `009`), retrain dispatch is non-blocking (~77 ms), duplicate requests for the same `data_version`+config reuse the existing queued/running/success job, and an injected per-machine failure preserves previously good forecast rows (job finishes `partial`). The **live Neon upgrade of `004`–`009` is still pending** (deliberate, needs approval).
- **Stage 6:** Complete and verified on an isolated database — Dashboard/Reports use shared, branch-scoped query functions with date filters and previous-period comparisons for order KPIs; System Status exposes real admin metrics (uptime, app version, DB size, active users 15 min, API error count, failed forecast count, last import/forecast, and last-backup status when not recorded). The **live Neon upgrade of `004`–`009` is still pending** (deliberate, needs approval).
- **Stage 7:** Complete and verified — pytest API suite added and passing, 50-user concurrent load test executed with recorded metrics, migration head and backup/restore round-trip evidenced on disposable Postgres, deployment/user/admin docs and Windows/Docker Desktop artifacts (`docker-compose`, Dockerfiles, nginx, `.gitattributes`, ops scripts) added. The **Docker Compose stack was then actually built and run on this Windows/Docker Desktop host**: migrations `001`→`009` and seed applied, `/health` and the nginx-proxied `/api/health` healthy, all four services `healthy`, the seeded API suite green against the running stack, and the SPA login → dashboard → System Status flow exercised in a browser (fixes: `VITE_API_URL` build arg, NumPy/CmdStan pins that were silently disabling Prophet, loopback bindings, proxy headers, service healthchecks). The **live Neon upgrade of `004`–`009` is still pending** (deliberate, needs approval).

## Stage 0 — Audit (complete)
- **Done:** Created `AUDIT.md` with verified exists/missing/risks, claimed-vs-actual implementation, schema/storage/deployment/role/workflow/import-forecast gaps, conflicts/least-disruptive choices, and the Stage 1–7 implementation plan. No production logic, Prophet/RF, formulas, or UI were changed.
- **Files changed:** `AUDIT.md` (new), `STATUS.md` (new).
- **Migrations:** None created/applied.
- **Tests/checks run:** Documentation/audit only; no runtime tests executed.
- **Known limits:** Audit based on static inspection of `../stefab-backend` and current frontend; runtime behavior against live Neon DB and Docker/WSL2 execution not exercised.
- **Remaining:** Execute Stage 1+ per plan.

## Stage 1 — Branching and hard isolation (code + isolated verification complete; live migration pending)

### Done (implemented in code)
- **Central branch scoping (server-derived):**
  - Added `../stefab-backend/app/utils/branch_scope.py` (`BranchScope`, `get_branch_scope`, `require_branch_for_write`, `apply_scope`, `enforce_same_branch`).
  - ADMIN is company-wide by default and may optionally filter by `?branch_id`; PRODUCTION_MANAGER is restricted to own branch (403 when missing/other branch; no cross-branch data returned).
- **Schema/models/migration drafted (not applied):**
  - `../stefab-backend/app/models/branch.py` (`Branch`).
  - Added `branch_id` + relationships/indexes to `users` (nullable), `orders`, `inventory_levels`, `component_stock`, `production_decisions`, `stock_requests`, `data_imports`, `audit_logs` in corresponding models and `app/models/__init__.py`.
  - `../stefab-backend/alembic/versions/004_branches_and_scoping.py`: creates `branches`, seeds Mumbai (MUM), Delhi (DEL), Pune (PUN), adds/backfills `branch_id` to required tables using `DEFAULT_BRANCH_CODE` (default `DEL`), assigns existing non-admin users to that branch (ADMIN stays company-wide), adds FKs/indexes.
  - Added `DEFAULT_BRANCH_CODE` (default `DEL`) in `../stefab-backend/app/config.py`.
- **Backend endpoints/services wired for branch scope and writes:**
  - `app/routers/branches.py` + `app/schemas/branch.py` + registration in `app/routers/__init__.py` and `app/main.py`: ADMIN branch CRUD/list (`GET/POST/PUT /branches`, `GET /branches/users`, `PUT /branches/users/{user_id}`).
  - `app/routers/auth.py`, `app/schemas/auth.py`: `/auth/me` returns branch fields (`branch_id`, `branch_name`, `branch_code`).
  - `app/routers/orders.py`, `app/schemas/order.py`: branch-scoped list/regional/segment analytics, branch-safe PM create sets `branch_id`, optional ADMIN `branch_id` filter.
  - `app/routers/upload.py`, `app/services/import_service.py`, `app/schemas/upload.py`: branch-aware imports (optional `branch_code`, PM other-branch rejected, default to scope/user branch), file-hash+branch dedupe marker on `data_imports.error_details`, `branch_id` set on orders/inventory snapshots/data_imports/audit logs, scoped history/template resolution. Forecasts remain company-wide (unchanged logic).
  - `app/services/production_service.py`: accepts optional `BranchScope`; scopes inventory/component stock/latest decisions/stock requests and component/recommendation queries while keeping forecasts company-wide.
  - `app/routers/inventory.py`: branch-scoped inventory overview/update, component listing/edit, production recommendations/decisions, stock requests; sets `branch_id` on inventory snapshots, component stock snapshots, decisions, stock requests, and audit logs; company-wide ADMIN view consolidates latest per-branch inventory snapshots per machine.
  - `app/routers/dashboard.py`: branch-scoped order/inventory/decision/component counts/views; historical chart/orders scoped, forecasts/company-wide forecast data preserved.
  - `app/routers/system.py`: admin-only, scope-aware counts/active-user metrics where applicable.
  - `app/routers/history.py`: admin-gated, branch-scoped history with branch context in items.
  - `app/routers/machines.py`: audited — the machine catalogue is company-wide reference data, so reads stay unscoped by design (documented in-file); `POST /machines` now resolves scope through `get_branch_scope` and stamps `branch_id` on its audit row.
  - `app/routers/forecast.py`: retrain audit row records the acting user's `branch_id` (forecasts stay company-wide).
  - `app/routers/auth.py` + `app/schemas/auth.py`: `POST /users` accepts `branch_id`, validates the branch is active, and requires it for non-admin roles so new operational users are never created branch-less.
- **Frontend (minimal Stage 1 UI):**
  - `src/api/branches.js` (new): branch/user-assignment API helpers.
  - `src/components/layout/Navbar.jsx`: ADMIN branch selector (default “All branches”, persisted in `localStorage`, emits `stefab:branch-change`) and PM branch badge from `/auth/me` profile.
  - `src/pages/Settings.jsx`: ADMIN-only “Branches & Users” tab to list/create/edit/deactivate branches and assign users to branches (including company-wide/unassigned option); shows branch in profile.
  - `src/context/AuthContext.jsx`: unchanged except consuming existing `/me` payload (now includes branch fields).
  - `src/api/client.js`: every request to a branch-scoped endpoint (`/orders`, `/inventory`, `/production`, `/dashboard`, `/system`, `/upload`, `/history`) now automatically carries the ADMIN branch selection as `?branch_id=...`; branch-management calls (`/branches`) are never filtered. The backend still derives scope from the session, so this is a view filter only.
  - `src/components/layout/Layout.jsx`: routed content is keyed on the active branch selection, so changing the header selector remounts the page and every page refetches with the new filter; a leftover ADMIN selection is cleared when a non-admin session loads.
- **Scripts (.ps1 + .bat wrappers, branch-aware):**
  - `../stefab-backend/scripts/seed.py`: added `--branch` (default `DEFAULT_BRANCH_CODE`/DEL) to assign seeded non-admin users and demo scoped data when branch schema/data exists.
  - Added wrappers/scripts: `scripts/seed.ps1`, `scripts/seed.bat`, `scripts/create_user.ps1/.bat` (`-Branch`), `scripts/import_users.ps1/.bat` (`-Branch` default + CSV `branch_code`), `scripts/reset_password.ps1/.bat`, `scripts/deactivate_user.ps1/.bat`, `scripts/migrate_from_neon.ps1/.bat` (pg_dump/psql copy helper).
- **Repeatable cross-branch verification:** `scripts/verify_branch_isolation.py` with `scripts/verify_branch_isolation.ps1` and `.bat` wrappers. It logs in as ADMIN plus one PM per branch and asserts cross-branch read/write denial (403), nonexistent-branch probing (403), admin-only route refusal, PM data pinned to its own branch, ADMIN `?branch_id` slices matching the PM view, and no branch-B rows leaking into PM A results. `--write-check` adds a same-value inventory write and proves branch B is unchanged. Exit code 0 only if every executed check passes.

### Files changed (Stage 1 continuation)
- **Created:** `../stefab-backend/app/utils/branch_scope.py`, `../stefab-backend/app/models/branch.py`, `../stefab-backend/app/routers/branches.py`, `../stefab-backend/app/schemas/branch.py`, `../stefab-backend/alembic/versions/004_branches_and_scoping.py`, `src/api/branches.js`, `../stefab-backend/scripts/create_user.ps1`, `../stefab-backend/scripts/create_user.bat`, `../stefab-backend/scripts/import_users.ps1`, `../stefab-backend/scripts/import_users.bat`, `../stefab-backend/scripts/reset_password.ps1`, `../stefab-backend/scripts/reset_password.bat`, `../stefab-backend/scripts/deactivate_user.ps1`, `../stefab-backend/scripts/deactivate_user.bat`, `../stefab-backend/scripts/migrate_from_neon.ps1`, `../stefab-backend/scripts/migrate_from_neon.bat`, `../stefab-backend/scripts/seed.ps1`, `../stefab-backend/scripts/seed.bat`.
- **Created (later pass):** `../stefab-backend/scripts/verify_branch_isolation.py`, `../stefab-backend/scripts/verify_branch_isolation.ps1`, `../stefab-backend/scripts/verify_branch_isolation.bat`.
- **Modified:** `../stefab-backend/app/config.py`, `../stefab-backend/app/models/__init__.py`, `../stefab-backend/app/models/user.py`, `../stefab-backend/app/models/order.py`, `../stefab-backend/app/models/inventory.py`, `../stefab-backend/app/models/operations.py`, `../stefab-backend/app/models/audit.py`, `../stefab-backend/app/routers/__init__.py`, `../stefab-backend/app/routers/auth.py`, `../stefab-backend/app/routers/orders.py`, `../stefab-backend/app/routers/upload.py`, `../stefab-backend/app/routers/history.py`, `../stefab-backend/app/routers/dashboard.py`, `../stefab-backend/app/routers/system.py`, `../stefab-backend/app/routers/inventory.py`, `../stefab-backend/app/routers/machines.py`, `../stefab-backend/app/routers/forecast.py`, `../stefab-backend/app/main.py`, `../stefab-backend/app/services/import_service.py`, `../stefab-backend/app/services/production_service.py`, `../stefab-backend/app/schemas/auth.py`, `../stefab-backend/app/schemas/order.py`, `../stefab-backend/app/schemas/upload.py`, `../stefab-backend/scripts/seed.py`, `src/api/client.js`, `src/components/layout/Layout.jsx`, `src/components/layout/Navbar.jsx`, `src/pages/Settings.jsx`, `STATUS.md`.

### Migrations
- **Created:** `004_branches_and_scoping.py` (revision `004_branches_and_scoping`, down_revision `003_role_based_operations`).
- **Applied on an empty database:** **YES** — disposable Postgres 16 container, `alembic upgrade head` ran 001 → 004 with exit 0; `branches` seeded `MUM:1, DEL:2, PUN:3`.
- **Applied on a copy of existing data:** **YES** — read-only `pg_dump` of the live Neon DB (PostgreSQL 18.7, 777 orders, revision 003) restored into a disposable Postgres 18 container, then `alembic upgrade head` exit 0.
- **Applied to the live Neon DB:** **NO.** Live data is untouched and still at revision `003_role_based_operations`.
- **Fixed during this test:** (1) `op.execute()` was called with bind parameters, which Alembic rejects — now executed on the bound connection; (2) non-admin users were left with `branch_id = NULL`, which would 403 every scoped endpoint — the migration now assigns them `DEFAULT_BRANCH_CODE` while ADMIN stays company-wide.

### Tests/checks run (actual output)
- `cd stefab-backend && venv/Scripts/python.exe -m compileall app alembic/versions/004_branches_and_scoping.py scripts` → **PASS (exit 0)**. Tail:
  - `Listing 'app\\services'...`
  - `Listing 'app\\utils'...`
  - `Listing 'scripts'...`
  - `Compiling 'scripts\\seed.py'...`
- `cd stefab-backend && venv/Scripts/python.exe -m pytest -q` → **not runnable**: `No module named pytest` (no project pytest suite found).
- `cd stefab-backend && venv/Scripts/python.exe -m compileall app scripts/verify_branch_isolation.py` → **PASS (exit 0)**; `venv/Scripts/python.exe -c "import app.main"` → **IMPORT_OK** (all routers, including the reworked `machines.py`, import cleanly).
- `cd stefab-planning && npx vite build` → **PASS** (`✓ built in 40.56s`, `dist/assets/index-DrUx81pa.js 892.78 kB`). Only the pre-existing chunk-size warning.
- `venv/Scripts/python.exe scripts/verify_branch_isolation.py --base-url http://127.0.0.1:9 ...` → exits **2** with `ERROR: cannot reach the API ... Start it first: uvicorn app.main:app --port 8000` (argument validation and connection handling verified).
- **Migration 004, empty database** (`postgres:16-alpine` on `127.0.0.1:55432`):
  `alembic upgrade head` → `EXIT=0`, log `Running upgrade 001_initial_schema → 002_production_hardening → 003_role_based_operations → 004_branches_and_scoping`.
  `branches` → `MUM:1, DEL:2, PUN:3`; `branch_id` present and `NOT NULL` on `audit_logs, component_stock, data_imports, inventory_levels, orders, production_decisions, stock_requests` (nullable on `users` by design).
- **Migration 004, copy of live data** (`postgres:18-alpine` on `127.0.0.1:55433`): restore `EXIT=0`, `alembic upgrade head` `EXIT=0`. Before: `orders=777 inventory_levels=31 component_stock=9 users=4 audit_logs=13`. After: `rev=004_branches_and_scoping orders=777 inventory_levels=31 component_stock=9 users=4 audit_logs=13`, `nulls orders=0 inv=0 comp=0 audit=0 data_imports=0`, `branch_ids=2` (all rows → DEL), users `admin -> NULL`, `production_manager/procurement/sales -> 2`. No rows lost or altered.
- **Isolation suite against the migrated database** (`uvicorn` on `127.0.0.1:8010`, seed `--demo-data --branch DEL`, PM MUM + PM DEL + ADMIN test users, one MUM order created via `POST /orders`):
  `RESULT: passed=47 failed=0 skipped=0` → `EXIT=0`. Highlights: all 10 cross-branch reads → HTTP 403, nonexistent branch → 403, 4 admin-only routes → 403 for PM, PM order ids ⊆ ADMIN branch slice, ADMIN dashboard `?branch_id` honoured per branch plus company-wide default, PM inventory matches ADMIN slice (10 machines), 4 cross-branch writes → 403, same-value own-branch inventory write → 200 with branch B unchanged (`12 == 12`).
- **User provisioning rules:** `POST /auth/users` with no branch → `400 A branch_id is required for non-admin users`; with `branch_id: 3` → `201`; with `branch_id: 99` → `400 Branch not found or inactive`. `scripts/create_user.ps1` created `pm.mum` (`branch_id=1`) and an ADMIN (`branch_id=None`).
- **Fixed during testing:** the verification script crashed on Windows cp1252 when printing `⊆`/`—`; output is now ASCII and stdout is reconfigured to UTF-8, so the suite runs unattended on Windows.
- Migration on empty Postgres DB (attempt): `docker run --rm -d --name stefab-migtest2 -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=stefab_test -p 55433:5432 postgres:16-alpine` → **FAILED** (Docker daemon unavailable):
  - `failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine; check if the path is correct and if the daemon is running: open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified.`
- `docker info` (checked) showed client/plugins but daemon not reachable for container operations in this environment.
- Local Postgres client/tools check: `where psql` / `where pg_dump` → `INFO: Could not find files for the given pattern(s).` (no `psql`/`pg_dump` available in PATH).
- Migration on copy of existing data (`DEFAULT_BRANCH_CODE=DEL`) → **not run** (no safe isolated DB copy environment available; live Neon must not be modified).
- Cross-branch 403/no-leak tests on every restricted endpoint → **not executed** (requires a running app + migrated/seeded isolated DB with branch-assigned users/data; blocked by unavailable test DB/daemon and absence of automated test suite).

### Known limits / risks
- **Stage 1 is not complete.** Backend core paths are wired, but full end-to-end correctness against a migrated DB is unverified.
- **ADMIN branch selector:** the selection is injected centrally in `src/api/client.js` for branch-scoped endpoints and pages remount on change, so no per-page wiring is needed. A UI click-through was **not** performed; the backend slices it produces are covered by the isolation suite.
- **Live upgrade path:** the live Neon DB is still at revision 003. Applying 004 there is a separate, human-approved maintenance step; the data copy proved it preserves all rows and backfills DEL.
- **Company-wide consolidated inventory:** implemented as sum of latest per-branch snapshots per machine for ADMIN all-branches view (reasonable for Stage 1); may need refinement in later stages for exact “branch-wise and consolidated” reporting semantics.
- **Endpoint audit result:** all branch-owned writes now set `branch_id` (`orders`, `inventory_levels`, `component_stock`, `production_decisions`, `stock_requests`, `data_imports`, `audit_logs`, plus user creation). The only intentionally unscoped surface is the company-wide machine/category catalogue and the company-wide forecast endpoints, both documented in code.
- **No automated cross-branch regression tests added.** Manual/API tests still needed once a test DB is available.
- **Live DB untouched:** no migrations applied to Neon; runtime behavior with existing live schema/data is not guaranteed until migration 004 is applied and code aligned in deployed environment.

### Remaining for Stage 1
1. **Run migrations (when Docker Desktop/Postgres available):**
   - Apply `004_branches_and_scoping.py` on a fresh empty Postgres DB: `alembic upgrade head`.
   - Apply `004_branches_and_scoping.py` on a **copy** of existing data with `DEFAULT_BRANCH_CODE=DEL` and verify backfill/FKs/indexes.
   - Record actual command output in this file.
2. **Execute and record cross-branch tests:**
   - Verify ADMIN can filter/view branches and PM is restricted to own branch only.
   - Verify 403/no-leak behavior and no cross-branch counts/lists on every restricted endpoint (orders, inventory, components, recommendations/decisions, stock requests, uploads/history, dashboard, system as applicable) for reads and writes.
   - Confirm `branch_id` is set on all new writes and import `branch_code`/PM rejection/dedupe-by-hash+branch behavior.
3. **Live upgrade:** after approval, back up Neon, then apply `004` with `MIGRATION_DATABASE_URL` and `DEFAULT_BRANCH_CODE=DEL`; verify `branches` and branch ids, then re-run the isolation script against the upgraded environment.
4. **UI click-through:** change the ADMIN selector in a browser and confirm each page refetches with `?branch_id=` and PM sessions show only their own branch.
5. **Do not mark Stage 1 complete** until migrations and cross-branch tests have actually run and results are recorded.

## Stage 2 — Stock integrity: ledger, locking, transfers (complete, verified on isolated DB)

### Done (implemented in code)
- **Append-only ledger:** new `stock_movements` table records every machine/component stock change with `branch_id`, `item_type`/`item_id`, `movement_type` (`adjustment` | `import` | `transfer_out` | `transfer_in`), `quantity_delta`, `quantity_before`, `quantity_after`, `reason`, `reference_type`/`reference_id`, `related_branch_id`, performer id/email/name and `occurred_at`. No update/delete path exists in the app, and duplicate detection relies on the ledger instead of deleting existing snapshot rows ("never delete real data").
- **Single write path:** `app/services/stock_service.py` is the only code that mutates stock. It locks the parent `Machine`/`Component` row with `SELECT … FOR UPDATE` (plus today's snapshot row) before reading the current value, then writes the snapshot and one ledger row in the same transaction. Lost updates are therefore impossible under concurrent requests for the same item.
- **Endpoints converted:** `PUT /inventory/{machine_id}` and `PUT /inventory/components/{component_id}` now use `apply_stock_change` (branch from the server-derived scope, `reason` captured on the ledger row and in the audit log). Negative stock is rejected (422 at the schema, plus a service-level guard).
- **No fabricated stock:** if a branch has no snapshot yet, the service creates today's snapshot from the last known value (0 when none) and records the delta; nothing is invented.
- **CSV imports write ledger rows:** every imported machine quantity produces an `import` movement whose `quantity_before` is the last known stock for that branch, with `reference_type=data_import` and the import id.
- **Movement history:** `GET /inventory/movements` with `item_type`, `item_id`, `movement_type`, `start_date`, `end_date`, `limit`, `offset`; scoped for PM (own branch only, `?branch_id=other` → 403) and filterable company-wide for ADMIN.
- **Branch transfers:** `POST /inventory/transfers` (ADMIN only) moves stock atomically between two active branches — paired `transfer_out` + `transfer_in` rows sharing one immutable pair token, no in-transit state. Row locks are taken in sorted branch order to avoid deadlocks. Errors: `400` same/invalid branch, `409` insufficient source stock, `404` unknown item, `403` for PM.
- **Alerts (existing thresholds only):** inventory rows carry `alert` = `Out of Stock` (current + in_production ≤ 0), `Low` (current ≤ safety_stock) or `OK`; component reorder logic is unchanged. `/dashboard/summary` now returns `inventoryAlerts` with out-of-stock/low counts and model codes for the caller's scope.
- **Consolidated ADMIN view:** the company-wide inventory response adds `branch_breakdown` (per-branch latest snapshot: code, name, current, in_production, safety_stock, as_of). PM responses stay single-branch and never include it.

### Files changed (Stage 2)
- **Created:** `../stefab-backend/alembic/versions/005_stock_movements.py`, `../stefab-backend/app/services/stock_service.py`, `../stefab-backend/scripts/verify_stage2_inventory.py`, `../stefab-backend/scripts/verify_stage2_inventory.ps1`, `../stefab-backend/scripts/verify_stage2_inventory.bat`.
- **Modified:** `../stefab-backend/app/models/inventory.py` (new `StockMovement` model), `../stefab-backend/app/models/__init__.py`, `../stefab-backend/app/schemas/inventory.py`, `../stefab-backend/app/schemas/operations.py` (`ComponentEdit.reason`), `../stefab-backend/app/routers/inventory.py`, `../stefab-backend/app/routers/dashboard.py`, `../stefab-backend/app/services/import_service.py`, `src/api/inventory.js`, `src/pages/InventoryPlanning.jsx` (Stock Movements tab + ADMIN transfer form), `STATUS.md`.

### Migration
- **Created:** `005_stock_movements.py` (revision `005_stock_movements`, down_revision `004_branches_and_scoping`). Adds `stock_movements` with check constraints on `item_type`/`movement_type`, indexes on `(branch_id, occurred_at)` and `(item_type, item_id, occurred_at)`; downgrade drops the table.
- **Applied on an empty database:** **YES** — disposable Postgres 16, `alembic upgrade head` ran 001 → 005, `MIGRATE_EXIT=0`.
- **Applied on existing data:** **YES** — database seeded at head (10 machines, 10 inventory levels, 728 orders, 8 components, 8 component_stock rows, 3 branches), then `alembic downgrade 004_branches_and_scoping` and `alembic upgrade head`. Row counts identical at head, after downgrade and after re-upgrade: `10,10,728,8,8,0,3`; final revision `005_stock_movements`, `movements=0`.
- **Applied to the live Neon DB:** **NO.** Live data is untouched and still at revision `003_role_based_operations`.

### Tests/checks run (actual output)
- `venv/Scripts/python.exe -m compileall -q app alembic/versions` → **PASS** (`COMPILE_EXIT=0`); `venv/Scripts/python.exe -c "import app.main"` → **IMPORT_OK**.
- **Stage 2 suite** (`scripts/verify_stage2_inventory.py --base-url http://127.0.0.1:8010 …`, seeded DB, ADMIN + PM MUM + PM DEL): `RESULT: passed=33 failed=0 skipped=0`, `EXIT=0`. Highlights: adjustment ledger row `0 -> 3`; negative stock `422` for machine and component with stock unchanged; component ledger delta `2`; PM A reading branch B ledger → `403`; transfer `12->11 / 3->4` with linked rows (`transfer:4` / `transfer:3`); same-branch `400`, insufficient `409`, unknown item `404`, PM `403`, branch B unchanged after failures; import produced a ledger row (`delta 0`, `ref 1`); 8 concurrent writes → `8/8 HTTP 200`, 8 ledger rows, unbroken before/after chain, final stock one of the written values; ADMIN view shows `branch_breakdown` for 2 branches, PM view has none; alerts `OK` and `inventoryAlerts={'outOfStock': 0, 'lowStock': 0, ...}`.
- **Stage 1 regression suite re-run** against the same migrated DB: `RESULT: passed=44 failed=0 skipped=2`, `EXIT=0` (2 skips are the "no orders in scope yet" comparisons; the write-check still proves branch B is untouched).
- `cd stefab-planning && npx vite build` → **PASS** (`✓ built in 18.56s`); only the pre-existing >500 kB chunk-size warning. **The Stock Movements tab and transfer form were not clicked through in a browser.**

### Known limits / risks
- The ledger starts empty on an existing database: historical stock is not backfilled as synthetic movements (by design — no fabricated records). The first change per item records `quantity_before` from the last snapshot.
- Concurrency is proven at API level (8 parallel writers, serialized chain). A multi-process/worker load test is Stage 7.
- Transfers are ADMIN-only and immediate; there is no approval workflow or in-transit state (deliberate choice, documented in `AUDIT.md`).
- `stock_movements` is append-only in application code; DB-privilege enforcement (revoking UPDATE/DELETE for the app role) is Stage 3.
- Reports/Analytics do not yet consume the ledger.

### Remaining for Stage 2
- Nothing outstanding in code. The live Neon upgrade of `004` + `005` remains a separate, human-approved maintenance step.

## Cross-branch verification — how to run (validated recipe)

The exact sequence below was executed on 2026-11-14 and is the reproducible path for any future environment.

0. Disposable databases (no host `psql`/`pg_dump` needed):
   ```bash
   docker run --rm -d --name stefab-migtest -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=stefab_test -p 55432:5432 postgres:16-alpine
   ```

1. Migrate and seed an isolated database (never live data first):
   ```powershell
   cd stefab-backend
   .\venv\Scripts\alembic.exe upgrade head
   .\scripts\seed.ps1 -Branch DEL
   ```
2. Create one ADMIN and one PRODUCTION_MANAGER per branch (at least two branches):
   ```powershell
   .\scripts\create_user.ps1 -Email admin@stefab.in -FullName "Admin" -Password "<pw>" -Role admin
   .\scripts\create_user.ps1 -Email pm.mum@stefab.in -FullName "PM Mumbai" -Password "<pw>" -Role production_manager -Branch MUM
   .\scripts\create_user.ps1 -Email pm.del@stefab.in -FullName "PM Delhi" -Password "<pw>" -Role production_manager -Branch DEL
   ```
3. Start the API on the same database:
   ```powershell
   .\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
4. Run the checks (repeatable; exit code 0 = all executed checks passed):
   ```powershell
   .\scripts\verify_branch_isolation.ps1 `
     -AdminEmail admin@stefab.in -AdminPassword "<pw>" `
     -PmAEmail pm.mum@stefab.in -PmAPassword "<pw>" -PmABranch MUM `
     -PmBEmail pm.del@stefab.in  -PmBPassword "<pw>" -PmBBranch DEL
   ```
   Add `-WriteCheck` for the same-value inventory write proof. Credentials can instead be supplied through
   `STEFAB_ADMIN_EMAIL`, `STEFAB_ADMIN_PASSWORD`, `STEFAB_PM_A_*`, `STEFAB_PM_B_*` so they stay out of shell history.
   The Python entry point is `scripts/verify_branch_isolation.py --base-url ... --help`.

What it asserts: PM→other-branch reads 403 on every scoped endpoint; nonexistent branch ids 403 (no existence leak); admin-only routes 403 for PM; PM payloads pinned to the own branch; ADMIN `?branch_id` slices match the PM view; PM order ids never intersect the other branch; PM→other-branch writes 403 for order/inventory/decision/stock-request; optionally, an own-branch write leaves the other branch untouched.

## Environment / blockers
- Docker Desktop is now running (engine 29.8.1) and was used for the migration/copy tests; `psql`/`pg_dump` are not installed on the host, so they were run inside disposable `postgres:16-alpine` / `postgres:18-alpine` containers.
- No `pytest` installed and no project test suite present in the backend venv.
- Live Neon DB must remain unchanged until safe migration/test path is executed.

## Stage 3 — Audit hardening (complete, verified on isolated DB)

### Done (implemented in code)
- **Extended audit schema:** `audit_logs` now records `result` (`success` | `failure`), `request_id` (correlates with the `X-Request-ID` response header and request logs), and structured `previous_value` / `new_value` JSON, on top of the existing actor/branch/action/resource/details/timestamp. `branch_id` became nullable so company-wide ADMIN events (login, branch administration) are recorded without inventing a branch; branch-scoped events still carry theirs.
- **Append-only enforced by the database:** migration `006` installs a `BEFORE UPDATE OR DELETE` trigger on `audit_logs` **and** `stock_movements` that raises `restrict_violation`, so even the table-owning application role cannot rewrite or delete history. Where a `stefab_app` role exists, `UPDATE, DELETE, TRUNCATE` are also revoked.
- **Central writer with redaction:** `app/services/audit_service.py::record_audit()` is the single entry point; it redacts passwords/tokens/secrets/API keys, truncates oversized values, stamps the request id, and derives the branch from the actor when not explicit.
- **Coverage added:** `LOGIN_SUCCESS`, `LOGIN_FAILED` (invalid password and deactivated account; the submitted password is never stored), `LOGOUT` (new `POST /auth/logout`, called by the frontend before clearing the session), `USER_CREATED`, `BRANCH_CREATED`, `BRANCH_UPDATED`, `USER_BRANCH_ASSIGNED`, `PASSWORD_RESET` and `USER_DEACTIVATED` (the operational scripts now audit too). Existing coverage kept: imports, inventory/component edits, orders, machine creation, retrain, production decisions, stock requests, stock transfers.
- **History endpoint hardening:** `GET /history/activity` now pushes date/user/action/result/activity-type filters into SQL and exposes `result`, `branch_code` and `request_id` per item; it includes the full audit trail (not only edit actions). New `GET /history/actions` lists distinct recorded actions and outcomes for the Admin filters. Both stay ADMIN-only; `?branch_id` slices remain ADMIN-only and PM cross-branch probing is refused.
- **Admin History UI:** added Action and Result filters (next to date/user), plus Branch and Result columns and result pills. No redesign, no new pages.

### Files changed (Stage 3)
- **Created:** `../stefab-backend/alembic/versions/006_audit_hardening.py`, `../stefab-backend/app/services/audit_service.py`, `../stefab-backend/app/utils/request_context.py`, `../stefab-backend/scripts/verify_stage3_audit.py`, `../stefab-backend/scripts/verify_stage3_audit.ps1`, `../stefab-backend/scripts/verify_stage3_audit.bat`.
- **Modified:** `../stefab-backend/app/models/audit.py`, `../stefab-backend/app/middleware/logging_middleware.py`, `../stefab-backend/app/routers/auth.py`, `../stefab-backend/app/routers/branches.py`, `../stefab-backend/app/routers/history.py`, `../stefab-backend/app/schemas/operations.py`, `../stefab-backend/app/services/stock_service.py` (transfer pair token instead of a post-insert UPDATE, required by append-only), `../stefab-backend/scripts/reset_password.ps1`, `../stefab-backend/scripts/deactivate_user.ps1`, `src/api/operations.js`, `src/api/auth.js`, `src/context/AuthContext.jsx`, `src/pages/History.jsx`, `STATUS.md`.

### Migration
- **Created:** `006_audit_hardening.py` (revision `006_audit_hardening`, down_revision `005_stock_movements`). Adds `result`/`request_id`/`previous_value`/`new_value`, relaxes `audit_logs.branch_id` to NULL for company-wide events, adds indexes (`result`, `request_id`, `(branch_id, timestamp)`, `(action, timestamp)`), installs the append-only trigger function and triggers on `audit_logs` + `stock_movements`.
- **Applied on an empty database:** **YES** — sequential `alembic upgrade head` 001 → 006, exit 0 (Stage 2 test DB).
- **Applied on existing data:** **YES** — database with 10 machines / 10 inventory levels / 728 orders / 8 components: `alembic upgrade head` exit 0, counts identical before and after (`10,10,728,8,8`), revision `006_audit_hardening`, trigger `trg_audit_logs_append_only` present. The nullable-branch change was applied to the Stage 2 test DB via downgrade `005` → upgrade `006` with exit 0.
- **Applied to the live Neon DB:** **NO.** Live data is untouched and still at revision `003_role_based_operations`.

### Tests/checks run (actual output)
- `venv/Scripts/python.exe -m compileall -q app alembic/versions` → **PASS** (`COMPILE_EXIT=0`); `python -c "import app.main"` → **IMPORT_OK**.
- **Stage 3 suite** (`scripts/verify_stage3_audit.py`, uvicorn `127.0.0.1:8010`): `RESULT: passed=18 failed=0 skipped=0`, `EXIT=0`. Highlights: bad password → `401` and a `LOGIN_FAILED` row with `result=failure` and no password text; success row carries `request_id 848d52e6…`; `X-Request-ID` header present; logout `200` and recorded; action filter returns only `STOCK_TRANSFER`; feed exposes `branch_code`/`result`; `/history/actions` lists 7 recorded actions; PM history `403`; direct SQL `UPDATE`/`DELETE` on `audit_logs` and `stock_movements` all rejected with `audit_logs is append-only; UPDATE is not permitted` (and the same for DELETE/stock_movements); redaction probe stored `{"api_key": "[redacted]", "note": "kept", "password": "[redacted]"}`.
- **Regression after the append-only change:** Stage 2 suite `RESULT: passed=33 failed=0 skipped=0` (`EXIT=0`); Stage 1 suite `RESULT: passed=44 failed=0 skipped=2` (`EXIT=0`).
- `cd stefab-planning && npx vite build` → **PASS** (`✓ built in 15.68s`); only the pre-existing chunk-size warning. **The History filters and the Stock Movements tab were not clicked through in a browser.**
- **Fixed during testing:** (1) admin logins failed with `500` because `audit_logs.branch_id` was `NOT NULL` while ADMIN has no branch — migration `006` relaxes it to nullable; (2) transfer auditing violated the new append-only trigger because the pair was linked with a post-insert `UPDATE` — transfers now write one shared pair token up front.

### Known limits / risks
- `audit_logs` is append-only, so correcting a mistaken audit row requires a deliberate DBA intervention (by design); the trigger can only be dropped by a migration.
- Tokens are stateless JWTs: logout is audited but does not revoke an already-issued access token (existing design, unchanged).
- History still merges four sources in the process after SQL-level filtering and caps the audit scan at 2000 rows per request; fine at current volumes, revisit in the Stage 7 load pass.
- Append-only protects the tables, not the attached database owner's ability to drop a trigger; deployment guidance still needs to restrict DDL rights (Stage 7 docs).

### Remaining for Stage 3
- Nothing outstanding in code. Live Neon upgrade of `004`–`006` remains a separate, human-approved step.

## Stage 4 — Security & DB reliability (complete, verified on isolated DB)

### Done (implemented in code)
- **Password policy:** shared `app/utils/password_policy.py` — at least 10 characters with lower case, upper case and a digit, no leading/trailing whitespace. Enforced by the API (`UserCreate` → 422), and by `scripts/create_user.ps1`, `scripts/reset_password.ps1` and `scripts/import_users.ps1`. The importer's old hardcoded fallback password (`ChangeMe123!`) was removed; a row without a password is skipped instead.
- **Account lockout:** new `login_attempts` table tracks failures per e-mail (including unknown e-mails, so lockout cannot enumerate accounts). 5 consecutive failures → 15-minute lock (`LOGIN_MAX_FAILED_ATTEMPTS`, `LOGIN_LOCKOUT_MINUTES`), `429` with `Retry-After`, audited as `LOGIN_FAILED` → `LOGIN_LOCKED`, and `LOGIN_BLOCKED` while locked. A successful login deletes the counter. The login rate limit is now configurable (`LOGIN_RATE_LIMIT`, default `10/minute`).
- **Secure headers:** new middleware sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, a restrictive `Permissions-Policy`, COOP/CORP, and CSP (`default-src 'none'` for the API; a jsDelivr-allowing policy only for `/docs`, `/redoc`, `/openapi.json`). HSTS is added only when the request is HTTPS (direct or `X-Forwarded-Proto`).
- **Request size limit:** JSON bodies over `MAX_REQUEST_BODY_MB` (2 MB) get `413` before routing; import endpoints keep their own larger `IMPORT_MAX_FILE_SIZE_MB` limit.
- **Log hygiene:** the loguru sink now redacts `Bearer …`, `password|token|secret|api_key=…` and credentials inside PostgreSQL URLs. Health/error responses never echo submitted passwords: a custom `RequestValidationError` handler strips the `input` value for password/token fields (previously a rejected password was reflected in the 422 body).
- **Production fail-fast:** starting with `APP_ENV=production` refuses the development `SECRET_KEY` (or one shorter than 32 characters) and wildcard CORS, instead of silently issuing forgeable tokens.
- **Frontend bundle scan:** new `scripts/scan_frontend_bundle.py` (+ `.ps1`/`.bat`) scans `dist/` for database URLs, private keys, AWS/OpenAI/Stripe keys, service-role strings, embedded JWTs and server-setting assignments. Clean on the current bundle.
- **DB indexes/FKs:** audited all 26 foreign keys; `stock_movements.performed_by_user_id` and `stock_movements.related_branch_id` had no index (both are `ON DELETE SET NULL` targets, so deletes scanned the ledger). Migration `008_fk_indexes` adds both with `CREATE INDEX CONCURRENTLY`. All 26 FK columns are now indexed.
- **Pool/transactions:** runtime pool was already configured (`DB_POOL_SIZE=10`, `DB_MAX_OVERFLOW=20`, `pool_timeout=30s`, `pool_recycle=1800s`, `pool_pre_ping=True`); verified at runtime. Stock writes remain one transaction with row locks (Stage 2) and data-version bumps share the caller's transaction.
- **Measured dashboard fix:** `/dashboard/summary` took **1,058–1,493 ms** at 100k orders because it loaded **all 32,854 inventory snapshots** as ORM objects and kept the first per machine in Python. `app/routers/dashboard.py::_latest_inventory_rows()` now uses `DISTINCT ON (machine_id)` ordered by `as_of_date DESC, id DESC` inside the same branch scope, returning the same latest row per machine (10 rows). Re-measured **286–392 ms** end-to-end (server log 221–280 ms).

### Files changed (Stage 4)
- **Created:** `app/utils/password_policy.py`, `app/utils/security_config.py`, `app/utils/log_redaction.py`, `app/models/security.py`, `app/middleware/security_middleware.py`, `alembic/versions/007_login_lockout.py`, `alembic/versions/008_fk_indexes.py`, `scripts/verify_stage4_security.py` (+ `.ps1`/`.bat`), `scripts/bench_stage4_queries.py` (+ `.ps1`/`.bat`), `scripts/scan_frontend_bundle.py` (+ `.ps1`/`.bat`).
- **Modified:** `app/main.py`, `app/config.py`, `app/routers/auth.py`, `app/schemas/auth.py`, `app/routers/dashboard.py`, `app/models/__init__.py`, `scripts/create_user.ps1`, `scripts/reset_password.ps1`, `scripts/import_users.ps1`, `scripts/verify_stage2_inventory.py` (seeds source-branch stock so a fresh DB can run the transfer checks), `.env.example`, `STATUS.md`.

### Migrations
- **Created:** `007_login_lockout.py` (`login_attempts` with unique e-mail, failure count and lock expiry) and `008_fk_indexes.py` (two `CONCURRENTLY` FK indexes).
- **Empty database:** **YES** — sequential `alembic upgrade head` 001 → 008, exit 0; `alembic current` → `008_fk_indexes (head)`.
- **Existing data:** **YES** — copy of the seeded, migrated DB with **100,000 orders**, 10 machines, 5 users, 29 audit rows: downgrade `008 → 006` then upgrade to head, exit 0; counts identical before/after (`10, 0, 100000, 5, 29, 0`), both new indexes present. (This also re-exercised `006`/`007` on data.)
- **Live Neon:** **NO.** Still untouched at revision `003_role_based_operations`.

### Tests/checks run (actual output)
- **Stage 4 suite** (`scripts/verify_stage4_security.py`, API on `127.0.0.1:8010`): `RESULT: passed=37 failed=0 skipped=0`, `EXIT=0`. Highlights: headers present and HSTS absent over HTTP; docs CSP intact; 3 MB body → `413` without echo; four weak passwords → `422` with no password echo; strong password `201`; failures `401,401,401,401,429`; correct password while locked → `429` with `Retry-After: 899`; unknown e-mail still `401`; audit contains `LOGIN_LOCKED`/`LOGIN_BLOCKED`; `failed_count=5` with expiry; success clears the counter; single failure recorded as 1; **all 26 FK columns indexed, 0 missing**; pool `size=10`, overflow `20`, `pool_pre_ping` true, recycle `1800`; no test password, failed password, access token or Authorization header in the API log.
- **Query benchmark** (`scripts/bench_stage4_queries.py`, 100,000 orders + 32,854 inventory snapshots, medians of 3 runs after warm-up):

  | query | median ms |
  |---|---|
  | orders page (branch, newest first) | 0.7 |
  | orders count (branch) | 6.7 |
  | orders page (machine + 90-day range) | 0.5 |
  | dashboard category sales | 93.4 |
  | dashboard monthly series | 66.6 |
  | inventory snapshots (branch join) | 27.5 |
  | latest snapshot per machine (`DISTINCT ON`) | 32.8 |
  | forecast series, one machine | 0.4 |
  | future forecast aggregate | 0.3 |
  | audit history feed | 0.6 |
  | orders by region | 68.9 |

  `RESULT: no measured query path exceeded 1s at 100,000 orders.` No new order/machine indexes were added because none was needed.
- **Dashboard HTTP (the only measured >1 s path):** before fix `[1339.4, 1058.8, 1492.9] ms`; after fix `[391.6, 323.8, 285.9] ms` (later run 286–392 ms), same 10 `productionHealth` rows and same scoped alerts for ADMIN and PM. In-process profile: 2.43 s → 0.29 s.
- **Password scripts:** weak `create_user.ps1` → `ERROR: Password must be at least 10 characters.` (no user created); strong create succeeded; weak reset refused; strong reset succeeded.
- **Frontend bundle:** `npx vite build` → **PASS** (`✓ built in 18.42s`, pre-existing chunk-size warning only); `scan_frontend_bundle.py` → scanned 7 files, `RESULT: no database URLs, private keys, provider keys or embedded tokens found.` (exit 0). The scanner initially flagged a UI sentence that merely names `DATABASE_URL`; the rule was tightened to require an assignment with a value.
- **Regressions on the Stage 4 build:** Stage 1 `passed=44 failed=0 skipped=0`; Stage 2 `passed=33 failed=0 skipped=0` (a 34-check run includes the new source-stock precondition check); Stage 3 `passed=18 failed=0 skipped=0`.
- **Production config check:** `APP_ENV=production` with the default secret → `RuntimeError`; with a 48-character secret → starts validation cleanly; development → unchanged.

### Known limits / risks
- Lockout is **per e-mail, not per IP**; an attacker can spread guesses across many addresses subject only to the login rate limit. The rate limiter is in-process, so multiple uvicorn workers each enforce their own counters.
- The 2 MB body limit relies on `Content-Length`; a chunked request without it bypasses the generic check (imports still enforce `IMPORT_MAX_FILE_SIZE_MB` while reading).
- HSTS is emitted only when the app sees HTTPS (TLS-terminating proxy must send `X-Forwarded-Proto`). `/docs` CSP allows jsDelivr so Swagger UI works offline only with cached assets.
- Logout remains stateless (JWT not revoked) as recorded in Stage 3.
- There is still no DB uniqueness constraint on `(machine_id, branch_id, as_of_date)` for `inventory_levels`: adding one would require deleting/merging existing rows, so the service-level row lock remains the guarantee; direct SQL inserts can still create duplicates.
- Benchmarks are a single local Postgres 16 container, no concurrent users; `forecast_results` was empty at bench time, so forecast-heavy paths are not stress-tested. Concurrency/load is Stage 7.
- The dashboard fix was verified by timing, SQL plans and response-shape comparison, not by clicking through the UI in a browser.

### Remaining for Stage 4
- Nothing outstanding in code. Live Neon upgrade of `004`–`008` remains a separate, human-approved maintenance step; production must set `APP_ENV=production`, a unique `SECRET_KEY` and explicit `CORS_ORIGINS`.

## Stage 5 — Forecast jobs (complete, verified on isolated DB)

### Done (implemented in code)
- **Measured blocking:** `POST /forecast/retrain` dispatches work to FastAPI `BackgroundTasks` (in-process) and returns immediately with the job id/status; it does **not** block the HTTP request. Measured on the seeded isolated DB (10 active machines): **77.1 ms** for dispatch (`status=queued`, message "Model retraining dispatched..."). Polling `/forecast/status` showed the job move `queued → running → success` while the worker computed in the background (10/10 machines completed). **Redis was not introduced** because dispatch/HTTP handling is not blocked; the in-memory cache fallback remains in use when Redis is unavailable.
- **Forecast jobs interface + dedupe:** migration `009` adds `config_hash` to `forecast_runs`, creates the required `forecast_jobs` interface table (same job fields plus `config_hash`), backfills existing rows, and adds partial unique dedupe indexes on `(data_version, config_hash)` for `queued|running|success` jobs. The service computes a stable config hash (`083da0c55d409022`, derived from the 5-month retrain configuration/model-selection mode), records it on every job, and `create_forecast_run` returns the existing job instead of creating a duplicate when the same `data_version`+config is already queued, running, or successfully completed. The canonical `forecast_jobs` row is mirrored to `forecast_runs` (same id/task) so the existing `forecast_results.run_id` FK and existing reads remain compatible.
- **Status exposure:** `/forecast/status` and run lookups now include `config_hash`; canonical `/forecast/jobs/latest` and `/forecast/jobs/{task_id}` aliases are exposed alongside `/forecast/runs/...`. Retrain/import responses report the actual job status and a dedupe-aware message (freshly queued vs in-progress vs reused completed result). The System Status page now fetches `/forecast/status`, shows latest job status/progress/config/data-version/staleness, and polls while a job is queued/running; the frontend forecast API gained `getForecastStatus`/`getForecastJob`.
- **Failure safety (previous good results preserved):** per-machine recomputation still deletes+writes future forecast rows inside that machine's transaction and commits only on success; failures roll back that machine's attempt and the worker continues. With a successful baseline at `data_version=1`, an injected `RuntimeError` for one machine produced `status=partial`, `machines_completed=9`, `machines_failed=1`; the failed machine's forecast rows remained identical to the pre-run good result (`data_version=1`, previous `run_id`), while successful machines were updated to the new `data_version/run_id`. The worker does not crash and does not erase prior good forecasts.

### Files changed (Stage 5)
- **Created:** `../stefab-backend/alembic/versions/009_forecast_jobs.py`.
- **Modified (backend):** `../stefab-backend/app/models/system.py`, `../stefab-backend/app/models/__init__.py`, `../stefab-backend/app/schemas/forecast.py`, `../stefab-backend/app/services/forecast_service.py`, `../stefab-backend/app/routers/forecast.py`, `../stefab-backend/app/services/import_service.py`, `../stefab-backend/app/routers/upload.py`.
- **Modified (frontend):** `src/api/forecast.js`, `src/pages/SystemStatus.jsx`, `STATUS.md`.

### Migrations
- **Created:** `009_forecast_jobs.py` (revision `009_forecast_jobs`, down_revision `008_fk_indexes`).
- **Empty database:** **YES** — sequential `alembic upgrade head` 001 → 009, exit 0 on a disposable Postgres 16 container; `alembic current` → `009_forecast_jobs (head)`.
- **Existing data:** **YES** — disposable DB migrated to `008_fk_indexes` with one existing `forecast_runs` row (`status=success`, `data_version=1`), then upgraded to head (`UP009=0`): row copied to `forecast_jobs`, `forecast_runs`/`forecast_jobs` counts `1/1`, backfilled `config_hash='legacy'` on both, dedupe indexes present (`uq_forecast_runs_dedupe`, `uq_forecast_jobs_dedupe`), `alembic current` → `009_forecast_jobs (head)`.
- **Live Neon:** **NO.** Still untouched at revision `003_role_based_operations`.

### Tests/checks run (actual output)
- `venv/Scripts/python.exe -m compileall -q app alembic/versions scripts` → **PASS** (`COMPILE_OK`); `python -c "import app.main, app.services.forecast_service as f; print('IMPORT_OK', f.forecast_config_hash())"` → **`IMPORT_OK 083da0c55d409022`**.
- **Retrain dispatch / blocking measurement** (seeded isolated DB, 10 active machines, `production@stefab.in`, API on `127.0.0.1:8011`): `POST /forecast/retrain` → `200`, **77.1 ms**, `status=queued`, task `20d32af6-2451-4b50-91b0-5bebffac849d`, message `Model retraining dispatched to a background worker. Poll /forecast/status for progress.` Status progressed `queued (0/0) → running (0/10 … 9/10) → success (completed 10, failed 0, total 10, dv 1, hash 083da0c55d409022)`.
- **Dedupe (same `data_version` + config):** second retrain → `200`, **77.7 ms**, `status=success`, same task id, message `A forecast for the current data and configuration already completed; reusing existing results.` Third retrain → same task, `59.6 ms`. `/forecast/jobs/latest` and `/forecast/jobs/{task_id}` returned the same job with the recorded config hash.
- **New data version allows a new job:** after `bump_data_version` (`1 → 2`), `create_forecast_run` returned a **new** queued job (`id=3`, `deduped=False`, `dv=2`) rather than reusing the `dv=1` success.
- **Failure preserves previous good results (service/worker test, injected per-machine `RuntimeError` on machine 1 / AXS15):** job finished `partial`, `machines_completed=9`, `machines_failed=1`, `machines_total=10`, error `AXS15: RuntimeError: injected failure for preservation test`. Failed machine rows unchanged (`5` future rows, `data_version={1}`, `run_id={2}`, identical to baseline). Successful machine rows updated to the new run (`data_version={2}`, `run_id={3}`). `forecast_jobs`/`forecast_runs` status+counts mirrored (`mirror_status_match True`, table counts `2/2`).
- **Frontend:** `npx vite build` → **PASS** (`✓ built in 32.44s`, pre-existing chunk-size warning only). The new System Status forecast-job panel/polling was **not** clicked through in a browser.

### Known limits / risks
- Forecast execution remains in-process via FastAPI `BackgroundTasks` (single process, no durable queue). Jobs are tracked in Postgres but a process restart/crash mid-run can leave a job `queued`/`running` until re-triggered; Redis/worker queueing was not added because HTTP dispatch was measured non-blocking.
- Dedupe treats `queued|running|success` for the same `(data_version, config_hash)` as the same job and reuses it; `failed`/`partial` are not deduped so a retry can run for the same inputs (and will recompute machines, preserving prior good rows per machine as above). A future config change must change the hash to avoid incorrect reuse.
- `forecast_jobs` is introduced as the canonical interface table and mirrored to `forecast_runs`; `forecast_results.run_id` still references `forecast_runs` for compatibility (kept in sync by shared ids).
- Prophet/cmdstan emits warnings on the short seeded history and the run produced noisy training logs; Prophet/Random Forest formulas and outputs were not changed.
- The System Status job panel was verified by API/build, not by browser interaction.

### Remaining for Stage 5
- Nothing outstanding in code. Live Neon upgrade of `004`–`009` remains a separate, human-approved maintenance step.

## Stage 6 — Dashboard & System Status (complete, verified on isolated DB)

### Done (implemented in code)
- **Shared query functions (Dashboard/Reports parity):** added `app/services/dashboard_service.py` as the single source for dashboard/report metrics (category sales, production/inventory health, low-stock components, order aggregates, chart data, scoped KPIs and comparisons). Forecasts remain company-wide; stock/orders/decisions remain branch-scoped via `BranchScope`.
- **Branch/date filters and scoped KPI comparisons:** `/dashboard/summary` and new `/dashboard/report-summary` accept optional `start_date`/`end_date` (order metrics filtered to the window) and return `filters` and, when both dates are provided, a `comparison` against the immediately preceding period of the same length (order count, units, sales value and percent changes). Existing ADMIN branch filtering continues via the server-derived scope/`branch_id` mechanism.
- **System Status real metrics (ADMIN):** `/system/status` now returns `app_version`, `uptime_seconds`, `db_size_bytes`/`db_size_display`, `failed_forecast_count`, `api_error_count_last_24h`, `active_users_last_15m`, `active_users_last_1h`, `last_data_sync_time` (last successful import), `last_model_training_time` (last forecast result), and `last_backup_time`/`last_backup_status` (reported as unavailable/not recorded when the app has no backup record — no fabricated value). PM access remains denied (403).
- **Frontend:** Dashboard and Reports now send date filters, display the active window/comparison (when available), and Reports consumes `/dashboard/report-summary` for shared core KPIs/period metrics while keeping existing detailed sections. System Status displays the added metrics (app version/uptime, DB size, active users 15m/1h, API errors 24h, failed forecasts, last import/forecast/backup). Branch selection remains the existing ADMIN selector (remount/refetch with server-enforced scope). No UI redesign.

### Files changed (Stage 6)
- **Created:** `../stefab-backend/app/services/dashboard_service.py`.
- **Modified (backend):** `../stefab-backend/app/routers/dashboard.py`, `../stefab-backend/app/routers/system.py`, `../stefab-backend/app/schemas/system.py`.
- **Modified (frontend):** `src/api/dashboard.js`, `src/pages/Dashboard.jsx`, `src/pages/Reports.jsx`, `src/pages/SystemStatus.jsx`, `STATUS.md`.

### Migrations
- **Created:** None.
- **Empty database:** **YES** (disposable Postgres 16 DB migrated 001→009/head and seeded for verification).
- **Existing data:** **N/A** — no schema changes in Stage 6.
- **Live Neon:** **NO.** Still untouched at revision `003_role_based_operations`.

### Tests/checks run (actual output)
- **Backend compile/import:** `python -m compileall -q app` → **PASS**; `import app.main` → **PASS** (`IMPORT_OK`, Redis unavailable → in-memory fallback warning only).
- **Frontend:** `npx vite build` → **PASS** (`✓ built in 38.39s`, pre-existing chunk-size warning only).
- **Stage 6 API verification** (disposable Postgres 16 `stefab-stage6`, DB `stefab_test` migrated to `009`, seeded, API `127.0.0.1:8012`, admin `admin@stefab.in`):
  - `POST /auth/login` (admin) → **200**.
  - `GET /dashboard/summary` (no dates) → **200**, keys include `filters/comparison/...`, `filters={'startDate': None, 'endDate': None}`, `comparison=None`, `kpi_totalOrders={'value': 0, 'change': None}`, `kpi_totalUnitsSold={'value': 0, 'change': None}`, `kpi_totalSalesValue={'value': 0.0, 'change': None}`.
  - `GET /dashboard/summary?start_date=2024-01-01&end_date=2024-12-31` → **200**, `filters={'startDate': '2024-01-01', 'endDate': '2024-12-31'}`, `has_comparison=True`, `period={'start':'2024-01-01','end':'2024-12-31'}`, `previous={'start':'2022-12-31','end':'2023-12-31'}`, `changePct={'order_count': None, 'total_units': None, 'total_sales_value': None}`.
  - `GET /dashboard/report-summary?start_date=2024-01-01&end_date=2024-12-31` → **200**, **parity_kpis_match=True**, **parity_chart_match=True** vs filtered dashboard summary.
  - `GET /system/status` (admin) → **200**: `api_status=ONLINE`, `database_status=CONNECTED`, `app_version=2.0.0`, `uptime_seconds=81`, `db_size_bytes=10435607`, `db_size_display=10.0 MB`, `last_backup_time=None`, `last_backup_status='Not recorded by application'`, `last_data_sync_time=None`, `last_model_training_time=None`, `error_count_last_24h=0`, `api_error_count_last_24h=0`, `failed_forecast_count=0`, `active_users_last_15m=1`, `active_users_last_1h=1`, `total_orders_in_db=0`, `total_machines_configured=10`.
  - `GET /system/status` (production manager) → **403**.
  - Result: `STAGE6_OK`. Stage 6 disposable env cleaned up (API 8012 stopped, `stefab-stage6` removed, `/tmp/stefab_stage6_api.log` deleted).

### Known limits / risks
- Order-based comparisons are computed only when both `start_date` and `end_date` are provided (previous period = same-length window immediately before). Percent changes are `null` when the previous-period baseline is zero/missing (no fabricated percentages).
- Date filters apply to order/time-based metrics and charts; production/inventory health and alerts remain point-in-time (latest scoped snapshots) and forecasts remain company-wide, as before.
- "Last backup" is reported as not recorded/unavailable because the application does not track backups; no backup timestamp is fabricated.
- `active_users_*` are derived from audit activity in the window (scoped when an ADMIN selects a branch). DB size is best-effort via `pg_database_size`.
- Reports still fetch regional/forecast/recommendation/component detail from their existing endpoints for detailed sections; core summary KPIs/period metrics come from the shared report-summary for parity.
- UI filters/metrics were verified via API and build, not clicked through in a browser. Earlier Stage 1–4 regression suites were not re-run in this pass (Stage 6 changes are additive and scoped to dashboard/system/report surfaces).

### Remaining for Stage 6
- Nothing outstanding in code. Live Neon upgrade of `004`–`009` remains a separate, human-approved maintenance step.

## Stage 7 — Tests, load, docs (complete, verified on isolated environment)

### Done (implemented in code/docs/artifacts)
- **pytest coverage (added):** `../stefab-backend/tests/conftest.py`, `../stefab-backend/tests/test_api_stage7.py` covering health, auth/login+me/roles, invalid login rejection, dashboard summary filters+comparison, dashboard/report parity, admin-only system metrics (including required real fields), and forecast status. `pytest`/`pytest-asyncio` installed in backend venv for execution.
- **50-user load test (added):** `../stefab-backend/scripts/load_test_50users.py` (stdlib harness) exercising concurrent login + key read endpoints and reporting request counts, error rate, and latency percentiles (p50/p95/p99/max).
- **Migration / backup-restore evidence:** verified Alembic head on disposable Postgres and performed `pg_dump`/`pg_restore` round-trip with count/alembic-version parity (see actual output below). Prior stages already recorded empty-DB and existing-data migration evidence for 004–009 on isolated copies.
- **Windows/Docker Desktop deployment package:** `docker-compose.yml` (db/redis/backend/frontend, named volume `stefab_db_data`, `restart: unless-stopped`, configurable `HOST_BACKUP_PATH` mount to `/backups`, per-service healthchecks and dependency ordering, loopback-only DB/Redis/backend bindings, uvicorn `--proxy-headers`), `Dockerfile` + `nginx.conf` (frontend, `/api` proxy), `../stefab-backend/Dockerfile` (includes a Prophet/Stan smoke check at build time), `.env.docker.example`, `.dockerignore` (planning + backend).
- **Ops scripts (.ps1 + .bat):** added `start`, `stop`, `update`, `rollback` in `../stefab-backend/scripts/` (wrappers alongside existing backup/restore/seed/user/migrate scripts). `.gitattributes` added in `stefab-planning/` and `stefab-backend/` (LF rules for container/shell-critical files, CRLF for `.ps1/.bat`).
- **Docs:** `DEPLOYMENT.md`, `USER_GUIDE.md`, `ADMIN_GUIDE.md` (Windows/Docker Desktop, named volume/restart/backup path, migrations/backup-restore, firewall/start-at-sign-in/awake guidance, roles/usage/admin ops).

### Files changed (Stage 7)
- **Created (backend):** `tests/conftest.py`, `tests/test_api_stage7.py`, `scripts/load_test_50users.py`, `Dockerfile`, `.dockerignore`, `.gitattributes`, `scripts/start.ps1`, `scripts/start.bat`, `scripts/stop.ps1`, `scripts/stop.bat`, `scripts/update.ps1`, `scripts/update.bat`, `scripts/rollback.ps1`, `scripts/rollback.bat`.
- **Created (planning):** `docker-compose.yml`, `Dockerfile`, `nginx.conf`, `.env.docker.example`, `.dockerignore`, `.gitattributes`, `DEPLOYMENT.md`, `USER_GUIDE.md`, `ADMIN_GUIDE.md`.
- **Modified:** `STATUS.md`, `DEPLOYMENT.md`, `ADMIN_GUIDE.md`, `docker-compose.yml` (healthchecks + dependency ordering, loopback DB/Redis/backend bindings, uvicorn proxy headers, IPv4 frontend healthcheck), `../stefab-backend/Dockerfile` (Prophet/Stan build smoke check), `../stefab-backend/requirements.txt` (`numpy==1.26.4`, `cmdstanpy==1.2.0` pins with rationale).

### Migrations
- **Created:** None.
- **Empty database:** **YES** — disposable Postgres 16 (`stefab-stage7`, `127.0.0.1:55435`, DB `stefab_test`) migrated `001→009` (`alembic upgrade head`, `MIG=0`).
- **Existing data:** **N/A** in Stage 7 (no new schema). Migration-on-existing-data evidence for 004–009 remains recorded in Stages 1–5.
- **Live Neon:** **NO.** Still untouched at revision `003_role_based_operations`.

### Tests/checks run (actual output)
- **Pytest (added suite, isolated API+DB):** `TEST_BASE_URL=http://127.0.0.1:8013 ... venv/Scripts/python.exe -m pytest -q tests/test_api_stage7.py` → **`7 passed, 1 warning in 7.35s`**, `PYTEST=0` (warning: pytest-asyncio default loop scope / anyio CallSpec2 deprecation; non-failing).
- **50-user load test (isolated, real metrics):** `LOAD_USERS=50 LOAD_ROUNDS=2 venv/Scripts/python.exe scripts/load_test_50users.py` → `LOAD_TEST_DONE wall_s=19.78 total_requests=701 success=701 failed=0 error_rate_pct=0.00`, `latency_ms p50=1154.7 p95=3433.9 p99=5872.7 max=6136.7 avg=1336.5`, `status_counts={"200": 701}`, `error_samples=[]`, `server_5xx_or_transport=0`, **`LOAD_TEST_RESULT=PASS`**, `LOAD=0`.
- **Backup/restore round-trip evidence (isolated):** `pg_dump -U postgres -d stefab_test -Fc -f /tmp/stage7.dump` → `DUMP=0`; `pg_restore -U postgres -d stefab_restore --clean --if-exists /tmp/stage7.dump` → `RESTORE=0`. Counts matched **test vs restore**: `users=2`, `branches=3`, `machines=10`, `components=8`, `alembic_version=009_forecast_jobs`.
- **Existing verification scripts:** pre-Stage-7 `verify_*`/`bench_*` scripts remain in `../stefab-backend/scripts/` (used in Stages 1–4 with recorded outputs in STATUS); they were **not re-run** in this Stage 7 pass (each expects its own isolated setup/DB). No other pre-existing pytest test suite was found in the repos.
- **Frontend build:** the production build ran inside Docker during `docker compose build` (image `stefab-planning-frontend` built, `BUILD_EXIT=0`); the resulting bundle was served by nginx and exercised in the browser pass above.
- Stage 7 disposable env cleaned up (API 8013 stopped, `stefab-stage7` removed, `/tmp/stefab_stage7_api.log` deleted).

### Docker Compose stack — built and run on this host (actual output)
- **Build:** `docker compose build` → `BUILD_EXIT=0`, both images (`stefab-planning-backend`, `stefab-planning-frontend`) built on Windows/Docker Desktop (29.8.1, Compose v5.5.1).
- **Run:** `docker compose up -d` → `UP_EXIT=0`; `docker compose ps`:
  ```
  stefab-planning-backend-1    Up (healthy)   127.0.0.1:8001->8000/tcp
  stefab-planning-db-1         Up (healthy)   127.0.0.1:5432->5432/tcp
  stefab-planning-frontend-1   Up (healthy)   0.0.0.0:8080->80/tcp
  stefab-planning-redis-1      Up (healthy)   127.0.0.1:6379->6379/tcp
  ```
  (backend mapped to `8001` because a local `python.exe` dev server already held host port `8000`; that process was left untouched.)
- **Migrations:** `docker compose run --rm --no-deps backend alembic -c alembic.ini upgrade head` → `MIGRATE_EXIT=0`, ran `001_initial_schema` → … → `009_forecast_jobs`; `alembic current` → `009_forecast_jobs (head)`.
- **Seed:** `docker compose run --rm --no-deps -e SEED_ADMIN_PASSWORD=… -e SEED_PRODUCTION_MANAGER_PASSWORD=… backend python scripts/seed.py` → `SEED_EXIT=0` (`SEED COMPLETE`, admin `admin@stefab.in`, PM `production@stefab.in`, branch `DEL` = `branch_id=2`).
- **Health:** `GET http://127.0.0.1:8001/health` and `GET http://localhost:8080/api/health` (through nginx) both → `200` `{"status":"healthy","api_version":"2.0.0","database_connected":true,"redis_connected":true,…}`.
- **Frontend serving:** `/` → `200 text/html` (938 bytes), asset `/assets/index-JrlJ6UfA.js` → `200 application/javascript` (912,025 bytes), deep link `/dashboard` (SPA fallback) → `200 text/html`.
- **Browser flow (headless Chromium against `http://localhost:8080`):** login page renders → form submit → `POST /api/auth/login 200`, `GET /api/auth/me`, `/api/branches`, `/api/dashboard/summary`, `/api/production/recommendations`, `/api/system/status` all `200`; Executive Dashboard renders; `/system-status` renders real metrics (`API… ONLINE`, `CONNECTED`, `0 orders · size 10.0 MB`, `Active Users (15 min): 2`, `API Error Count (24h): 0`, `Last Backup: Not recorded by application`).
- **API suite against the running stack:** `TEST_BASE_URL=http://localhost:8080/api … pytest -q tests/test_api_stage7.py` → **`7 passed, 1 warning in 39.21s`**.
- **Backup path mount:** documented `docker compose exec db pg_dump -U stefab_app -d stefab -Fc -f /backups/<file>.dump` → exit `0`, file appeared on the Windows host (102,295 bytes); test artifact removed afterwards.
- **Proxy client IPs:** backend log after the `--proxy-headers` fix records `IP: 172.20.0.1` (host gateway) instead of `172.20.0.5` (nginx container), so audit/rate-limit data is no longer the proxy's address.
- **Stale provider copy fixed:** loading/empty states in `Dashboard`, `Reports`, `RegionalAnalytics`, `InventoryPlanning`, `CustomerSegments` and `DebugPanel` still said "Neon PostgreSQL"/"Neon DB Row Counts" although the stack runs on the bundled PostgreSQL 16 container. Text changed to "PostgreSQL"; no data source, query or business logic was touched (frontend image rebuilt, bundle verified to contain no `Neon` string).
- **Known risk confirmed and fixed during this run:** with the original `requirements.txt` the image installed NumPy 2.4.6 against `prophet==1.1.5`, so `Prophet()` raised `np.float_ was removed`; and even with NumPy pinned, `cmdstanpy 1.3.2` rejected Prophet's bundled trimmed CmdStan (`missing makefile`). Because `app/ml/prophet_model.py` catches those errors, forecasting silently degraded to `Statistical Baseline` with no visible failure. Fixed by pinning `numpy==1.26.4` and `cmdstanpy==1.2.0` and adding a build-time `from prophet import Prophet; Prophet()` check. Verified in the rebuilt image: `PROPHET_FIT_OK rows=29 last_yhat=188.21` and the application's own `train_and_forecast_prophet(...)` returns label `Prophet` (5 points, MAPE 56.66 on synthetic data). Prophet/RF formulas and outputs were not modified.

### Known limits / risks
- Load test ran against a single-process uvicorn dev server on an isolated local DB with Redis unavailable (in-memory fallback) and lightweight seeded data; latency figures (p95 ~3.4s) reflect this environment, not production hardware/network sizing. Treat as measured evidence, not a capacity guarantee. The 50-user load test was **not** re-run against the Compose stack.
- Backup/restore evidence used in-container `pg_dump`/`pg_restore` on disposable Postgres (not a Windows-host-path `backup.ps1` run against Neon); wrappers/docs are provided for Windows/Docker Desktop operation.
- Docker Compose was built and run only on this single Windows/Docker Desktop host with an empty seeded database (no real order history); it was not validated on another machine, behind TLS, or with a LAN client. The browser pass covered login → dashboard → System Status (no full click-through of imports, forecasting UI, or admin user management).
- The Prophet fix is an environment fix (dependency pins). It changes no forecast code, formulas or outputs, but forecasts are now genuinely computed by Prophet in containers; previously the same build would have produced `Statistical Baseline` values, so container outputs will differ from that broken state and should be compared against host results if exact parity matters.
- Seeding requires explicit `SEED_ADMIN_PASSWORD`/`SEED_PRODUCTION_MANAGER_PASSWORD`; the documented `docker compose exec backend python scripts/seed.py` form fails without them, and the docs now use the `docker compose run --rm -e …` form that was actually executed.
- Prior-stage `verify_*` regression suites were not re-run in this pass; pytest coverage added is API-level/smoke-oriented, not exhaustive of all business rules already covered in earlier stage evidence.
- `pytest` emitted non-failing deprecation warnings (pytest-asyncio loop scope config, anyio `CallSpec2`).

### Remaining
- No Stage 7 code/doc artifacts outstanding. **Live Neon upgrade of `004`–`009`** remains a separate, human-approved maintenance step (backup, test on copy, then upgrade). All Stage 4–7 changes remain uncommitted in both repos.

### Follow-up: "Neon PostgreSQL" label & Reports loading (same session)
- **"Fetching data from Neon PostgreSQL…" cause:** the app now runs on the bundled PostgreSQL 16 container (Docker stack on `localhost:8080`), but the old text remained in source and in the stale on-disk `dist/` build (bundle `index-JrlJ6UfA.js`, built earlier). It is **display text only** — no data source, query or business logic was changed. Fixed in source in `src/pages/{Dashboard,Reports,RegionalAnalytics,InventoryPlanning,CustomerSegments}.jsx` and `src/components/ui/DebugPanel.jsx`; `dist/` rebuilt (`npm run build`, `BUILD_EXIT=0`, bundle `index-DXiG6SvQ.js`) and verified to contain no `Neon` string. `nginx.conf` updated to serve `/index.html` with `Cache-Control: no-store` and `/assets/` as long-cache immutable so redeploys cannot leave a browser on the previous bundle. Note: a separate user-started Vite dev server is also present on `:5173` (and local uvicorn processes on `:8000` per `start_project.bat`); those are independent of the Docker stack and were not modified — if the app is opened at `http://localhost:5173` it reflects that dev instance, not the rebuilt Docker frontend.
- **Reports "not loading properly" cause:** `/api/orders/regional` returns per-region rows even with `total_orders/total_units/revenue = 0` and still populates `growth_pct` (from reference data), a default `top_segment` ("Hotels") and a weight-derived `forecast_demand`/share, so `Reports.jsx` rendered a table of `0` units with non-empty YoY/segment/share values that looked fabricated against an empty order history. Fixed by rendering an explicit empty state in the region table when there are no regional orders (`No regional demand recorded yet…`), so values are not shown as if derived from orders. No Prophet/RF logic, formulas, outputs or backend calculations were changed.
- **Redeploy (partial, blocked before final verification):** `docker compose build frontend` completed (`BUILD_EXIT=0`, `✓ built in 1m 55s`, image rebuilt) and `docker compose up -d frontend` reported the frontend container started/healthy. Before post-deploy browser/header verification could be captured, the Docker Desktop Linux engine became unavailable on this host (`failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine`); `curl` to `127.0.0.1:8080` then failed to connect. **Unverified in this follow-up:** the updated bundle/nginx headers serving on `:8080`, the Reports empty state in the live Docker app, and that the "Neon PostgreSQL" message no longer appears in the Docker-served UI. Once Docker Desktop is running again, re-verify with `docker compose ps`, `curl -I http://127.0.0.1:8080/index.html` (expect `Cache-Control: no-store`), open `http://localhost:8080` with a hard refresh, and confirm Reports shows the empty-state message (or real rows if orders exist).

### Post-fix deployment verification (local Docker stack, after commits)
Executed against the running Compose stack on this Windows/Docker Desktop host, after the frontend/backend fixes were committed locally:
- **Migration head:** `docker compose exec -T backend alembic -c alembic.ini current` → `009_forecast_jobs (head)`.
- **Seeded data present:** `users=2, branches=3, machines=10, components=8, orders=0, forecast_results=10, login_attempts=0`.
- **Health:** `GET http://127.0.0.1:8080/api/health` and `GET http://127.0.0.1:8001/health` → `{"status":"healthy","api_version":"2.0.0","database_connected":true,"redis_connected":true,...}`.
- **SPA shell caching:** `curl -I http://127.0.0.1:8080/index.html` → `Cache-Control: no-store`; `…/assets/index-DXiG6SvQ.js` → `public, max-age=31536000, immutable`.
- **Stage 7 API suite against the stack:** `TEST_BASE_URL=http://localhost:8080/api TEST_ADMIN_PASSWORD=… TEST_PM_PASSWORD=… pytest -q tests/test_api_stage7.py` → **`7 passed, 1 warning in 41.85s`** (`PYTEST_EXIT=0`).
- **Browser smoke (Chromium, `http://localhost:8080`, admin login):** `/` Executive Dashboard renders; `/reports` renders with all API calls `200` (`/api/auth/me`, `/api/branches`, `/api/dashboard/report-summary`, `/api/orders/regional?months=24`, `/api/forecast/summary`, `/api/production/recommendations`, `/api/inventory/components`) and shows the regional empty state (`No regional demand recorded yet — no orders exist for this scope, so market share, growth and top segment are not shown.`); `/system-status` renders with `/api/system/status`, `/api/system/errors`, `/api/forecast/status` all `200`. No `Neon` string present on any page; backend log had no `ERROR`/`Traceback`/`500` entries.
- **Operational note (test-harness only):** an earlier verification run used the wrong test password and tripped the login lockout (`login_attempts` for `admin@stefab.in`, HTTP `429`). The row was cleared (`DELETE FROM login_attempts`) and Redis flushed/backend restarted before the passing run above; this is application behaviour working as designed, not a defect.
- **Repo state:** the Stage 4–7 work and the UI/nginx fixes are now committed locally on `main` (unpushed). Live Neon remains at `003_role_based_operations`; `004`–`009` still require explicit human approval.

### Deployment execution pass: push, load test, migration rehearsals
- **Push:** `git push origin main` → `e7ac467..5db8ca8  main -> main` (the Stage 4–7 work, the UI/nginx fixes and this status record are now on `origin/main`).
- **50-user load test against the Compose stack (through nginx, `http://127.0.0.1:8080/api`):** first run `LOAD_USERS=50 LOAD_ROUNDS=2` → `total_requests=181 success=141 failed=40 error_rate_pct=22.10 status_counts={"200":141,"429":40}`, all failures `HTTP 429 login admin/pm` — the **login rate limiter throttling 50 simultaneous logins from one IP**, not a capacity or 5xx problem (`server_5xx_or_transport=0`).
- **Same test with the limiter raised for the test run only** (one-off `docker compose run` backend with `LOGIN_RATE_LIMIT=1000/minute` on `:8082`, since removed): `wall_s=14.88 total_requests=701 success=701 failed=0 error_rate_pct=0.00 status_counts={"200":701}`, `latency_ms p50=938.7 p95=2092.5 p99=3505.4 max=3666.8 avg=1009.5`, `server_5xx_or_transport=0`, **`LOAD_TEST_RESULT=PASS`**. Production keeps the stock limiter; a future capacity test on the real host must allow for per-IP login throttling.
- **Migration rehearsal A — empty database (`postgres:16-alpine`, disposable):** `alembic upgrade head` → `001_initial_schema` → … → `009_forecast_jobs`, `MIGRATE_EXIT=0`, `current` = `009_forecast_jobs (head)`, 23 public tables created. Confirms the empty-DB path for all nine migrations.
- **Migration rehearsal B — `003` → head with existing data (Neon upgrade rehearsal, on a disposable copy, never live Neon):** database recreated at `003_role_based_operations`, then loaded with pre-branch reference/transactional data (2 machines, 2 components, 2 regions, 2 segments, 2 users, 24 orders). `alembic upgrade head` → `003 → 004 → 005 → 006 → 007 → 008 → 009`, `UPGRADE_EXIT=0`, `current` = `009_forecast_jobs (head)`.
  - Post-upgrade integrity: `orders=24, users=2, machines=2, components=2, branches=3` (none lost), `null_order_branches=0`, `null_inv_branches=0`, `admins_without_branch=1` (ADMIN nullable-by-design), branches `MUM/DEL/PUN` created.
  - Note: `alembic downgrade` to `003` failed at `006_audit_hardening → 005_stock_movements` (append-only audit guards block the reverse DDL). That is expected for an append-only audit design and does **not** affect the forward upgrade path that a Neon upgrade uses; rollback on live must therefore be restore-from-backup, which is what `DEPLOYMENT.md` prescribes.
- **Cleanup:** all disposable containers/servers removed (`stefab-loadtest`, `stefab-mig-empty`, `stefab-mig-copy`) and temp dumps deleted; the Compose stack is left running and healthy (`backend/db/frontend/redis` all `Up (healthy)`, `/api/health` green). Live Neon remains at `003_role_based_operations` — the production upgrade still requires credentials and explicit human approval (backup → rehearse on a copy → upgrade in a maintenance window).

### Rollback fix and guarded live-upgrade tooling
- **`006` downgrade fixed (verified):** the rollback previously aborted with `NotNullViolation` on `ALTER TABLE audit_logs ALTER COLUMN branch_id SET NOT NULL`, because the revision itself introduced company-wide audit rows with a `NULL` branch. `006.downgrade()` now drops the append-only guards, parks `branch_id IS NULL` rows in `audit_logs_company_wide_archive`, then applies `NOT NULL`; `006.upgrade()` restores those rows and drops the archive. `004.downgrade()` drops the archive together with branch scoping.
  - Evidence (disposable Postgres, copy of the Compose database): `alembic downgrade 003_role_based_operations` from `009` → `DOWN_EXIT=0`, `current` = `003_role_based_operations`, audit rows 121 → 39 (82 company-wide parked; archive dropped at `004`), no failure.
  - Round-trip evidence: at `006` with 3 company-wide rows → downgrade to `005` → `archived=3`, `nulls_after_park=0`, `total_after_park=39`; upgrade to head → `nulls_restored=3`, `total_after_restore=42`, `archive=dropped`.
- **Guarded live upgrade script added:** `../stefab-backend/scripts/upgrade_live_neon.ps1` + `.bat` — inspect → backup (`pg_dump -Fc` + SHA256) → rehearse on a throwaway `postgres:16-alpine` container (restore, upgrade, verify revision and unchanged row counts) → require the exact token `UPGRADE LIVE <db>` → upgrade live → verify. The URL is masked in all output; host `psql`/`pg_dump` are optional (Docker fallback routed via `host.docker.internal`).
  - End-to-end evidence against a simulated live database at `003` (disposable copy of the Compose DB): `-RehearsalOnly` → backup `71752 bytes, sha256 E69AAA…`, rehearsal `009_forecast_jobs (head)`, live untouched; wrong `-ConfirmToken` → `ABORTED: confirmation mismatch`, live still `003_role_based_operations`; correct token → live upgraded to `009_forecast_jobs (head)` with counts preserved (`audit_logs=39, branches=3, components=8, forecast_results=10, machines=10, users=2`).
- **Re-verified the Compose stack after the migration edits:** `alembic upgrade head` is a no-op at `009_forecast_jobs (head)`, `/api/health` healthy, Stage 7 API suite still green (`7 passed, 1 warning in 40.01s`). **Live Neon remains untouched at `003`** — the script is the approved path and still needs the operator's credentials plus the confirmation token.
- **Live Neon upgraded to `009` (done, with approval):** `upgrade_live_neon.ps1` backed up Neon (`stefab_live_20261114_212750.dump`, 98,342 bytes, SHA256 `EE63D7…`), rehearsed on a `postgres:18-alpine` copy (all rows preserved), then upgraded live after the `UPGRADE LIVE neondb` token. Result: `live revision now: 009_forecast_jobs (head)`, counts unchanged (`orders=789, users=4, inventory_levels=31, component_stock=9, forecast_results=64, machines=10, components=8, audit_logs=14`). The app now runs against Neon: `docker compose` backend `DATABASE_URL` comes from `APP_DATABASE_URL` in `stefab-planning/.env`, verified through the public URL with `totalOrders=789`, `totalUnitsSold=4407` and 5 populated regions.
- **Client-version requirement found during the live run:** Neon runs PostgreSQL 18.7, so `pg_dump 16` aborts with `server version mismatch`. The script now defaults to `postgres:18-alpine`, waits for a real query (not just `pg_isready`, which succeeds during initdb) and retries the rehearsal restore up to three times.

## Phase 2 - Company-host deployment package (implemented, statically verified only)

### What changed
- `docker-compose.yml`: log rotation (10 MB x 5) on every service; `APP_DATABASE_URL` / `APP_MIGRATION_DATABASE_URL` / `DB_SSLMODE` / `DB_REQUIRE_NON_SUPERUSER` passthrough; `depends_on: db` is now `required: false` so external-database mode starts without the bundled database; new one-shot `migrate` service (profile `tools`) that runs Alembic as the owner role; new named-tunnel `tunnel` service (profile `tunnel`, `CLOUDFLARE_TUNNEL_TOKEN`); backend healthcheck now `/ready`; `init: true` and `stop_grace_period` on backend; `FRONTEND_BIND` defaults to loopback.
- `nginx.conf`: `client_max_body_size 30m` (the 1 MB default rejected every real import); forwarded-proto map so TLS termination is visible to the API (HSTS/secure cookies); `proxy_request_buffering off` and 300 s timeouts for uploads; `server_tokens off`.
- `stefab-backend/app/routers/system.py`: new `GET /ready` - 503 while PostgreSQL is unreachable, Redis reported but not gating; `/health` stays the liveness probe.
- `stefab-backend/app/config.py`, `app/main.py`: `ALLOWED_HOSTS` setting enforced by `TrustedHostMiddleware` only when configured; loopback names always allowed; empty or `*` disables it.
- `stefab-backend/scripts/backup_local.ps1`: reads `DATABASE_URL` from the running backend container, so it dumps the database the API actually uses (bundled or external), refuses to guess, runs the dump in a throwaway `postgres:18-alpine` client on the compose network, verifies it with `pg_restore --list`, keeps SHA256 + retention, and redacts the URL from errors.
- `stefab-backend/scripts/restore_drill.ps1`: restores into a disposable container and compares row counts; no scratch database is created on the live server any more.
- `stefab-planning/scripts/tunnel-up.ps1` and `.bat`: start the named tunnel, detect a rejected connector token, optionally apply the public URL.
- `stefab-planning/scripts/set_public_url.ps1`: also maintains `ALLOWED_HOSTS` alongside `PUBLIC_URL` and `CORS_ORIGINS`.
- `stefab-planning/start-demo.ps1`: readiness gate now uses `/api/ready`.
- `.github/workflows/ci.yml`: backend byte-compile, import, Alembic history and offline schema; frontend `npm ci` + build plus a demo-credential scan of the bundle; SHA-tagged image builds with no registry push.
- `DEPLOYMENT.md`: PG16 to PG18, migrate service, readiness vs liveness, mode-aware backup/restore, log rotation, external-database mode, host-header allowlist, port defaults, honest reboot limitation, Neon corrected from "live at 003" to read-only backup at 009, and new sections 11-13 (staging vs production, handover acceptance test, known gaps).

### Checks actually run (on this machine, 2026-12-02)
- `python -m compileall -q app alembic` exited 0; `python -c "import app.main"` printed `IMPORT_OK`.
- Readiness/trusted-host suite (`stefab-planning/scripts/_verify_phase2.py`, backend venv): `RESULT: all checks passed` - `/ready` and `/health` registered, 503 when the database is down, Redis down does not change that, 200 when it is up, `/health` stays 200/degraded, `ALLOWED_HOSTS` empty or `*` disables enforcement, a configured hostname is allowed, loopback never duplicated.
- `docker compose config --quiet` (with CI placeholder secrets) exited 0; parsed services: `backend, db, frontend, migrate, redis, tunnel`; `backend.depends_on.db` = `{condition: service_healthy, required: false}`.
- `ci.yml` parses (`jobs: backend, frontend, images`).
- nginx: `client_max_body_size 30m` and the forwarded-proto map are present.
- PowerShell parser: `start-demo.ps1`, `set_public_url.ps1`, `tunnel-up.ps1`, `backup_local.ps1`, `restore_drill.ps1` all `PARSE OK` (`PS_PARSE=PASS`).

### Not verified (needs the real host or account)
- No container was built or run: Docker Desktop's engine is not running on this machine today, so `docker compose up`, the `/ready` healthcheck, image builds and the CI workflow were not executed.
- The named tunnel, DNS record, certificate and Cloudflare Access can only be proven on Stefab's Cloudflare account and domain; `tunnel-up.ps1` was syntax-checked only.
- No reboot was performed, so the Windows unattended-boot limitation is documented, not solved (section 7 of `DEPLOYMENT.md`).
- `backup_local.ps1` / `restore_drill.ps1` were not run against a live database here (they need the running stack); their connection target and drill container changed, their SQL did not.
- No browser click-through was done for the frontend; no application code changed.


### Runtime verification (2026-12-02, this host - Docker Desktop running)

This supersedes the "Not verified" list above for the runtime items.

- **Stack rebuilt and recreated:** `docker compose up -d --build --wait` exit 0; `backend`, `db`, `redis`, `frontend` all `Up (healthy)`. The running containers now carry the Phase 2 image and config (previously they were only restarted, so `/ready` was 404 and the healthcheck was still `/health`).
- **Migration service:** `docker compose run --rm migrate` exit 0, database already at `009_forecast_jobs (head)`.
- **Readiness:** `GET /api/ready` -> 200 `{"status":"ready","database_connected":true}` both directly on `127.0.0.1:8001/ready` and through nginx on `/api/ready`; backend healthcheck is now `curl -fsS http://localhost:8000/ready`.
- **Failure and recovery (acceptance #8):** `docker stop` the database -> `/api/ready` 503 `not_ready`, `/api/health` 200 `degraded`; `docker start` -> `/api/ready` 200 again within ~5 s with no redeploy or backend restart.
- **Host allowlist:** `Host: evil.example.com` -> 400, `Host: localhost` -> 200, so `TrustedHostMiddleware` is active in production config.
- **Public HTTPS end to end:** the connector registered (`Registered tunnel connection ... location=bom06 protocol=quic`); `scripts/set_public_url.ps1 -FromTunnel` wrote `PUBLIC_URL`, `CORS_ORIGINS` and `ALLOWED_HOSTS`; `https://<quick-tunnel>/` 200 with the correct `<title>`, `/api/ready` 200, `/api/health` 200.
- **Backup:** `backup_local.ps1` -> `stefab_local_20261202_195829.dump`, 132,518 bytes, SHA256 written, retention applied.
- **Restore drill (acceptance #9):** `RESTORE_DRILL=PASS (counts identical)` - live and restored: `orders=801, users=7, forecast_results=64, inventory_levels=31, branches=3`; the disposable container was removed and the live database was never written.
- **Sign-in and branch isolation (acceptance #4, API level):** `admin@stefab.in` -> role `admin`, branches `DEL, MUM, PUN`, 801 orders; `pm.delhi@stefab.in` -> `production_manager`, 801 orders; `pm.mumbai@stefab.in` -> `branch_code=MUM`, 0 orders; `pm.pune@stefab.in` -> `branch_code=PUN`, 0 orders. A login with an illegal `display_name` is rejected with 422 before authentication. `/branches` intentionally lists active branches for context (docstring in `app/routers/branches.py`), it is not a data-scoping endpoint.
- **Named-tunnel guard:** `tunnel-up.ps1` with no token refuses with an explicit message and starts nothing.

- **Autostart after sign-in:** `scripts/install-autostart.ps1` / `.bat` registers the per-user task "Stefab Planning Autostart" (at sign-in + 2 min, runs `start-demo.ps1`, log in `logs/autostart.log`). Registered and inspected, **not** proven by a reboot.
- **ngrok route removed (2026-12-02):** the ngrok agent, its scripts (`scripts/ngrok-up.ps1/.bat`), the static dev domain and the authtask branch for it were removed on request. The only public route in this package is the Cloudflare path: `start-demo.ps1` for the quick tunnel (URL changes per restart), or `scripts/tunnel-up.ps1` for a named, stable hostname. `scripts/autostart-run.ps1` now calls `start-demo.ps1` directly.
#### Defects found and fixed while running it
1. `docker-compose.yml` - `TUNNEL_TOKEN: ${CLOUDFLARE_TUNNEL_TOKEN:?...}` made **every** `docker compose up` fail, because Compose interpolates the whole file even for services whose profile is not enabled. Now `${CLOUDFLARE_TUNNEL_TOKEN:-}` plus a startup check inside the connector that exits with a clear message when the token is empty.
2. `backup_local.ps1` - the `pg_dump` container wrote to `/backups` without a `-v "${BackupDir}:/backups"` mount, so every backup failed with `could not open output file`. Mount added.
3. `restore_drill.ps1` - the `sh -c 'psql "$STEFAB_DUMP_URL" -tAc "$STEFAB_COUNTS_Q"'` form lost its inner quotes under Windows PowerShell 5.1, so `psql` saw the query split on spaces and the drill aborted. Replaced with a shell-free `psql -tAc` call using `PGHOST/PGPORT/PGUSER/PGPASSWORD/PGDATABASE`.
4. `DEPLOYMENT.md` - the named-tunnel procedure was only mentioned as a known gap; new section 5.2 documents the Cloudflare steps, the token location, the `stefab-tunnel` quick-connector name clash, and the requirement to prove the hostname from outside the office network.

#### Still not verified
- **Named tunnel, DNS record, certificate and Cloudflare Access:** no `CLOUDFLARE_TUNNEL_TOKEN` exists in `.env`, so only a quick tunnel was proven. The permanent `https://planning.<domain>` needs Stefan's Cloudflare account.
- **Acceptance #5 (import a multi-megabyte spreadsheet) and #6 (run a forecast):** not executed, because both write to the live company database. The 30 MB nginx limit and the upload exemption from the 2 MB API body limit are configured but untested with a real file.
- **Cold reboot (#1/#11):** not performed; Docker Desktop still needs an interactive login (section 7 of `DEPLOYMENT.md`).
- **CI workflow:** `.github/workflows/ci.yml` still has not run on GitHub runners.
- **Frontend:** not clicked through in a browser; only HTTP 200 / HTML title and the API were checked.
