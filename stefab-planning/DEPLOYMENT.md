# Stefab Smart Planning — Deployment Guide (Windows / Docker Desktop)

This document describes how to deploy and operate the Stefab Smart Demand & Production Planning System using the provided Docker Compose package on **Docker Desktop for Windows (WSL2 backend)**.

> **Data safety:** Never point this stack at the live Neon/production database for testing. All verification in this project stage was performed on isolated disposable databases. Live Neon remains on its existing migration head until a separate, human-approved upgrade is executed with a backup.

## 1. Prerequisites

- Windows 10/11 with **Docker Desktop** installed and running (WSL2 engine recommended).
- At least 8 GB RAM available to Docker (Prophet/ML workloads benefit from more).
- Ports available (defaults): `8080` (frontend), `8000` (backend API), `5432` (Postgres), `6379` (Redis). Adjust `*_PORT` values in `.env` if a port is already taken (for example a local dev API on 8000).
- Default host bindings: `8080` on all interfaces (LAN users reach the app here), while the backend API, Postgres and Redis bind to `127.0.0.1` only. Override with `FRONTEND_BIND`, `BACKEND_BIND`, `DB_BIND`, `REDIS_BIND` if you deliberately need remote access.
- Git/PowerShell for running scripts.

## 2. Package contents (key files)

- `stefab-planning/docker-compose.yml` — services: `db` (Postgres 18), `redis`, `backend` (FastAPI), `frontend` (Nginx + built React SPA), plus two opt-in services: `migrate` (one-shot Alembic upgrade, profile `tools`) and `tunnel` (named Cloudflare Tunnel connector, profile `tunnel`).
- `stefab-planning/Dockerfile`, `stefab-planning/nginx.conf` — frontend image (`/api` proxied to backend).
- `stefab-backend/Dockerfile` — backend image.
- `stefab-planning/.env.docker.example` — environment template.
- `stefab-backend/scripts/` — operational scripts (`.ps1` + `.bat` wrappers): `start`, `stop`, `update`, `rollback`, `backup`, `restore`, `seed`, `create_user`, `import_users`, `reset_password`, `deactivate_user`, `migrate_from_neon`, and verification helpers.
- `.gitattributes` (both repos) — line-ending rules (LF for container/shell-critical files).

## 3. First-time setup

1. **Configure environment**
   - In `stefab-planning/`, copy `.env.docker.example` to `.env`.
   - Set strong values: `POSTGRES_PASSWORD`, `SECRET_KEY` (>=32 chars), and review `CORS_ORIGINS` / `ALLOWED_HOSTS` for the URL users will access.
   - Set `HOST_BACKUP_PATH` to a **Windows folder** Docker Desktop can mount (e.g. `C:/stefab-backups`). This path is mounted into the DB container as `/backups`.

2. **Start the stack**
   ```powershell
   cd stefab-planning
   docker compose up -d --build
   ```
   Or use `stefab-backend\scripts\start.ps1` (defaults to the planning compose directory).
   Wait for all four services to report `healthy` (`docker compose ps`). The backend only starts after Postgres and Redis are healthy, and the frontend only after the backend healthcheck passes.

3. **Apply migrations (Alembic, required)**
   ```powershell
   docker compose run --rm migrate                                   # alembic upgrade head
   docker compose run --rm backend alembic -c alembic.ini current     # expect 009_forecast_jobs (head)
   ```
   The `migrate` service runs as the owner role (`MIGRATION_DATABASE_URL`, falling back to `DATABASE_URL`) and is deliberately **not** part of `up`: a rollout never races a schema change. Migrations must be applied before serving traffic (the API starts fine but tables do not exist until this step). Verify on an empty DB and on a copy of existing data before upgrading any real dataset.

