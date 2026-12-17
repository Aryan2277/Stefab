# Stefab Smart Demand & Production Planning System — Production Backend API

Enterprise-grade FastAPI + SQLAlchemy service for **Stefab India**, designed to run
entirely on Stefab's own machines with a **local PostgreSQL 16** database, while
remaining compatible with the Neon demo by changing only `DATABASE_URL`.

---

## Architecture

```
React + Tailwind UI (stefab-planning)
  - JWT bearer tokens, role-based access, display name from login
  - API base URL defaults to same-origin /api (VITE_API_URL overrides)
        │
        ▼
FastAPI application (stefab-backend)
  - SlowAPI rate limiting, structured logging, error persistence
  - PostgreSQL advisory locks around forecast computation
  - Background forecast runs tracked in forecast_runs
        │
        ├── Redis (optional) or versioned in-memory cache
        │
        └── PostgreSQL 16
              stefab_app  → runtime DML only (no DDL)
              stefab_owner→ schema owner, used only by Alembic
```

- **Alembic is the only way the schema is created or changed.** There is no
  `create_all()` anywhere in the application or seed script.
- All timestamps are stored as `TIMESTAMP WITH TIME ZONE` in **UTC** and returned
  as ISO-8601 UTC. The UI renders them with the browser's locale (IST on Stefab
  machines).
- Every data import or manual data edit bumps a single-row `data_version`
  counter **in the same transaction**, and cache keys embed that version.

---

## Prerequisites

- Python 3.10+ (the bundled venv uses Python 3.14)
- PostgreSQL **16** (local service, Docker, or Neon for the demo)
- Optional: Redis 6+ for shared caching (the API falls back to a versioned
  in-memory cache automatically)

---

## 1. Provision the database and roles

Run once as a PostgreSQL superuser:

```bash
psql -U postgres \
  -v owner_password='choose-a-strong-owner-password' \
  -v app_password='choose-a-strong-app-password' \
  -v db_name='stefab_planning' \
  -f scripts/bootstrap_db.sql
```

This creates:

| Role | Purpose | Privileges |
|---|---|---|
| `stefab_owner` | Owns the database and all objects | DDL, used **only** by `alembic` |
| `stefab_app` | API runtime connections | `SELECT/INSERT/UPDATE/DELETE` only; cannot create or alter tables |

It also sets default privileges so tables created by future migrations are
usable by the runtime role. The API logs a warning if it is ever started as a
PostgreSQL superuser; set `DB_REQUIRE_NON_SUPERUSER=true` in production to make
that a startup failure.

---

## 2. Configure environment

```bash
cp .env.example .env
```

Minimum local production values:

```dotenv
DATABASE_URL=postgresql://stefab_app:APP_PASSWORD@localhost:5432/stefab_planning
MIGRATION_DATABASE_URL=postgresql://stefab_owner:OWNER_PASSWORD@localhost:5432/stefab_planning
DB_SSLMODE=
SECRET_KEY=<random 64-character secret>
SEED_ADMIN_PASSWORD=<initial admin password>
SEED_PRODUCTION_MANAGER_PASSWORD=<initial production manager password>
```

**Neon demo:** replace `DATABASE_URL` with the Neon connection string and run
`alembic upgrade head` once. Leave `DB_SSLMODE` blank — the `sslmode=require`
already present in the Neon URL is preserved. No code changes are required.
`MIGRATION_DATABASE_URL` can be omitted for the demo, in which case Alembic falls
back to `DATABASE_URL`.

All database, pool, import and forecast settings are environment variables; see
the reference table below.

---

## 3. Install dependencies

```bash
python -m venv venv
# Windows
venv\Scripts\activate
# Linux / macOS
source venv/bin/activate

pip install -r requirements.txt
```

---

## 4. Apply migrations (required)

```bash
alembic upgrade head
alembic check
```

`alembic upgrade head` on an empty PostgreSQL 16 creates every table, index,
unique constraint, check constraint and foreign key. `alembic check` verifies
that model metadata and migrations are in sync (no drift).

- Migrations connect with `MIGRATION_DATABASE_URL` (the owner role).
- The API connects with `DATABASE_URL` (the least-privileged `stefab_app` role).
- Never edit the schema by hand and never run `create_all()`.

---

## 5. Seed reference data

```bash
python scripts/seed.py
```

Creates **reference data only**:

