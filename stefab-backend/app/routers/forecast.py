from datetime import date, timedelta
from typing import List

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db
from app.models.audit import AuditLog
from app.models.forecast import ForecastResult
from app.models.machine import Machine
from app.models.order import Order
from app.models.system import ForecastRun
from app.models.user import User, UserRole
from app.schemas.forecast import (
    ForecastPoint,
    ForecastResponse,
    ForecastRunResponse,
    ForecastStatusResponse,
    ForecastSummaryItem,
    ModelComparisonItem,
    RetrainResponse,
)
from app.services.data_version import get_data_version
from app.services.forecast_service import (
    ForecastInProgressError,
    active_forecast_filter,
    create_forecast_run,
    execute_forecast_run,
    get_all_model_comparisons,
    run_forecast_for_machine,
)
from app.utils.auth import get_current_user, require_role

router = APIRouter(prefix="/forecast", tags=["Demand Forecasting & ML"])


@router.get("/comparison", response_model=List[ModelComparisonItem])
def get_model_benchmarks(
    current_user: User = Depends(require_role([UserRole.ADMIN, UserRole.PRODUCTION_MANAGER])),
    db: Session = Depends(get_db),
):
    """
    Returns the model comparison aggregated from the persisted forecast results
    (MAPE and confidence of the models that actually ran).
    """
    return get_all_model_comparisons(db)


@router.get("/summary", response_model=List[ForecastSummaryItem])
def get_forecast_summary(
    current_user: User = Depends(require_role([UserRole.ADMIN, UserRole.PRODUCTION_MANAGER])),
    db: Session = Depends(get_db),
):
    """
    Live cross-machine forecast summary read from the persisted forecast_results
    table (latest generation per machine) — no model retraining, always fresh.
    """
    today = date.today()
    data_version = get_data_version(db)
    machines = (
        db.query(Machine)
        .filter(Machine.is_active == True)
        .order_by(Machine.id.asc())
        .all()
    )

    # run_forecast deletes future rows before writing a fresh generation, so the
    # 3 nearest future months always belong to the latest persisted run.
    items = []
    for m in machines:
        rows = (
            db.query(ForecastResult)
            .filter(ForecastResult.machine_id == m.id, ForecastResult.forecast_month >= today, active_forecast_filter())
            .order_by(ForecastResult.forecast_month.asc())
            .limit(3)
            .all()
        )
        if not rows:
            continue  # no persisted forecast yet — computed on demand via /forecast/{id}

        months = [
            ForecastPoint(
                month=row.forecast_month.strftime("%b-%y"),
                predicted_qty=row.predicted_qty,
                lower_bound=row.lower_bound,
                upper_bound=row.upper_bound,
            )
            for row in rows
        ]
        forecast_total = sum(r.predicted_qty for r in rows)
        confidence_pct = round(sum(r.confidence_pct for r in rows) / len(rows), 1)

        # Actual order volume over the last 90 days → avg monthly actual for trend comparison
        cutoff = today - timedelta(days=90)
        actual_qty = (
            db.query(func.sum(Order.quantity))
            .filter(Order.machine_id == m.id, Order.order_date >= cutoff)
            .scalar()
            or 0
        )
        last_actual_monthly_avg = round(actual_qty / 3.0, 1) if actual_qty else None
        monthly_forecast = forecast_total / 3.0
        trend_pct = None
        if last_actual_monthly_avg and last_actual_monthly_avg > 0:
            trend_pct = round(((monthly_forecast / last_actual_monthly_avg) - 1) * 100, 1)

        items.append(
            ForecastSummaryItem(
                machine_id=m.id,
                model_code=m.model_code,
                machine_name=m.name,
                category=m.category.name if m.category else None,
                unit_price=m.unit_price,
                color=m.color_hex,
                months=months,
                forecast_total=forecast_total,
                mape_score=rows[0].mape_score if rows[0].model_used.startswith("amazon/") else None,
                confidence_pct=confidence_pct,
                model_used=rows[0].model_used,
                last_actual_monthly_avg=last_actual_monthly_avg,
                trend_pct=trend_pct,
                generated_at=rows[0].generated_at,
                data_version=rows[0].data_version,
                is_stale=(rows[0].data_version != data_version),
            )
        )

    return items


def _run_response(run: ForecastRun | None) -> ForecastRunResponse | None:
    if run is None:
        return None
    resp = ForecastRunResponse.model_validate(run)
    # "deduplicated" is a response-time hint; callers set it when relevant.
    return resp