4. **Seed (optional, first-time/dev)**
   ```powershell
   docker compose run --rm -e SEED_ADMIN_PASSWORD="<strong-password>" `
     -e SEED_PRODUCTION_MANAGER_PASSWORD="<strong-password>" `
     backend python scripts/seed.py
   ```
   `scripts/seed.py` **requires** both passwords and exits with an error if they are empty, so pass them as shown (container env, not host env). Optionally set `SEED_ADMIN_BRANCH` (default `DEL`). Do not commit secrets; prefer shell history-safe input where possible.

5. **Verify**
   - Frontend: `http://localhost:8080` (default) — the SPA login page loads
   - API readiness through the proxy: `http://localhost:8080/api/ready` → `{"status":"ready","database_connected":true,...}` (200). `/api/health` is the liveness variant and stays 200 even when the database is down.
   - Direct API readiness (loopback only): `http://127.0.0.1:8000/ready`
   - `docker compose ps` must show `healthy` — the backend container is only marked healthy when `/ready` returns 200.
   - Log in with a seeded account and confirm Dashboard/System Status load; deep links such as `/system-status` work (nginx SPA fallback).

## 4. Docker Compose behavior

- **Named DB volume:** `stefab_db_data` persists PostgreSQL data across container restarts/recreates. **`docker compose down -v` removes volumes and deletes data** — do not use `-v` unless you intend to destroy the database.
- **Restart policy:** all services use `restart: unless-stopped` (auto-restart on failure/reboot unless explicitly stopped).
- **Healthchecks:** `db`/`redis` use `pg_isready`/`redis-cli ping`; `backend` calls `GET /health` (API + database); `frontend` fetches `/` with `wget` against `127.0.0.1` (nginx listens on IPv4 only, so `localhost` can resolve to `::1` and fail). `docker compose ps` should show `healthy` for all four.
- **Proxy and client IPs:** nginx proxies `/api/*` to `backend:8000` and strips the `/api` prefix; the backend runs with `--proxy-headers --forwarded-allow-ips` so audit logs and rate limiting see the real client IP instead of the nginx container IP.
- **Backup path mount:** `${HOST_BACKUP_PATH:-./backups}` on the host is mounted to `/backups` in the `db` container. Use this for `pg_dump` outputs accessible from Windows.
- **Redis:** included for forecast caching; `/health` reports `redis_connected: true`. The app still falls back to in-memory cache if Redis is unavailable, and forecast execution remains in-process by design.
- **Frontend build arg:** `VITE_API_URL` (default `/api`) is baked into the bundle at build time; change it only if the API is served from a different origin/path.
- **Readiness vs liveness:** `/ready` returns 503 while PostgreSQL is unreachable and is what the container healthcheck uses, so nginx is never put in front of an API that cannot serve requests. `/health` is the liveness probe and always answers 200 with a `degraded` status, which is what the watchdog and the System Status page read.
- **Log rotation:** every service uses the `json-file` driver capped at 10 MB x 5 files. Without it an unattended host slowly fills its disk with container logs.
- **External database mode:** set `APP_DATABASE_URL` (runtime role) and `APP_MIGRATION_DATABASE_URL` (owner role) in `.env`, then start without the bundled database: `docker compose up -d --build --wait backend frontend redis`. `depends_on: db` is declared `required: false`, so nothing blocks on a service that is not running. `DB_SSLMODE` defaults to `disable` for the compose network; an `sslmode` already inside the URL (Neon) always wins.
- **Upload limit:** nginx allows 30 MB per request (`client_max_body_size`), above the API's 25 MB import cap. The nginx 1 MB default used to reject every real spreadsheet.
- **Host header allowlist:** `ALLOWED_HOSTS` is empty (no restriction) by default. Once the public hostname exists, `scripts/set_public_url.ps1` writes it there together with `localhost,127.0.0.1,backend`; loopback names are always accepted so a container healthcheck can never be broken by it.
- **Ports:** `FRONTEND_BIND` now defaults to `127.0.0.1`. Employees use the public hostname, not the host port; set `FRONTEND_BIND=0.0.0.0` only when LAN access to port 8080 is genuinely wanted.

## 5. Backups and restore (evidence-driven)