- `ADMIN` and `PRODUCTION_MANAGER` users (passwords read from `SEED_*` env vars,
  bcrypt-hashed)
- categories, regions, customer segments
- machine models, components, BOM links
- the single-row `data_version` counter

Operational sample data is opt-in:

```bash
python scripts/seed.py --demo-data
```

`--demo-data` adds component stock, inventory snapshots and 24 months of demo
orders. **Never use `--demo-data` in production.**

The seed is idempotent: re-running it leaves existing users, passwords,
catalogue rows and demo data untouched. It refuses to run unless Alembic is at
`head`.

---

## 6. Run the API

Development:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Production (example, 4 workers):

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4 --proxy-headers
```

On startup the API waits and retries for PostgreSQL for
`DB_STARTUP_MAX_WAIT_SECONDS` (default **60** seconds) instead of crashing when
the database is still booting. Health: `GET /health`.

### Frontend API URL

The React app defaults to the relative `/api` prefix:

- **Development:** `vite.config.js` proxies `/api` to `http://localhost:8000`.
- **Production:** put a reverse proxy in front of the static build, e.g. nginx:

```nginx
location /api/ {
    proxy_pass http://127.0.0.1:8000/;   # trailing slash strips /api
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

Alternatively build with `VITE_API_URL=http://host:8000` and allow that origin in
`CORS_ORIGINS`.

---

## Default accounts

| Role | Email | Password |
|---|---|---|
| Admin | `admin@stefab.in` | `SEED_ADMIN_PASSWORD` |
| Production Manager | `production@stefab.in` | `SEED_PRODUCTION_MANAGER_PASSWORD` |

Passwords are supplied through the environment and hashed with bcrypt. Existing
accounts and passwords are never overwritten by the seeder. The previous
procurement/sales demo accounts are not seeded by default; create additional
users through `POST /auth/users` as an admin.

---

## Environment variables

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | local `stefab_app` URL | Runtime PostgreSQL connection |
| `MIGRATION_DATABASE_URL` | unset → `DATABASE_URL` | Owner role used only by Alembic |
| `DB_SSLMODE` | unset | Optional SSL mode; a value already in `DATABASE_URL` wins |
| `DB_POOL_SIZE` | `10` | SQLAlchemy pool size |
| `DB_MAX_OVERFLOW` | `20` | Extra connections under load |
| `DB_POOL_TIMEOUT_SECONDS` | `30` | Wait for a pooled connection |
| `DB_POOL_RECYCLE_SECONDS` | `1800` | Recycle connections; works with `pool_pre_ping` |
| `DB_CONNECT_TIMEOUT_SECONDS` | `10` | TCP/login timeout |
| `DB_STARTUP_MAX_WAIT_SECONDS` | `60` | Startup database wait/retry window |
| `DB_STARTUP_RETRY_INTERVAL_SECONDS` | `2.0` | Retry interval |
| `DB_APPLICATION_NAME` | `stefab-planning-api` | Shown in `pg_stat_activity` |
| `DB_STATEMENT_TIMEOUT_MS` | `0` (off) | Optional server-side statement timeout |
| `DB_REQUIRE_NON_SUPERUSER` | `false` | Fail production startup on a superuser role |
| `REDIS_URL` | `redis://localhost:6379/0` | Optional cache |
| `FORECAST_CACHE_TTL_SECONDS` | `43200` | Forecast cache TTL |
| `CACHE_PREFIX` | `stefab:cache` | Cache namespace |
| `IMPORT_MAX_FILE_SIZE_MB` | `25` | Upload size limit |
| `IMPORT_MAX_ROWS` | `50000` | Upload row limit |
| `IMPORT_MAX_INVALID_RATIO` | `0.20` | Roll back when invalid rows exceed 20% |
| `FORECAST_LOCK_TIMEOUT_SECONDS` | `120` | Advisory-lock wait |
| `FORECAST_RECOMPUTE_ON_IMPORT` | `true` | Queue a background forecast run after orders import |
| `APP_TIMEZONE` | `Asia/Kolkata` | Business-day timezone |
| `CORS_ORIGINS` | localhost origins | Allowed frontend origins |
| `SEED_*` | see `.env.example` | Initial user credentials/names |

---

## Production behavior

### Database connections

- `pool_pre_ping=True`, `pool_recycle` and sensible pool limits are configured
  from the environment.
- No provider-specific parameters are hardcoded. `sslmode` is only applied when
  `DB_SSLMODE` is set, or when it is already part of `DATABASE_URL`.
