import os
import sys
from pathlib import Path

import pytest

# Ensure backend package is importable when running from repo root
BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

os.environ.setdefault("APP_ENV", "development")
os.environ.setdefault("DB_SSLMODE", "disable")
os.environ.setdefault("LOGIN_RATE_LIMIT", "1000/minute")


@pytest.fixture(scope="session")
def base_url():
    return os.environ.get("TEST_BASE_URL", "http://127.0.0.1:8013").rstrip("/")


@pytest.fixture(scope="session")
def admin_creds():
    return {
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@stefab.in"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "TestAdmin!2026"),
    }


@pytest.fixture(scope="session")
def pm_creds():
    return {
        "email": os.environ.get("TEST_PM_EMAIL", "production@stefab.in"),
        "password": os.environ.get("TEST_PM_PASSWORD", "TestProd!2026"),
    }
