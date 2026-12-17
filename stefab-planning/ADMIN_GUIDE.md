# Stefab Smart Planning — Admin Guide

This guide is for **Admin** users and operators responsible for configuration, user/branch management, monitoring, and operational procedures.

## 1. Roles, branches, and scoping

- **ADMIN:** company-wide access by default; may filter by branch where supported. Can manage branches and users, view System Status and admin history, and perform admin operations.
- **PRODUCTION_MANAGER (PM):** restricted to their assigned branch. The backend derives scope server-side; cross-branch access is denied (403) and data is not leaked.
- **Forecasts:** company-wide (clearly labeled). Stock/orders/decisions/requests/movements and related operational views are branch-scoped as designed.

### Branch/user management
- Use **Settings / branch management** (UI) to manage branches and assign users to branches (ADMIN).
- Operational scripts (in `stefab-backend/scripts/`, `.ps1` + `.bat`): `create_user`, `import_users`, `reset_password`, `deactivate_user`. These accept branch context where applicable (e.g. `-Branch`); follow script help/parameters and enforce strong passwords (policy is enforced server-side).
- Example (PowerShell): `.\create_user.ps1 -Email user@stefab.in -Name "User Name" -Role PRODUCTION_MANAGER -Branch DEL -Password <strong-password>`

## 2. System Status (admin)

System Status surfaces real metrics (no fabricated values): API/DB/Redis status, app version and uptime, DB size, last data import and last forecast run, failed forecast count, API/error counts (24h), active users (15m/1h), and last-backup time/status (shown as not recorded/unavailable if the app does not track backups). Forecast job panel shows latest job status/progress/config/data-version and staleness.

## 3. Imports, data, and forecasts

- **Imports:** CSV imports are transactional/validated; duplicates and cross-branch issues are rejected per rules. PM imports are constrained to their branch. Large/invalid files are rejected with clear errors.
- **Migrations:** Alembic-only (`alembic upgrade head`). Test on an empty DB and on a copy of existing data before upgrading real datasets. **Live Neon is at `003_role_based_operations`; upgrades `004–009` are pending separate, approved maintenance.**
- **Forecast jobs:** retraining dispatch is non-blocking; jobs are deduped by `(data_version, config_hash)` for active/success states. A failed/partial job does not erase previous good per-machine results; review and retry if needed.

## 4. Backups and restore

- DB data persists in the Docker named volume `stefab_db_data`. Host backup folder is mounted to `/backups` via `HOST_BACKUP_PATH` (see `docker-compose.yml` / `DEPLOYMENT.md`).
- **Backup:** `backup.ps1`/`backup.bat` or `docker compose exec db pg_dump ... -f /backups/<file>.dump`.
- **Restore:** `restore.ps1`/`restore.bat` or `pg_restore` into an isolated/target DB. Validate (health, `alembic current`, key counts) before relying on a restore.
- **Do not** run `docker compose down -v` unless you intend to delete the database volume.

## 5. Operational scripts (Windows .ps1 + .bat)

Located in `stefab-backend/scripts/`:
- **Stack:** `start`, `stop` (`-RemoveVolumes` destroys data), `update` (rebuild + migrate), `rollback` (alembic downgrade; backup first).
- **DB/data:** `backup`, `restore`, `migrate_from_neon` (accepts branch/migration parameters as implemented), `seed`.
- **Users:** `create_user`, `import_users`, `reset_password`, `deactivate_user` (accept `-Branch` where applicable).
- **Verification/support:** `verify_*`, `bench_stage4_queries`, `scan_frontend_bundle`.

Wrappers `.bat` call the corresponding `.ps1` with ExecutionPolicy Bypass.

## 6. Security and operations

- Enforce strong secrets (`SECRET_KEY`, DB passwords), `APP_ENV=production`, `DEBUG=false`, correct CORS/allowed hosts, and HTTPS + `COOKIE_SECURE=true` when exposed beyond trusted local access.
- Restrict network exposure of Postgres/Redis; allow inbound frontend/API ports only as needed via Windows Firewall.
- Docker Desktop: enable start at sign-in if required; prevent Windows sleep on hosts that must remain available. Services use `restart: unless-stopped`.
- Audit logs are append-only at the application/DB design level; do not attempt to edit/delete audit records. No secrets are logged by design.

## 7. Troubleshooting checklist

- **Cannot log in:** verify credentials, account active/not locked, backend reachable, DB healthy.
- **Data looks stale/missing:** check selected branch/date filters, last import time, and forecast job status/data version.
- **Service down after reboot:** confirm Docker Desktop running, containers up (`docker compose ps`), volumes intact, and host not asleep.
- **Errors spike:** check System Status and logs (`docker compose logs backend`); 5xx/API errors are counted in status metrics.
- **Forecasts say `Statistical Baseline` instead of `Prophet`:** the ML backend is unavailable in the container (dependency mismatch). See `DEPLOYMENT.md` §10 (Prophet requires the pinned `numpy`/`cmdstanpy` versions); the app falls back instead of failing, so an empty/odd forecast trend should be checked against this first.
- **Stack not `healthy`:** `docker compose ps`; the backend healthcheck calls `/health`, and the frontend only starts after the backend passes. `docker compose logs backend` shows startup/security-config failures.

## 8. Escalation / change control

- Treat schema changes, live DB upgrades, restores, and firewall/exposure changes as controlled operations: backup first, test on isolated copy, record actual outputs, and obtain approval for live changes.
