# Stage 0 Audit — Stefab Multi-Location & Hardening

**Date:** 2026-11-14  
**Scope:** `stefab-planning/` (React/Vite) and `../stefab-backend/` (FastAPI/SQLAlchemy/Alembic/PostgreSQL, Redis optional, Prophet+Random Forest).  
**Target:** One website, one PostgreSQL database, three locations (Mumbai, Delhi, Pune), hardened for real company use on **Docker Desktop for Windows (WSL2)**.

This audit is factual and short. It does not rebuild working modules.

## 1. What exists (verified)

- **Config/DB:** env-driven DB config (`app/config.py`, `DATABASE_URL`, optional `MIGRATION_DATABASE_URL`), Alembic-only schema management (no runtime `create_all`), `alembic/versions/001_initial_schema.py`, `002_scalability_and_reliability.py`, `003_role_based_operations.py` (applied on Neon per historical context), `data_version` counter used in cache keys/versioning.
- **Forecasting:** Prophet + Random Forest services (`app/ml/*`), advisory-locked retrains, versioned persisted results in `forecast_results`/`model_metrics`, `forecast_runs` tracking (`queued/running/success/partial/failed`, times, error, data_version, config hash), best-model selection and honest baseline labeling (recent fixes, uncommitted), forecasts currently triggered via FastAPI `BackgroundTasks` (`POST /forecast/retrain` returns task/run id) — **not Redis-queued workers**.
- **Imports:** transactional CSV imports with rollback threshold (20%) in `ImportService`; duplicate *file* prevention not observed (no file hash+branch dedupe). UTC-aware timestamps used in models/services.
- **Auth/RBAC:** `ADMIN` / `PRODUCTION_MANAGER` roles, backend `require_role`/`require_roles`, JWT auth, name-at-login/profile fields, `/auth/me`; frontend route guards/role-aware UI.
- **Operations/audit tables:** `production_decisions`, `stock_requests`, `activity_log` exist (migration 003) and are written for key actions; Admin History page exists. `activity_log` currently stores `action/entity/entity_id/description/user/role/timestamp/details` (not the full extended shape requested in Stage 3) and **append-only is not enforced at DB-privilege level** in app bootstrap (see gaps).
- **Inventory/orders/production logic:** machine stock/in-production and component stock updates, reorder/decision flows, dashboard/system/status endpoints and pages exist. ML formulas/outputs and business calculations exist and must remain unchanged.
- **Scripts/docs (partial):** `scripts/seed.py`, `bootstrap_db.sql`, `backup.sh/.bat`, `restore.sh/.bat` exist. No `Dockerfile`, no `docker-compose`, no `.gitattributes` at project root (vendored copies exist), no `DEPLOYMENT.md`, `USER_GUIDE.md`, `ADMIN_GUIDE.md`, no `STATUS.md`/`AUDIT.md` before this stage, no Windows `.ps1` operational scripts for start/stop/update/rollback/create_user/import_users/reset_password/deactivate_user/migrate_from_neon.
- **Tests/load:** no project `tests/`/pytest suite found; no locust/k6 load script found (only in dependencies).
- **Runtime notes:** backend can run locally against Neon; Redis configured for localhost but system has shown `MEMORY_FALLBACK` in status; `backend/.env` contains credentials (must remain private, never committed/logged).

## 2. Missing or broken vs stated “already implemented” (to fix, not rebuild)

| Claimed | Actual | Action |
|---|---|---|
| Docker Compose deployment package | No `Dockerfile`/compose in repos | Build Windows/Docker-Desktop-ready package (Stage 7/docs) with named DB volume, `restart: unless-stopped`, configurable Windows backup path mount |
| DEPLOYMENT.md, USER_GUIDE.md | Not present | Create/update docs (Stage 7) |
| User-management scripts | Not present as operational scripts | Add `.ps1` + `.bat` wrappers: create_user, import_users, reset_password, deactivate_user, migrate_from_neon (accept `-Branch`) |
| backup/restore scripts | `.sh` and `.bat` exist, no `.ps1` | Add `.ps1` wrappers; keep behavior; ensure configurable Windows backup path |
| System Status page | Present | Extend with required real metrics (Stage 6) |
| Append-only/auditable-everything | Partial | Harden schema, coverage, DB privileges where feasible, UI filters (Stage 3) |
| Branch/multi-location support | **None** | Full Stage 1–2 implementation |

## 3. Gaps vs requirements (risks)

