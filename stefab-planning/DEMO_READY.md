# DEMO_READY — Stefab Planning, presentation build

**Status: ready for tomorrow's presentation, on this laptop, through a temporary tunnel.**
Generated 2026-11-15. Neon was **not** written to and stays at revision `009` as the backup copy.

---

## 0. Easiest start (no typing)

Double-click **START-DEMO.bat** in this folder (stefab-planning). It launches Docker Desktop
if it is closed, waits for the engine, starts everything and prints the public link.
Leave the window open; press any key to close it.

## 1. The link

> **Quick tunnels are ephemeral.** Cloudflare can revoke a `*.trycloudflare.com` hostname at
> any time; when that happens the containers stay healthy but the public URL stops resolving
> (tunnel log: `Unauthorized: Tunnel not found`). Fix: re-run `start-demo.ps1` — it creates a
> fresh tunnel and rewrites `PUBLIC_URL`. The link below is the current one.

**Public URL:** https://task-memories-compilation-chester.trycloudflare.com

Refresh / rotate it (a tunnel restart always changes the URL):

```powershell
cd C:\Users\Dell\OneDrive\Desktop\ML-project\stefab-planning
powershell -ExecutionPolicy Bypass -File .\start-demo.ps1
```

`start-demo.ps1` starts Docker, the stack and the tunnel, then reads the new URL from the
tunnel log, writes it into `.env` (`PUBLIC_URL` + `CORS_ORIGINS`) and restarts the backend.

If the stack is already running and only the URL changed:

```powershell
.\scripts\set_public_url.bat -FromTunnel          # read the live URL from the tunnel
.\scripts\set_public_url.bat -Url https://...    # or set it explicitly
```

Local fallback (no internet needed): **http://localhost:8080**

## 2. Which database the app is using right now

**The local PostgreSQL copy — not Neon.**

