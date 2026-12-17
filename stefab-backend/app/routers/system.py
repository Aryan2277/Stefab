from datetime import timedelta
from math import ceil
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.database import check_db_connection, get_db
from app.models.audit import AuditLog, DataImport, ErrorLog
from app.models.forecast import ForecastResult
from app.models.machine import Machine
from app.models.order import Order
from app.models.system import ForecastJob, ForecastRun
from app.models.user import UserRole
from app.schemas.common import PaginatedResponse
from app.schemas.system import ErrorLogResponse, HealthResponse, SystemStatusResponse
from app.services.cache_service import is_redis_healthy
from app.utils.branch_scope import BranchScope, apply_scope, get_branch_scope
from app.utils.time import utcnow

router = APIRouter(tags=["System & Monitoring"])

APP_VERSION = "2.0.0"
_started_at = utcnow()


def _uptime_seconds() -> int:
    try:
        return max(0, int((utcnow() - _started_at).total_seconds()))
    except Exception:
        return 0


def _format_bytes(num: Optional[int]) -> Optional[str]:
    if num is None:
        return None
    size = float(num)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024.0 or unit == "TB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} {unit}"
        size /= 1024.0
    return None


@router.get("/health", response_model=HealthResponse)
def health_check():
    """
    Liveness probe: reports API, database and cache health without failing the
    process. Container healthchecks use /ready instead.
    """
    db_ok = check_db_connection()
    redis_ok = is_redis_healthy()
    status_str = "healthy" if db_ok else "degraded"

    return HealthResponse(
        status=status_str,
        api_version=APP_VERSION,
        database_connected=db_ok,
        redis_connected=redis_ok,
        timestamp=utcnow(),
    )


@router.get("/ready")
def readiness_check():
    """Readiness probe: 200 only when the API can actually serve requests.

    The database is mandatory (without it every business endpoint fails), so an
    unreachable database returns 503 and the container is taken out of rotation.
    Redis is optional by design - the app falls back to an in-process cache - so
    it is reported but does not make the service unready.
    """
    db_ok = check_db_connection()
    redis_ok = is_redis_healthy()
    ready = bool(db_ok)

    return JSONResponse(
        status_code=status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "status": "ready" if ready else "not_ready",
            "api_version": APP_VERSION,
            "database_connected": db_ok,
            "redis_connected": redis_ok,
            "timestamp": utcnow().isoformat(),
        },
    )


def _require_admin(scope: BranchScope):
    if (scope.user.role or "").lower() != UserRole.ADMIN.lower():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")