@router.get("/status", response_model=ForecastStatusResponse)
def get_forecast_status(
    current_user: User = Depends(require_role([UserRole.ADMIN, UserRole.PRODUCTION_MANAGER])),
    db: Session = Depends(get_db),
):
    """Expose the latest background recomputation and whether results are stale."""
    today = date.today()
    data_version = get_data_version(db)
    latest_run = (
        db.query(ForecastRun).order_by(ForecastRun.created_at.desc(), ForecastRun.id.desc()).first()
    )
    machines_total = db.query(Machine).filter(Machine.is_active == True).count()
    machines_with_current = (
        db.query(func.count(func.distinct(ForecastResult.machine_id)))
        .filter(
            ForecastResult.forecast_month >= today,
            ForecastResult.data_version == data_version,
            active_forecast_filter(),
        )
        .scalar()
        or 0
    )
    return ForecastStatusResponse(
        data_version=data_version,
        latest_run=_run_response(latest_run),
        machines_total=machines_total,
        machines_with_current_forecast=int(machines_with_current),
        stale=int(machines_with_current) < machines_total,
    )


@router.get("/runs/latest", response_model=ForecastRunResponse)
def get_latest_forecast_run(
    current_user: User = Depends(require_role([UserRole.ADMIN, UserRole.PRODUCTION_MANAGER])),
    db: Session = Depends(get_db),
):
    run = (
        db.query(ForecastRun).order_by(ForecastRun.created_at.desc(), ForecastRun.id.desc()).first()
    )
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No forecast run yet")
    return _run_response(run)


@router.get("/runs/{task_id}", response_model=ForecastRunResponse)
def get_forecast_run(
    task_id: str,
    current_user: User = Depends(require_role([UserRole.ADMIN, UserRole.PRODUCTION_MANAGER])),
    db: Session = Depends(get_db),
):
    run = db.query(ForecastRun).filter(ForecastRun.task_id == task_id).first()
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Forecast run not found")
    return _run_response(run)


# Canonical job interface aliases (Stage 5)
@router.get("/jobs/latest", response_model=ForecastRunResponse)
def get_latest_forecast_job(
    current_user: User = Depends(require_role([UserRole.ADMIN, UserRole.PRODUCTION_MANAGER])),
    db: Session = Depends(get_db),
):
    return get_latest_forecast_run(current_user=current_user, db=db)


@router.get("/jobs/{task_id}", response_model=ForecastRunResponse)
def get_forecast_job(
    task_id: str,
    current_user: User = Depends(require_role([UserRole.ADMIN, UserRole.PRODUCTION_MANAGER])),
    db: Session = Depends(get_db),
):
    return get_forecast_run(task_id=task_id, current_user=current_user, db=db)


@router.get("/{machine_id}", response_model=ForecastResponse)
def get_machine_demand_forecast(
    machine_id: int,
    current_user: User = Depends(require_role([UserRole.ADMIN, UserRole.PRODUCTION_MANAGER])),
    db: Session = Depends(get_db),
):
    """
    Get 5-month demand forecast with prediction bounds for a machine.
    Uses versioned caching and a PostgreSQL advisory lock per machine.
    """
    try:
        return run_forecast_for_machine(machine_id, db, forecast_months=5)
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(ve))
    except ForecastInProgressError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
            headers={"Retry-After": "10"},
        )


@router.post("/retrain", response_model=RetrainResponse)
def trigger_model_retraining(
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_role([UserRole.PRODUCTION_MANAGER])),
    db: Session = Depends(get_db),
):
    """
    Trigger full background recomputation with both Chronos models across all machines.
    Deduplicates on (data_version, config hash): if a matching job is already
    queued, running, or successfully completed for the current data, that job is
    returned instead of starting a duplicate.
    """
    run, deduplicated = create_forecast_run(db, trigger_source="manual", user_id=current_user.id)

    audit = AuditLog(
        user_id=current_user.id,
        # Forecasts stay company-wide; the audit row records who triggered them.
        branch_id=getattr(current_user, "branch_id", None),
        action="RETRAIN_MODELS",
        resource="forecast_models",
        details=(
            f"Retraining requested (Task ID: {run.task_id}, status: {run.status}, "
            f"deduplicated: {deduplicated}, data_version: {run.data_version}, "
            f"config_hash: {run.config_hash})"
        ),
    )
    db.add(audit)
    db.commit()

    if not deduplicated and run.status == "queued":
        background_tasks.add_task(execute_forecast_run, run.id, SessionLocal)
        message = "Model retraining dispatched to a background worker. Poll /forecast/status for progress."
    elif deduplicated and run.status == "success":
        message = "A forecast for the current data and configuration already completed; reusing existing results."
    elif deduplicated and run.status in ("queued", "running"):
        message = "A matching forecast job is already in progress. Poll /forecast/status for progress."
    else:
        message = "Forecast job recorded. Poll /forecast/status for progress."

    machines_count = db.query(Machine).filter(Machine.is_active == True).count()

    return RetrainResponse(
        task_id=run.task_id,
        status=run.status,
        message=message,
        models_evaluated=machines_count * 2,
    )