| Item | Value |
|---|---|
| Container | `stefab-planning-db-1`, PostgreSQL **18.7** (matches Neon's major version) |
| Volume | `stefab_db_data_pg18` |
| Data | restored from the verified Neon backup `stefab_live_20261114_212750.dump`, then migrated `003 → 009` |
| Schema revision | `009_forecast_jobs (head)` |
| Neon | untouched, still `009`, kept as the off-laptop backup |

The previous empty `postgres:16` volume still exists as `stefab_db_data` and was not deleted.

## 3. Accounts

**Credentials file: `C:\Users\Dell\OneDrive\Desktop\ML-project\DEMO_ACCOUNTS.local.md`** (git-ignored; also `.demo-accounts.json`).

**Password for every account: `StefabDemo!2026`** (typed once, no copy/paste). The admin account stays `admin@stefab.in`.

> The login page used to carry "Demo Credentials (click to fill)" buttons that inserted the
> OLD passwords (`<set-in-local-env>`), which is why a click produced "Invalid email or
> password". That block is removed — it both injected stale passwords and shipped
> credentials in the public bundle.

| Account | Role | Branch | Purpose in the demo |
|---|---|---|---|
| admin@stefab.in | admin | all | company-wide view, 789 orders |
| pm.delhi@stefab.in | production_manager | DEL | has all the data |
| pm.mumbai@stefab.in | production_manager | MUM | clean empty state |
| pm.pune@stefab.in | production_manager | PUN | clean empty state |
| production@stefab.in | production_manager | DEL | pre-existing account, password reset |
| procurement@stefab.in | **procurement** | DEL | pre-existing role — left unchanged |
| sales@stefab.in | **sales** | DEL | pre-existing role — left unchanged |

> The rule was "ADMIN and PRODUCTION_MANAGER only". Two other roles already existed in the
> database: **procurement** and **sales**. Nothing about them was changed — reported only.

## 4. Data — which of 789 / 777 is right

**789 is correct.** It is the row count of `orders`, and it is what the dashboard reports
(sum of `quantity` = 4,407 units).

| Measure | Value | Note |
|---|---|---|
| `orders` rows | **789** | what the app counts |
| Orders on branch DEL | 789 | all existing orders are DEL (not reassigned) |
| Orders on MUM / PUN | 0 / 0 | clean empty state, by design |
| Status split | delivered 687 + confirmed 102 | 687 ≠ 777, so not the source |
| Distinct (date, machine, region, segment, qty) | 753 | there are 36 exact duplicate rows on those fields — untouched |
| Orders in last 24 months | 700 | 700 ≠ 777 |
| Date range | 2024-09-01 → 2026-08-24 | no future-dated rows |

No combination in this database produces 777; **789** is the true count. Nothing was
reassigned or invented.

## 5. Pass / fail

| # | Check | Result | Evidence |
|---|---|---|---|
| 0 | Snapshot before changes | PASS | tag `demo-pre-overnight`; dump `backups/shareable/local_pre_demo_20261115_160517.dump` |
| 0 | Snapshot of the working demo | PASS | tags `demo-snapshot-1`, `demo-snapshot-2`; dump `backups/shareable/local_verified_*.dump` |
| 1 | SECRET_KEY rotated to 64 random chars | PASS | login 200 for all 7 accounts after restart |
| 2 | Accounts + 3 branch PMs created | PASS | `users`: 7 rows, PMs on DEL/MUM/PUN; all 7 log in through the public URL (200) |
| 2b | Login page no longer injects stale passwords | PASS | quick-fill block removed, bundle rebuilt; real form login as admin verified in the browser (dashboard rendered, token stored) |
| 3 | ADMIN sees company-wide | PASS | `totalOrders=789` |
| 3 | PM Delhi sees own branch | PASS | `totalOrders=789` |
| 3 | PM Mumbai / Pune see own branch | PASS | `totalOrders=0` each |
| 3 | Cross-branch request by PM | PASS | `HTTP 403` (`?branch_id=2` as MUM/PUN) |
| 3 | PM calls admin-only endpoint | PASS | `403` on `/system/status` and `POST /auth/users` |
| 4 | Per-table counts | PASS | orders 789, users 7, branches 3, machines 10, components 8, inventory_levels 31, component_stock 9, forecast_results 64, audit_logs 14, bom_items 40 |
| 4 | Mumbai / Pune views clean | PASS | 5 regions × 0 orders / 0 units / ₹0 — no error |
| 5 | Single public-URL setting + script | PASS | `PUBLIC_URL` in `.env`, `scripts/set_public_url.ps1 -FromTunnel` verified |
| 5 | Same-origin (CORS can't block the page) | PASS | SPA calls `/api` on its own host; `CORS_ORIGINS` mirrors `PUBLIC_URL` |
| 6 | DebugPanel removed | PASS | file deleted (it was imported nowhere) |
| 6 | /docs, /redoc, /openapi.json off | PASS | `404` locally and through the public URL |
| 6 | No secrets in the frontend bundle | PASS | grep of `/usr/share/nginx/html` for `SECRET_KEY`, `postgresql://`, `neondb_owner`, `StefabAdmin!`, `Stf-` → no matches |
| 7 | Real client IP behind the tunnel | PASS | nginx `map` passes the visitor IP; audit rows show `9.9.9.9` and `8.8.8.8` separately |
| 7 | Two clients do not share a bucket | PASS | `9.9.9.9` → 401s then 429; `8.8.8.8` → 401 (its own bucket) |
| 8 | SQL-injection probes | PASS | `/orders`, `/machines?search=`, `/orders/regional` → 200/422, no stack trace or driver error |
| 8 | Expired token | PASS | 401 |
| 8 | Tampered token | PASS | 401 |
| 8 | Login lockout | PASS | repeated failures → `429` per email, audited |
| 8 | Logs contain no passwords/tokens | PASS | 0 matches in backend logs for `password=`, `Bearer `, `access_token`, `refresh_token` |
| 9 | "94.2% acc" / "Prophet" claims | PASS | Sidebar + AI Insights labels de-hardcoded; `/forecast/comparison` now computed from `forecast_results` |
| 9 | Forecast run on real data | PASS | 10/10 machines current; real MAPE: Random Forest **16.85%**, Prophet **46.45%** |
| 9 | Cache warmed | PASS | `/dashboard/summary`, `/production/recommendations`, `/inventory/components`, `/orders/regional`, `/forecast/summary` all 200 after warm-up |
| 10 | Daily backup + 30-day retention | PASS | `stefab-backups\stefab_local_20261115_162507.dump`, 130,001 bytes, SHA256 `2676A612…`; task **Stefab Daily Backup** 02:00 |
| 10 | Restore drill | PASS | scratch DB identical: `orders=789, users=7, forecast_results=64, inventory_levels=31, branches=3` |
| 11 | Restart policies | PASS | all containers incl. tunnel: `unless-stopped` |
| 11 | start/stop scripts | PASS | `start-demo.ps1` run end-to-end → new URL, healthy, public health OK |
| 14 | Health watchdog | PASS | task **Stefab Health Watchdog** every 5 min; `health.log` shows `OK status=healthy` |

### Not done / not verifiable tonight

| Item | Why |
|---|---|
| 12 IMPORT TEST | no real Stefab order file was placed in the project folder; skipped rather than guess the column mapping |
| 13 LOAD TEST (50 users) | the app rate-limits 60 req/min **per client IP**; a 50-user test from one IP would measure 429s, not capacity — it needs 50 real source IPs |
| 11 Reboot test | requires actually restarting Windows; restart policies are confirmed, but Docker Desktop's "start at login" setting and the changed tunnel URL must be handled by running `start-demo.ps1` after the reboot |

## 6. Known limitations (say these out loud if asked)

1. **The link lives on this laptop.** Sleep or disconnect → the link dies.
2. **The URL changes whenever the tunnel restarts.** Run `start-demo.ps1` and share the new link.
3. **Neon is not used tonight.** It holds the same data and schema, untouched, as the backup.
4. **Mumbai and Pune have no orders.** Real: all 789 orders are Delhi, so their dashboards are empty. *Regional Analytics* still lists the 5 sales regions with zeros (regions are not branches).
5. **PROCUREMENT and SALES roles exist** (pre-existing). Not modified, no demo accounts in the file.
6. **Forecast accuracy is honest and low** for some machines (Prophet 46% MAPE, Random Forest 17%). Nothing claims 94.2% any more.
7. **36 exact duplicate order rows** exist (789 rows vs 753 distinct combinations). Not cleaned — that would rewrite real data.
8. **No host allow-list.** `ALLOWED_HOSTS` is passed by compose but not enforced; enforcing it tonight could lock the demo out if the URL changed.
9. **Secrets** live in `stefab-planning/.env` — never commit or paste it.

## 7. DEMO_DAY_RUNBOOK (one page)

### 20 minutes before the presentation
```powershell
cd C:\Users\Dell\OneDrive\Desktop\ML-project\stefab-planning
powershell -ExecutionPolicy Bypass -File .\start-demo.ps1
```
That prints the public link. Open it on your phone (mobile data, not office Wi-Fi) and log in
as `admin@stefab.in` to prove it works from outside.

Then, in this order:
1. `http://localhost:8080` → log in as **admin@stefab.in** → Dashboard shows **789 orders / 4,407 units**.
2. Demand Forecast → 5-month forecast per machine with its real MAPE.
3. Production Planning / Inventory → real recommendations for Delhi.
4. Log out → log in as **pm.mumbai@stefab.in** → Dashboard empty (branch isolation), Reports zero rows.
5. Log back in as admin for the rest of the demo.

### If something breaks
| Symptom | Fix |
|---|---|
| Page won't load, `localhost:8080` fine | tunnel died: `docker rm -f stefab-tunnel`, re-run `start-demo.ps1` (URL changes → reshare) |
| Nothing responds at all | Docker Desktop stopped: open it, wait for "Engine running", re-run `start-demo.ps1` |
| Backend unhealthy | `docker compose logs --tail 50 backend`, then `docker compose restart backend` |
| "Invalid email or password" | type the password `StefabDemo!2026` (all accounts). Username field is your name, and it is **required** — fill all three fields |
| Login fails for one account | wrong password → use `DEMO_ACCOUNTS.local.md`; if locked (429), wait 15 min or run the SQL below |
| Data looks wrong/empty | `docker exec stefab-planning-db-1 psql -U stefab_app -d stefab -c "select count(*) from orders;"` → must be **789** |
| Everything is on fire | present from the local link `http://localhost:8080` |

Unlock a locked account (5 failures = 15 minute lock):
```powershell
docker exec stefab-planning-db-1 psql -U stefab_app -d stefab -c "DELETE FROM login_attempts;"
```

### Rollback in under 5 minutes
```powershell
cd C:\Users\Dell\OneDrive\Desktop\ML-project
# 1. code back to the snapshot taken before tonight's changes
git checkout demo-pre-overnight          # or: git reset --hard demo-pre-overnight
# 2. rebuild containers on that code
cd stefab-planning && docker compose up -d --build
# 3. data back to the verified copy
docker cp "C:\Users\Dell\OneDrive\Desktop\ML-project\backups\shareable\local_verified_<stamp>.dump" "stefab-planning-db-1:/tmp/rollback.dump"
docker exec stefab-planning-db-1 psql -U stefab_app -d postgres -c "DROP DATABASE IF EXISTS stefab;"
docker exec stefab-planning-db-1 psql -U stefab_app -d postgres -c "CREATE DATABASE stefab;"
docker exec stefab-planning-db-1 pg_restore -U stefab_app -d stefab --no-owner --no-privileges /tmp/rollback.dump
docker compose restart backend
```
Snapshots: git tags `demo-pre-overnight`, `demo-snapshot-1`, `demo-snapshot-2`; dumps in
`backups\shareable\` and the newest in `C:\Users\Dell\stefab-backups\`.

### Windows power settings to change tonight
Settings → System → Power & battery → Screen and sleep:
- **Plugged in: put my device to sleep → Never**
- **Plugged in: turn off my screen → 15 minutes is fine**

Or in an admin PowerShell:
```powershell
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
powercfg /change monitor-timeout-ac 15
```
Also Docker Desktop → Settings → General → **Start Docker Desktop when you sign in** (needs
the Windows user to log in automatically after a reboot for the stack to come back by itself).

## 8. After the presentation (deliberately not done tonight)

- Rent the server (Ubuntu 22/24, 2 GB), domain and TLS certificate → removes the laptop and URL-change limitations.
- External monitoring / error tracking (Sentry, uptime checks) and retention policies.
- Week-1 watch routine and monthly backup-restore / credential-rotation jobs.
- Formal user handover: per-role training and a printed guide.
- Import test with a real Stefab Excel file, and a load test with genuinely distributed clients.
- Delete `DEMO_ACCOUNTS.local.md` and `.demo-accounts.json` after the demo, or rotate the passwords.