- **Branches/scoping:** no `branches` table; no `branch_id` on users/orders/inventory_levels/component_stocks/stock_movements/production_decisions/stock_requests/data_imports/activity_log; no server-derived scoping dependency; no cross-branch 403/no-leak enforcement; no branch UI/selector/badge/filters; imports lack `branch_code`, user-branch defaulting, cross-branch rejection, and file-hash+branch dedupe.
- **Inventory integrity:** no `stock_movements` ledger, no adjustment history view, no transfer workflow/atomicity, no explicit `SELECT ... FOR UPDATE` row-locking for concurrent stock changes (risk of race/negative stock), alerts exist partially but must be aligned to existing thresholds/logic and shown on Dashboard+Inventory; `data_version` increment not guaranteed in same transaction for every stock change.
- **Audit log:** missing `branch_id`, `previous_value/new_value` (JSON), `request_id`, `result`; not all required actions covered (login/logout/failed login, user create/deactivate/password change, imports, forecast runs, transfers, branch/admin changes etc. need verification/extension); no append-only DB enforcement (bootstrap grants DELETE/UPDATE to app role broadly) and edit/delete endpoints must not exist; sensitive data must never be logged.
- **Security/DB reliability:** need verification/fixes for password policy (>=10 mixed), login rate limiting + temporary lockout, token expiry, secure headers, request size limits, HTTPS-only when configured (else documented), generic errors, no secrets in frontend bundle/logs; indexes/FKs for branch_id+dates, pool vs max_connections, transactions for multi-step ops; ~100k-order EXPLAIN ANALYZE not yet evidenced.
- **Forecast jobs:** `forecast_runs` exists but spec requires `forecast_jobs` with stated statuses/fields and dedupe on `(data_version, config hash)` (current uniqueness differs — partial vs success/versioning nuance). Forecasting currently runs in-process background task (does not block HTTP response) but does **not** use Redis queue; must **measure** blocking and only move to Redis if blocking, then report. Failed job must not crash app or erase previous good results (current behavior largely preserves results; must verify).
- **Dashboard/System Status:** missing required branch/date filters, company-wide/own-branch scoped KPI sets, shared query functions ensuring Dashboard/Reports match, and several admin metrics (uptime, app version, failed forecast count, API error count, last backup, last import, last forecast, DB size, active users 15 min). Reports parity must be checked carefully.
- **Windows/ops:** no `.ps1` scripts, no root `.gitattributes` enforcing LF for container-run files, no compose/named-volume/backup-path-mount/restart policy, no firewall/start-at-sign-in/awake docs.
- **Testing:** no pytest coverage for required cases, no migration-empty+existing-db evidence in repo, no backup/restore round-trip evidence, no 50-user load test results. Existing tests: none found to run.
- **Data safety/migrations:** existing Neon data is real; backfill must default to `DEL` (`DEFAULT_BRANCH_CODE` env, default `DEL`) and be documented. Migrations must be safe/idempotent where appropriate and verified on empty DB and copy of existing data.

## 4. Conflicts / least-disruptive choices

- **`forecast_jobs` vs `forecast_runs`:** keep existing `forecast_runs`/`forecast_results` machinery (advisory lock, persistence, reuse) and introduce `forecast_jobs` as the required interface/table (migration + compatibility mapping/service updates) rather than rewriting forecast logic. Do not change Prophet/RF formulas or outputs.
- **Forecast execution:** measure first; only introduce Redis-backed background execution if API requests are blocked. Report outcome regardless.
- **“Company-wide forecast, clearly labelled” + branch views:** keep forecasts company-wide; scope stock/orders/decisions/requests/movements by branch and label forecast context in UI/API responses without changing forecast computation.
- **DB append-only enforcement:** `bootstrap_db.sql` currently grants `UPDATE, DELETE` to app role on all tables; Stage 3 will tighten privileges for `activity_log` (and document migration/role steps) while ensuring the app never exposes edit/delete paths — least disruptive, but requires careful migration on existing DB/roles.
- **Per-branch forecasting:** explicitly **not** added per rules.
- **Existing uncommitted fixes:** prior ML/query/UI fixes in working tree are preserved; changes will be layered without rewrites.

## 5. Plan by stage

- **Stage 0 (done in this pass):** `AUDIT.md`, `STATUS.md` created; inventory/gap analysis recorded.
- **Stage 1 — Branches & scoping:** Alembic migrations (`branches`, `branch_id` columns/backfills/default `DEL`, indexes/FKs), models/schemas, seed branches, central server-side scoping dependency applied to every relevant query/endpoint, Settings branch management + user assignment (ADMIN), user scripts accept `-Branch`, header branch selector (ADMIN) / badge (PM), import `branch_code` + PM cross-branch rejection + file-hash+branch dedupe, cross-branch 403/no-leak tests.
- **Stage 2 — Centralized inventory & sales:** branch/consolidated views & filters, `stock_movements` + adjustment history, transactional row-locked stock changes rejecting invalid/negative quantities, atomic transfers (two movement rows, no in-transit), low/out-of-stock alerts (existing thresholds), `data_version` bumps in same transactions.
- **Stage 3 — Audit hardening:** extend `activity_log`, cover required actions, append-only enforcement, no secrets, Admin History filters (user/branch/action/result/date, paginated).
- **Stage 4 — Security & DB reliability:** verify/fix auth/security controls and headers/limits/log hygiene, frontend bundle secret scan, indexes/FKs/pool/transactions, seed ~100k orders and run EXPLAIN ANALYZE, fix only measured >1s issues.
- **Stage 5 — Forecast jobs:** measure blocking; add `forecast_jobs`/dedupe/status UI exposure; Redis background only if needed; preserve previous good results on failure.
- **Stage 6 — Dashboard & System Status:** branch/date filters, scoped KPIs/comparisons, shared query functions for Dashboard/Reports parity, missing real system metrics (ADMIN).
- **Stage 7 — Tests, load, docs:** pytest coverage + existing tests, migration/backup-restore evidence, 50-user load test (locust/k6 if present or minimal harness) with real metrics, `DEPLOYMENT.md`, `USER_GUIDE.md`, `ADMIN_GUIDE.md`, Windows `.ps1`/`.bat` ops scripts, `.gitattributes` LF rules, compose/named volume/restart/backup-path/firewall docs.

**Execution rule:** continue stage by stage without waiting; after every stage update `STATUS.md` with done/files/migrations/actual test output/known limits/remaining. Mark complete only when tests actually ran. If low on context/quota, finish current stage cleanly, update `STATUS.md`, and stop.