- **Backup (any deployment mode):** `stefab-backend/scripts/backup_local.ps1` (wrapper `backup_local.bat`, scheduled as the daily 02:00 task "Stefab Daily Backup").
  It reads `DATABASE_URL` from the running `backend` container, so it always dumps the database the API is actually using — bundled or external — and refuses to run rather than guess. The dump is produced by a throwaway `postgres:18-alpine` client joined to the compose network, so no host `pg_dump` is needed and the client major version always matches the server.
  ```powershell
  cd stefab-backend
  ./scripts/backup_local.ps1
  ./scripts/backup_local.ps1 -BackupDir D:/stefab-backups -RetentionDays 30
  ```
  Each run writes `stefab_local_<stamp>.dump` plus a `.sha256`, verifies the archive with `pg_restore --list` (an unreadable dump fails the run), and prunes files older than the retention window. The connection URL is never printed.

- **Restore drill (run weekly, and after every schema change):** `stefab-backend/scripts/restore_drill.ps1` restores the newest dump into a disposable PostgreSQL container on `127.0.0.1:55440`, compares `orders / users / forecast_results / inventory_levels / branches` against the live database, prints `RESTORE_DRILL=PASS`, and removes the container. **The live database is never written to** — no scratch database is created on the live server, which matters when live is a managed instance such as Neon.
  ```powershell
  ./scripts/restore_drill.ps1
  ./scripts/restore_drill.ps1 -DumpFile C:/backups/stefab_local_20261120_020000.dump
  ```