- Startup retries for up to 60 seconds by default, then fails with a clear error.

### Data version and caches

- `data_version` is a one-row table (`id = 1`).
- Every successful import and every manual data edit (order creation, inventory
  update, machine creation) increments it inside the same transaction as the
  data write.
- Cache keys look like `stefab:cache:v<version>:forecast:machine:<id>:months:5`.
  A worker that sees a new version automatically misses old entries, so no
  stale dashboard/forecast payload can be served after an import.
- Committed imports delete application cache keys (SCAN + DELETE, never
  `FLUSHDB`, so a shared Redis instance is safe).

### Multi-worker forecasting

- Each machine's forecast computation is serialised with a PostgreSQL
  session-level advisory lock (`pg_try_advisory_lock`). Two API workers can
  never compute the same machine forecast at the same time.
- Results are persisted in `forecast_results` with the input `data_version` and
  the producing `run_id`.
- A background `forecast_runs` record tracks status, progress and errors.
  Imported orders automatically queue a recompute; manual retraining uses
  `POST /forecast/retrain`.

Inspect status:

```bash
GET /forecast/status
GET /forecast/runs/latest
GET /forecast/runs/{task_id}
GET /forecast/summary
```

`/forecast/status` reports the current data version, the latest run, how many
machines have current-version results, and whether anything is stale.

### Import safety

- Extension restricted to `.csv` / `.xlsx`.
- Maximum 25 MB and 50,000 rows (configurable).
- Every import is **one database transaction**: the `data_imports` audit row,
  all inserted rows, the audit log, the data-version bump and any queued
  forecast run commit together.
- More than 20% invalid rows rolls the whole batch back; a failed audit record is
  written separately afterwards.
- CSV responses neutralise spreadsheet formula injection: any text cell starting
  with `=`, `+`, `-` or `@` is prefixed with `'`.

### Timestamps

- Columns use `TIMESTAMP WITH TIME ZONE`; values are written in UTC.
- API responses carry an explicit `Z`/`+00:00` offset; the UI formats them with
  `toLocaleString('en-IN')`, which displays IST on Stefab machines.

---

## Operations

### Health and monitoring

```bash
curl http://localhost:8000/health
```

Admin-only: `GET /system/status`, `GET /system/errors`.

### Backups and restore

Backups prefer `MIGRATION_DATABASE_URL` (owner) so the dump contains every
object:

```bash
./scripts/backup.sh                 # Linux
scripts\backup.bat                  # Windows
./scripts/restore.sh backups/....sql
scripts\restore.bat backups\....sql
```

Backups are compressed custom-format dumps in `./backups/` with a 30-day
retention policy on Linux. Set `DATABASE_URL` or `MIGRATION_DATABASE_URL` in the
environment before running them; no credentials are hardcoded.

### Troubleshooting

| Symptom | Check |
|---|---|
| API exits with “Database did not become available” | Is PostgreSQL running? `pg_isready -h localhost -p 5432`; check `DB_STARTUP_MAX_WAIT_SECONDS` |
| `permission denied for schema public` | Run `scripts/bootstrap_db.sql`; the app must use `stefab_app`, not `stefab_owner` |
| `relation "data_version" does not exist` | Run `alembic upgrade head` with the owner URL |
| Seed refuses to run | Database is empty or migrations are behind; run `alembic upgrade head` |
| 503 from `/forecast/{id}` | Another worker holds that machine's forecast lock; retry after the run finishes |
| Forecasts marked stale | Wait for the import-triggered run, or `POST /forecast/retrain` |

---

## Verification performed for this release

- `alembic upgrade head` from a **completely empty PostgreSQL 16**: all 17 tables,
  13 foreign keys and 72 indexes created.
- `alembic check`: **No new upgrade operations detected** (no model/migration drift).
- Runtime role `stefab_app` confirmed non-superuser and unable to `CREATE TABLE`;
  all objects owned by `stefab_owner`.
- Empty/unsupported/oversized (27 MB) uploads rejected; 50,001-row upload
  rejected; >20% invalid import rolled back with no order rows saved.
- 40/40 end-to-end API checks passed: login, dashboard versioning, valid import,
  background forecast run (10/10 machines), persisted results, failed-import
  rollback, inventory import, UTC timestamps, advisory-lock exclusion and CSV
  injection neutralisation.
- Frontend production build succeeds.