@router.get("/system/status", response_model=SystemStatusResponse)
def get_system_status_metrics(
    scope: BranchScope = Depends(get_branch_scope),
    db: Session = Depends(get_db),
):
    """
    Admin-facing system monitoring status overview.
    Counts are scoped when an ADMIN selects a branch filter; otherwise company-wide.
    """
    _require_admin(scope)
    db_ok = check_db_connection()
    redis_ok = is_redis_healthy()

    imports_q = apply_scope(db.query(DataImport), DataImport.branch_id, scope).filter(
        DataImport.status == "success"
    )
    last_import = imports_q.order_by(DataImport.imported_at.desc()).first()
    last_import_time = last_import.imported_at if last_import else None

    # Forecasts are company-wide.
    last_forecast = db.query(ForecastResult).order_by(ForecastResult.generated_at.desc()).first()
    last_train_time = last_forecast.generated_at if last_forecast else None

    avg_mape_res = db.query(func.avg(ForecastResult.mape_score)).scalar()
    current_mape = round(float(avg_mape_res), 2) if avg_mape_res is not None else 0.0
    accuracy_pct = round(max(0.0, 100.0 - current_mape), 1)

    cutoff_24h = utcnow() - timedelta(hours=24)
    error_count_24h = db.query(ErrorLog).filter(ErrorLog.timestamp >= cutoff_24h).count()

    cutoff_15m = utcnow() - timedelta(minutes=15)
    cutoff_1h = utcnow() - timedelta(hours=1)
    active_users_q = apply_scope(db.query(func.count(func.distinct(AuditLog.user_id))), AuditLog.branch_id, scope)
    active_users_15m = active_users_q.filter(AuditLog.timestamp >= cutoff_15m).scalar() or 0
    active_users_1h = (
        apply_scope(db.query(func.count(func.distinct(AuditLog.user_id))), AuditLog.branch_id, scope)
        .filter(AuditLog.timestamp >= cutoff_1h)
        .scalar()
        or 0
    )
    # Fallback to global count if branch-scoped audit activity is sparse (company-wide view).
    if active_users_1h == 0 and scope.branch_id is None:
        active_users_1h = (
            db.query(func.count(func.distinct(AuditLog.user_id)))
            .filter(AuditLog.timestamp >= cutoff_1h)
            .scalar()
            or 0
        )
    if active_users_15m == 0 and scope.branch_id is None:
        active_users_15m = (
            db.query(func.count(func.distinct(AuditLog.user_id)))
            .filter(AuditLog.timestamp >= cutoff_15m)
            .scalar()
            or 0
        )

    total_orders = apply_scope(db.query(Order), Order.branch_id, scope).count()
    total_machines = db.query(Machine).filter(Machine.is_active == True).count()  # noqa: E712

    # Failed forecast count (company-wide jobs)
    failed_forecast_count = 0
    try:
        failed_forecast_count = db.query(ForecastJob).filter(ForecastJob.status == "failed").count()
    except Exception:
        failed_forecast_count = db.query(ForecastRun).filter(ForecastRun.status == "failed").count()

    # Database size (best-effort; requires permission to current_database)
    db_size_bytes = None
    try:
        db_size_bytes = db.execute(text("SELECT pg_database_size(current_database())")).scalar()
        db_size_bytes = int(db_size_bytes) if db_size_bytes is not None else None
    except Exception:
        db.rollback()
        db_size_bytes = None

    # Last backup is not tracked in-DB by the app; report as unavailable rather than fabricated.
    last_backup_time = None
    last_backup_status = "Not recorded by application"

    return SystemStatusResponse(
        api_status="ONLINE",
        database_status="CONNECTED" if db_ok else "DISCONNECTED",
        redis_status="CONNECTED" if redis_ok else "MEMORY_FALLBACK",
        app_version=APP_VERSION,
        uptime_seconds=_uptime_seconds(),
        db_size_bytes=db_size_bytes,
        db_size_display=_format_bytes(db_size_bytes),
        last_backup_time=last_backup_time,
        last_backup_status=last_backup_status,
        last_data_sync_time=last_import_time,
        last_model_training_time=last_train_time,
        current_model_mape=current_mape,
        current_model_accuracy_pct=accuracy_pct,
        error_count_last_24h=error_count_24h,
        api_error_count_last_24h=error_count_24h,
        failed_forecast_count=int(failed_forecast_count or 0),
        active_users_last_15m=int(active_users_15m),
        active_users_last_1h=int(active_users_1h),
        total_orders_in_db=total_orders,
        total_machines_configured=total_machines,
    )


@router.get("/system/errors", response_model=PaginatedResponse[ErrorLogResponse])
def get_error_logs(
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=100),
    level: Optional[str] = Query(None),
    scope: BranchScope = Depends(get_branch_scope),
    db: Session = Depends(get_db),
):
    """
    Paginated administrative access to server exception logs.
    """
    _require_admin(scope)
    query = db.query(ErrorLog)
    if level:
        query = query.filter(ErrorLog.level == level.upper())

    total = query.count()
    offset = (page - 1) * per_page
    logs = query.order_by(ErrorLog.timestamp.desc()).offset(offset).limit(per_page).all()

    items = [
        ErrorLogResponse(
            id=log.id,
            level=log.level,
            message=log.message,
            stack_trace=log.stack_trace,
            endpoint=log.endpoint,
            client_ip=log.client_ip,
            timestamp=log.timestamp,
        )
        for log in logs
    ]

    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        per_page=per_page,
        pages=ceil(total / per_page) if per_page else 1,
    )