- **Restoring over the bundled database** (replaces data — only after a passing drill and with the stack's owners informed):
  ```powershell
  docker cp ./stefab_local_<stamp>.dump <db-container>:/tmp/restore.dump
  docker compose exec -T db pg_restore -U stefab_app -d stefab --clean --if-exists --no-owner /tmp/restore.dump
  ```
  Then run `/ready`, `alembic current`, and repeat the drill's count comparison before declaring recovery complete.

## 5.1 Permanent hostname via named Cloudflare Tunnel

`trycloudflare` quick tunnels are demo-only: the URL changes on every restart
and the hostname belongs to nobody. Production uses a named tunnel on a
Stefab-owned domain, one outbound-only connector container, and no inbound port
opened on the host.

1. In Cloudflare Zero Trust -> Networks -> Tunnels, create a tunnel, add a public
   hostname (e.g. `planning.stefab.in` -> `http://frontend:80`, the compose
   service name inside the stack), and copy its connector token.
2. Put the token in `stefab-planning/.env` as `CLOUDFLARE_TUNNEL_TOKEN=...`.
   It is a credential: `.env` only, never committed, never pasted into a ticket.
3. Remove any demo connector that is still running (`docker rm -f stefab-tunnel`;
   the compose service is named `tunnel`, so both would answer at once), then:
   `powershell -ExecutionPolicy Bypass -File scripts/tunnel-up.ps1 -Hostname planning.stefab.in`
   The script refuses to start without a token, waits for
   `Registered tunnel connection`, and fails loudly if Cloudflare rejects it.
4. On success it calls `scripts/set_public_url.ps1`, which writes `PUBLIC_URL`,
   `CORS_ORIGINS` and `ALLOWED_HOSTS` and restarts the backend. A hostname that
   is missing from `ALLOWED_HOSTS` is answered with **400** by
   `TrustedHostMiddleware`, so this ordering matters.
5. Plain `docker compose up` never needs the token. The connector is profile
   gated (`--profile tunnel`) and the token is only read when that profile
   starts; a missing token makes the connector fail with an explicit message
   instead of breaking every other command.
6. Prove it from **outside** the office network: `https://<hostname>/api/ready`
   must return 200 and the certificate must be valid with no browser warning.

## 6. Updates and rollback

- **Update (rebuild + migrate):** `stefab-backend\scripts\update.ps1` runs `docker compose up -d --build` and `alembic upgrade head`.
- **Rollback:** `stefab-backend\scripts\rollback.ps1 -Revision -1` runs `alembic downgrade` (review reversibility and take a backup first). Redeploy the matching application version if schema/code must stay compatible.
- **Stop/start:** `stop.ps1` / `start.ps1`. `stop.ps1 -RemoveVolumes` destroys DB data (guarded by explicit flag).

## 7. Windows operations notes

- **Firewall:** allow inbound TCP to the published frontend port (default 8080) only from trusted networks/users if others must access the machine. Postgres (5432), Redis (6379) and the backend API (8000) are bound to `127.0.0.1` by default and are therefore not reachable from the LAN; do not widen `DB_BIND`/`REDIS_BIND`/`BACKEND_BIND` unless you also firewall and secure them.
- **Docker Desktop cannot start containers before an interactive sign-in.** `restart: unless-stopped` only works once the engine is running inside a signed-in session, so a Windows box that reboots to the lock screen serves nobody until someone logs on. Choose one before go-live:
  1. automatic sign-in for a dedicated service account (Autologon/Sysinternals) plus BitLocker and a physically controlled machine, with Docker Desktop set to "Start Docker Desktop when you sign in"; **or**
  2. host the stack on a small always-on Linux machine (Docker Engine starts at boot, no interactive session needed); **or**
  3. keep a documented, staffed restart ritual — someone signs in after any reboot, and monitoring covers the gap.
  This is an IT decision; nothing in this repository can make Docker Desktop start headless on an unattended Windows host. Whichever option is chosen must be proven with a real reboot before the handover acceptance test.
- **Autostart after sign-in (implemented, not yet reboot-tested):**
  `scripts/install-autostart.ps1` (double-click `install-autostart.bat`)
  registers the per-user task **Stefab Planning Autostart**. It runs
  `start-demo.ps1` two minutes after Dell signs in: start Docker Desktop if the
  engine is down, `docker compose up -d --wait`, wait for `/api/ready`, recreate
  the quick tunnel, re-apply `PUBLIC_URL`/`CORS_ORIGINS`/`ALLOWED_HOSTS`.
  Log: `stefab-planning/logs/autostart.log`. Remove it with `-Uninstall`.
  It does **not** remove the sign-in requirement - it only removes the manual
  steps that follow a sign-in. With a named tunnel, point this task at
  `scripts/tunnel-up.ps1` instead so the hostname stays stable.
- **Keep machine awake:** for a workstation-hosted deployment, configure Windows Power & sleep settings to prevent sleep during operating hours (or use an always-on host/VM). `restart: unless-stopped` restarts containers after Docker/host restart, but a sleeping machine will not serve users.
- **WSL2 resources:** if builds/ML runs are slow or killed, increase Docker Desktop WSL2 memory/CPU limits.

## 8. Migrations and live Neon

- Schema changes go through Alembic only. Verify every migration on an **empty database** and on a **copy of existing data** before applying to live.
- **The authoritative database is the company host's PostgreSQL** (volume `stefab_db_data_pg18`, migrations `001`→`009`). Neon is a **read-only backup copy at `009_forecast_jobs`**: this project must not write to it (no migrations, no imports, no application traffic) unless a human deliberately promotes it back, which is a separate approved step with its own backup and rehearsal.
- Do not point a staging stack at the production database, and do not point any stack at Neon to "test" it.

## 9. Security checklist

- Set unique, strong `SECRET_KEY` and DB passwords; never commit `.env` or real credentials.
- Run with `APP_ENV=production`, `DEBUG=false`, secure CORS/allowed hosts, and HTTPS termination in front if exposed beyond localhost/trusted LAN (configure reverse proxy/TLS as appropriate; `COOKIE_SECURE=true` when HTTPS).
- Restrict DB/Redis network exposure. Use non-superuser runtime DB roles where possible.

## 10. Troubleshooting

- `docker compose logs -f backend db` for errors; `docker compose ps` shows per-service health (all four should read `healthy`).
- Health: `GET /health` (DB/Redis connectivity). Auth/rate limits and login lockout are enforced server-side.
- If Prophet/model runs are slow on first use, allow time for model fitting; forecast dispatch is backgrounded and status is visible via System Status / `/forecast/status`.
- **Forecasts come back labelled `Statistical Baseline` instead of `Prophet`:** Prophet could not initialize. `app/ml/prophet_model.py` catches that and falls back deliberately. Inside the image, `prophet==1.1.5` requires `numpy<2` (NumPy 2 removed `np.float_`) and `cmdstanpy==1.2.0` (later versions reject Prophet's trimmed bundled CmdStan as "missing makefile"); both are pinned in `../stefab-backend/requirements.txt`. The backend image build fails fast with `prophet stan backend OK` only when this is correct, so a green build means the Prophet path works. Verify at runtime with:
  ```powershell
  docker compose exec backend python -c "from app.ml.prophet_model import train_and_forecast_prophet; p=[{'ds':f'2025-{m:02d}-01','y':100+m*3} for m in range(1,13)]; print(train_and_forecast_prophet(p,3)[3])"
  ```
  Expected: `Prophet`.
- **Port already in use on the host:** change `FRONTEND_PORT`/`BACKEND_PORT`/`DB_PORT`/`REDIS_PORT` in `.env`; the compose file interpolates them. A local dev API on `8000` is why `BACKEND_PORT=8001` is used in some setups.
- **Backend reachable but `/api` calls fail through the browser:** confirm `VITE_API_URL=/api` was set when the frontend image was built (it is baked in at build time), then rebuild: `docker compose up -d --build frontend`.

## Guarded live database upgrade

`stefab-backend/scripts/upgrade_live_neon.ps1` (wrapper: `upgrade_live_neon.bat`)
runs the upgrade in the only order that is safe for a live database:

1. **Inspect** — reads the current Alembic revision and per-table row counts.
   Tables introduced later report `-1`, so a `003` database works fine.
2. **Back up** — `pg_dump -Fc` into `backups/stefab_live_<stamp>.dump`, checks the
   size, and writes a `.sha256` next to it.
3. **Rehearse** — starts a throwaway `postgres:16-alpine` container on a free
   host port, restores the backup into it, runs `alembic upgrade head`, and
   asserts the revision reached head with every pre-existing row count unchanged.
   Any failure aborts before the live database is touched.
4. **Confirm** — requires the exact text `UPGRADE LIVE <database-name>`
   (interactive prompt, or `-ConfirmToken` for scripted runs).
5. **Upgrade live** — `alembic upgrade head` against the live URL, then verifies
   the revision and re-checks row counts.

The URL is never printed (the password is masked). Prefer the environment
variable so it stays out of shell history:

```powershell
$env:STEFAB_LIVE_DATABASE_URL = "postgresql://owner:***@host/db?sslmode=require"
cd stefab-backend
.\scripts\upgrade_live_neon.ps1 -RehearsalOnly      # backup + rehearsal, live untouched
.\scripts\upgrade_live_neon.ps1                     # prompts for UPGRADE LIVE <db>
```

Host `psql`/`pg_dump` are optional: when they are missing the script uses the
`postgres:16-alpine` image through Docker (loopback URLs are routed via
`host.docker.internal`).

### Rollback behaviour

`alembic downgrade` now works down to `003_role_based_operations`. Company-wide
audit rows (ADMIN login, branch administration) have no branch and cannot exist
in the pre-`006` schema, so `006`'s downgrade parks them in
`audit_logs_company_wide_archive` (nothing is deleted) and `006`'s upgrade moves
them back and drops the archive. Rolling below `004` drops the archive together
with branch scoping, because those rows are meaningless without branches.

A restore from the pre-upgrade dump remains the supported rollback for live; the
downgrade path exists so a rollback is possible without one.

### Running the app against an external database (Neon)

`docker-compose.yml` defaults the backend to the bundled `db` service. To run the
same stack against an external PostgreSQL (Neon), add to `stefab-planning/.env`:

```
APP_DATABASE_URL=postgresql://user:password@host/dbname?sslmode=require
```

then `docker compose up -d backend`. The value is used for both `DATABASE_URL`
and `MIGRATION_DATABASE_URL`; leave it unset to keep the local database.

Note: Neon runs PostgreSQL 18, so `upgrade_live_neon.ps1` uses `postgres:18-alpine`
as its client/rehearsal image. A client older than the server major version
refuses to dump (`aborting because of server version mismatch`).
## 11. Staging and production

One compose file, two environments. They differ only in `.env` and the compose
project name, so a rehearsal exercises the exact artifact that goes live.

**Staging (rehearsal) — restores real data, serves no employees**

1. Same repository checkout, separate `.env`: `POSTGRES_DB=stefab_staging`,
   `DB_VOLUME_NAME=stefab_db_data_staging`, `FRONTEND_PORT=8081`,
   `BACKEND_PORT=8001`, `APP_ENV=production`.
2. `docker compose -p stefab-staging up -d --build --wait`
3. Restore the latest production dump into the staging database, then
   `docker compose -p stefab-staging run --rm migrate`.
4. Run the acceptance list in section 12 against `http://127.0.0.1:8081`.

**Production — the live host**

1. Tag the commit that passed staging (for example `deploy-20261202`).
2. Images are built from that checkout on the host itself, so the running code
   always matches a commit; nothing is pulled from an untagged `latest`.
3. Back up first (`backup_local.ps1`), then `docker compose up -d --build --wait`,
   then `docker compose run --rm migrate`, then confirm `/api/ready` is 200.
4. Rollback is `git checkout <previous tag>` followed by the same
   `up -d --build`. The database is rolled back only through Alembic or a
   verified dump restore (section 5). Never roll the image back past a migration
   that dropped a column the older image still reads.

## 12. Handover acceptance test

Run this on the real host, in this order, and record the actual output. Do not
tick a box because a similar step passed earlier on another machine.

| # | Check | Expected |
|---|-------|----------|
| 1 | Cold boot with nobody signed in, wait 5 minutes | The public URL serves the login page — this is the proof the boot strategy in section 7 works |
| 2 | `https://<hostname>/` | Login page over a valid certificate, no browser warning |
| 3 | `https://<hostname>/api/ready` | 200 with `database_connected: true` |
| 4 | Sign in as each role | Name-at-login prompt works; ADMIN sees all branches, a PM sees only its own |
| 5 | Import a real spreadsheet | Upload of a multi-megabyte file succeeds and appears in history |
| 6 | Trigger a forecast | Job reaches success and the dashboard shows the new MAPE |
| 7 | `docker compose ps` | `db`, `redis`, `backend`, `frontend`, `tunnel` all healthy/running |
| 8 | Stop `db`, wait 60 s, start it again | `/health` reports `degraded` while down, `/ready` returns 503, both recover without a redeploy |
| 9 | `backup_local.ps1` then `restore_drill.ps1` | `RESTORE_DRILL=PASS` |
| 10 | Restore that dump into staging | Row counts match production |
| 11 | Reboot again | Same result as 1 |

## 13. Known gaps carried into production

Stated explicitly so nobody assumes these were solved by code:

- **Windows unattended boot** depends on the section 7 decision. Compose cannot
  start Docker Desktop before a user signs in.
- **Named tunnel, DNS record, Cloudflare Access and the certificate** can only be
  verified on Stefab's Cloudflare account and domain. `scripts/tunnel-up.ps1`
  starts the connector and fails loudly on a bad token, but the hostname itself
  must be proven from an outside network.
- **Least-privilege database roles** are supported (`DB_REQUIRE_NON_SUPERUSER`,
  `MIGRATION_DATABASE_URL`, `stefab-backend/scripts/bootstrap_db.sql`) but the
  bundled compose stack still runs a single role. Splitting `stefab_owner`
  (migrations) from `stefab_app` (runtime) is the recommended first change once
  the host exists.
- **Off-site backup copies** are an organisational step. `backup_local.ps1`
  writes to the host, or to a mounted network path via `-BackupDir`, only.
