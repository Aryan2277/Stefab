import asyncio
import sys

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from loguru import logger
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.config import settings
from app.database import database_host, engine, verify_runtime_role, wait_for_database
from app.middleware.logging_middleware import StructuredLoggingMiddleware
from app.middleware.security_middleware import (
    RequestBodyLimitMiddleware,
    SecurityHeadersMiddleware,
)
from app.utils.log_redaction import redact_text
from app.utils.security_config import validate_security_settings
from app.routers import (
    auth_router,
    branches_router,
    forecast_router,
    inventory_router,
    machines_router,
    orders_router,
    history_router,
    system_router,
    upload_router,
)
from app.routers.dashboard import router as dashboard_router

# Configure Loguru output. A single redacting sink means an accidental
# credential in a log message is still masked before it reaches stdout.
logger.remove()
logger.add(
    lambda message: sys.stdout.write(redact_text(message)),
    colorize=False,
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
)

# Setup SlowAPI Limiter
limiter = Limiter(key_func=get_remote_address, default_limits=[f"{settings.RATE_LIMIT_PER_MINUTE}/minute"])

# Interactive docs and the raw schema are a development aid: they enumerate every
# endpoint and payload. A public demo deployment serves neither.
_DOCS_ENABLED = settings.APP_ENV.strip().lower() not in ("production", "prod")

app = FastAPI(
    title="Stefab Smart Demand & Production Planning API",
    description="Production-grade REST API and Machine Learning service for Stefab industrial laundry equipment demand planning, inventory optimization, and BOM requirements.",
    version="2.0.0",
    docs_url="/docs" if _DOCS_ENABLED else None,
    redoc_url="/redoc" if _DOCS_ENABLED else None,
    openapi_url="/openapi.json" if _DOCS_ENABLED else None,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request, exc: RequestValidationError):
    """Return validation details without echoing submitted secrets.

    Pydantic includes the offending input value by default, which would reflect
    a rejected password back in the 422 body.
    """
    errors = []
    for error in exc.errors():
        item = dict(error)
        item.pop("ctx", None)
        if any(str(part).lower() in ("password", "refresh_token", "token") for part in error.get("loc", ())):
            item.pop("input", None)
        errors.append(item)
    return JSONResponse(status_code=422, content={"detail": errors})

# 1. Structured Logging Middleware
app.add_middleware(StructuredLoggingMiddleware)

# 2. Security headers + body size limits
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestBodyLimitMiddleware)

# 3. CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Host-header allowlist. Only active when an operator configures it; loopback
# names are always permitted so container healthchecks never fail on it.
_INTRINSIC_ALLOWED_HOSTS = ("localhost", "127.0.0.1", "[::1]", "testserver")


def _trusted_hosts() -> list:
    configured = [
        str(host).strip() for host in (settings.ALLOWED_HOSTS or []) if str(host).strip()
    ]
    if not configured or "*" in configured:
        return []
    for host in _INTRINSIC_ALLOWED_HOSTS:
        if host not in configured:
            configured.append(host)
    return configured


if _trusted_hosts():
    # Added last so it is the outermost middleware: a request carrying a foreign
    # Host header is rejected before it reaches routing or the database.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=_trusted_hosts())

# 3. Register API Routers
app.include_router(auth_router)
app.include_router(branches_router)
app.include_router(machines_router)
app.include_router(orders_router)
app.include_router(inventory_router)
app.include_router(forecast_router)
app.include_router(upload_router)
app.include_router(system_router)
app.include_router(history_router)
app.include_router(dashboard_router)


@app.on_event("startup")
async def on_startup():
    validate_security_settings()

    # Wait for PostgreSQL (up to DB_STARTUP_MAX_WAIT_SECONDS, 60s by default)
    # instead of crashing on a slow container/host boot.
    await asyncio.to_thread(wait_for_database)

    from app.services.cache_service import invalidate_all_cache

    invalidate_all_cache()
    await asyncio.to_thread(verify_runtime_role)

    logger.info(f"Stefab Smart Planning API v2.0.0 initialized in [{settings.APP_ENV}] mode.")
    logger.info(f"Database: {database_host()}")
    logger.info(
        "Migrations must be applied with 'alembic upgrade head' using "
        "MIGRATION_DATABASE_URL (owner role)."
    )


@app.on_event("shutdown")
async def on_shutdown():
    engine.dispose()


@app.get("/")
def root():
    return {
        "system": "Stefab Smart Demand & Production Planning API",
        "version": "2.0.0",
        "status": "online",
        "health_check": "/health",
    }
