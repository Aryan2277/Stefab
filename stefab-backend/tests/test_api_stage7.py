import json
import urllib.error
import urllib.parse
import urllib.request

import pytest


def _req(base_url, method, path, data=None, token=None, params=None):
    url = base_url + path
    if params:
        url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode() or "null"
            return resp.status, json.loads(raw)
    except urllib.error.HTTPError as e:
        raw = e.read().decode() or "null"
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, raw


def _login(base_url, email, password):
    status, data = _req(base_url, "POST", "/auth/login", {"email": email, "password": password})
    assert status == 200, (status, data)
    assert data.get("access_token")
    return data


def test_health(base_url):
    status, data = _req(base_url, "GET", "/health")
    assert status == 200
    assert data.get("status") == "healthy"
    assert data.get("database_connected") is True


def test_auth_login_me_and_roles(base_url, admin_creds, pm_creds):
    admin = _login(base_url, admin_creds["email"], admin_creds["password"])
    assert str(admin["role"]).upper() == "ADMIN"
    s, me = _req(base_url, "GET", "/auth/me", token=admin["access_token"])
    assert s == 200
    assert me["email"] == admin_creds["email"]
    assert str(me["role"]).upper() == "ADMIN"

    pm = _login(base_url, pm_creds["email"], pm_creds["password"])
    assert str(pm["role"]).upper() == "PRODUCTION_MANAGER"
    s, pme = _req(base_url, "GET", "/auth/me", token=pm["access_token"])
    assert s == 200
    assert str(pme["role"]).upper() == "PRODUCTION_MANAGER"


def test_invalid_login_rejected(base_url, admin_creds):
    status, _ = _req(base_url, "POST", "/auth/login", {"email": admin_creds["email"], "password": "WrongPassword!123"})
    assert status in (401, 429)


def test_dashboard_summary_filters_and_comparison(base_url, admin_creds):
    token = _login(base_url, admin_creds["email"], admin_creds["password"])["access_token"]
    s, data = _req(base_url, "GET", "/dashboard/summary", token=token)
    assert s == 200
    for key in ("filters", "comparison", "kpiData", "categoryData", "productionHealth", "chartData"):
        assert key in data
    assert data["filters"]["startDate"] is None and data["filters"]["endDate"] is None

    s2, filtered = _req(base_url, "GET", "/dashboard/summary", token=token, params={"start_date": "2024-01-01", "end_date": "2024-12-31"})
    assert s2 == 200
    assert filtered["filters"]["startDate"] == "2024-01-01"
    assert filtered["filters"]["endDate"] == "2024-12-31"
    assert filtered.get("comparison") is not None
    comp = filtered["comparison"]
    assert comp["period"]["start"] == "2024-01-01"
    assert comp["period"]["end"] == "2024-12-31"
    assert "previousPeriod" in comp and "changePct" in comp


def test_dashboard_report_parity(base_url, admin_creds):
    token = _login(base_url, admin_creds["email"], admin_creds["password"])["access_token"]
    params = {"start_date": "2024-01-01", "end_date": "2024-12-31"}
    s1, dash = _req(base_url, "GET", "/dashboard/summary", token=token, params=params)
    s2, rep = _req(base_url, "GET", "/dashboard/report-summary", token=token, params=params)
    assert s1 == 200 and s2 == 200
    assert dash["kpiData"] == rep["kpiData"]
    assert dash["chartData"] == rep["chartData"]
    assert dash["categoryData"] == rep["categoryData"]
    assert dash["filters"] == rep["filters"]
    assert dash["comparison"] == rep["comparison"]


def test_system_status_admin_only_and_metrics(base_url, admin_creds, pm_creds):
    admin_token = _login(base_url, admin_creds["email"], admin_creds["password"])["access_token"]
    s, data = _req(base_url, "GET", "/system/status", token=admin_token)
    assert s == 200
    for key in (
        "api_status", "database_status", "app_version", "uptime_seconds",
        "db_size_bytes", "db_size_display", "last_backup_status",
        "api_error_count_last_24h", "failed_forecast_count",
        "active_users_last_15m", "active_users_last_1h",
        "total_orders_in_db", "total_machines_configured",
    ):
        assert key in data, key
    assert data["database_status"] == "CONNECTED"
    assert data["last_backup_status"]  # not fabricated empty

    pm_token = _login(base_url, pm_creds["email"], pm_creds["password"])["access_token"]
    s2, _ = _req(base_url, "GET", "/system/status", token=pm_token)
    assert s2 == 403


def test_forecast_status_endpoint(base_url, admin_creds):
    token = _login(base_url, admin_creds["email"], admin_creds["password"])["access_token"]
    s, data = _req(base_url, "GET", "/forecast/status", token=token)
    assert s == 200
    assert "data_version" in data
    assert "stale" in data
    assert "machines_total" in data
