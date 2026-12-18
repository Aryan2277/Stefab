from datetime import date
import hashlib
import json
import uuid
from typing import Dict, List, Optional, Tuple

import pandas as pd
from loguru import logger
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.database import advisory_lock, forecast_lock_key
from app.ml.chronos_model import MODEL_IDS, forecast_chronos
from app.ml.prophet_model import fallback_extrapolation
from app.models.forecast import ForecastResult
from app.models.machine import Machine
from app.models.order import Order
from app.models.system import ForecastJob, ForecastRun
from app.schemas.forecast import (
    ForecastResponse,
    ModelComparisonItem,
    ModelForecast,
)
from app.services.cache_service import build_cache_key, get_cache, set_cache
from app.services.data_version import get_data_version
from app.utils.time import utcnow


def active_forecast_filter():
    return ForecastResult.model_used.in_([
        *MODEL_IDS, "Statistical Baseline", "Statistical Baseline (Limited History)"
    ])


FORECAST_DEDUPE_STATUSES = ("queued", "running", "success")


class ForecastInProgressError(RuntimeError):
    """Raised when another worker holds the forecast lock and no result exists."""


def forecast_config_hash(forecast_months: int = 5) -> str:
    """Stable hash for the forecast configuration that determines results."""
    payload = {
        "engine": "chronos_pair_v3",
        "runtime": settings.CHRONOS_RUNTIME,
        "forecast_months": int(forecast_months),
        "models": MODEL_IDS,
        "chronos_enabled": settings.CHRONOS_ENABLED,
        "primary": settings.CHRONOS_MODEL_ID,
        "month": date.today().strftime("%Y-%m"),
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:16]


def get_monthly_orders_for_machine(machine_id: int, db: Session) -> List[Dict]:
    """
    Aggregate historical orders by month for a given machine model.
    Returns: [{'ds': '2024-08-01', 'y': 18}, ...]
    """
    # Group by year and month
    results = (
        db.query(
            func.date_trunc('month', Order.order_date).label('month_dt'),
            func.sum(Order.quantity).label('total_qty')
        )
        .filter(Order.machine_id == machine_id)
        .group_by('month_dt')
        .order_by('month_dt')
        .all()
    )

    data_points = []
    for row in results:
        month_str = row.month_dt.strftime("%Y-%m-%d") if hasattr(row.month_dt, 'strftime') else str(row.month_dt)[:10]
        data_points.append({
            "ds": month_str,
            "y": int(row.total_qty or 0)
        })

    if data_points:
        # Missing calendar months between orders represent zero demand.
        quantities = {row["ds"]: row["y"] for row in data_points}
        months = pd.date_range(data_points[0]["ds"], date.today(), freq="MS")
        return [{"ds": key, "y": quantities.get(key, 0)} for key in months.strftime("%Y-%m-%d")]
    return data_points


def _historical_for_chart(historical: List[Dict]) -> List[Dict]:
    hist_12 = []
    for pt in historical[-12:]:
        dt_val = pd.to_datetime(pt["ds"])
        hist_12.append({
            "month": dt_val.strftime("%b-%y"),
            "quantity": pt["y"]
        })
    return hist_12


def _forecast_cache_key(data_version: int, machine_id: int, forecast_months: int) -> str:
    return build_cache_key(
        data_version, "forecast", "machine", machine_id, forecast_config_hash(forecast_months)
    )


def _compute_forecast_points(historical: List[Dict], forecast_months: int):
    # The current calendar month is incomplete. Predict through it but only
    # return next month onward, keeping the planning horizon unchanged.
    current = date.today().replace(day=1).isoformat()
    skip = int(bool(historical) and historical[-1]["ds"] == current)
    completed = historical[:-1] if skip else historical
    outputs = []
    failed = []
    limited = sum(row["y"] != 0 for row in completed) < 4
    if settings.CHRONOS_ENABLED and not limited:
        for model_id in MODEL_IDS:
            try:
                points, mape, score, _ = forecast_chronos(
                    completed, forecast_months, model_id, skip
                )
                outputs.append(ModelForecast(
                    model_used=model_id, points=points, mape_score=mape, confidence_pct=score
                ))
            except Exception as exc:
                failed.append(model_id)
                logger.warning("{} unavailable ({})", model_id, type(exc).__name__)

    if outputs:
        primary = next((m for m in outputs if m.model_used == settings.CHRONOS_MODEL_ID), outputs[0])
    else:
        points, mape, score = fallback_extrapolation(historical, forecast_months)
        primary = ModelForecast(
            model_used="Statistical Baseline (Limited History)" if limited else "Statistical Baseline",
            points=points, mape_score=mape, confidence_pct=score,
        )
    return primary, outputs, failed


def _persist_forecast(
    db: Session,
    machine_id: int,
    points: List[Dict],
    model_name: str,
    mape_score: float,
    confidence_pct: float,
    data_version: int,
    run_id: Optional[int],
) -> None:
    cur_date = date.today()
    db.query(ForecastResult).filter(
        ForecastResult.machine_id == machine_id,
        ForecastResult.forecast_month >= cur_date,
    ).delete(synchronize_session=False)

    generated_at = utcnow()
    for i, pt in enumerate(points):
        future_month_date = cur_date + pd.DateOffset(months=i + 1)
        db.add(
            ForecastResult(
                machine_id=machine_id,
                forecast_month=future_month_date.date(),
                predicted_qty=pt["predicted_qty"],
                lower_bound=pt["lower_bound"],
                upper_bound=pt["upper_bound"],
                model_used=model_name,
                mape_score=mape_score,
                confidence_pct=confidence_pct,
                generated_at=generated_at,
                data_version=data_version,
                run_id=run_id,
            )
        )


def run_forecast_for_machine(
    machine_id: int,
    db: Session,
    forecast_months: int = 5,
    force_retrain: bool = False,
    run_id: Optional[int] = None,
) -> ForecastResponse:
    """
    Run demand forecasting for a machine with versioned caching, an advisory
    lock against duplicate work across workers, and database persistence.
    """
    machine = db.query(Machine).filter(Machine.id == machine_id).first()
    if not machine:
        raise ValueError(f"Machine with id {machine_id} not found")

    data_version = get_data_version(db)
    cache_key = _forecast_cache_key(data_version, machine_id, forecast_months)

    # Fast path: versioned cache.
    if not force_retrain:
        cached = get_cache(cache_key)
        if cached:
            return ForecastResponse(**cached)

    # Only one series is stored in forecast_results so inventory and production
    # never double-count demand. A cache miss must regenerate both outputs.
    with advisory_lock(
        forecast_lock_key(machine_id), settings.FORECAST_LOCK_TIMEOUT_SECONDS
    ) as acquired:
        if not acquired:
            cached = get_cache(cache_key)
            if cached:
                return ForecastResponse(**cached)
            raise ForecastInProgressError(
                f"Forecast for machine {machine_id} is already being computed by another worker."
            )

        # Re-check after acquiring the lock: another worker may have finished
        # while we waited, and an import may have bumped the data version.
        data_version = get_data_version(db)
        cache_key = _forecast_cache_key(data_version, machine_id, forecast_months)
        if not force_retrain:
            cached = get_cache(cache_key)
            if cached:
                return ForecastResponse(**cached)

        historical = get_monthly_orders_for_machine(machine_id, db)
        primary, outputs, failed = _compute_forecast_points(
            historical, forecast_months
        )
        generated_at = utcnow()

        _persist_forecast(
            db=db,
            machine_id=machine_id,
            points=[point.model_dump() for point in primary.points],
            model_name=primary.model_used,
            mape_score=primary.mape_score,
            confidence_pct=primary.confidence_pct,
            data_version=data_version,
            run_id=run_id,
        )
        db.commit()

        response = ForecastResponse(
            machine_id=machine.id,
            machine_code=machine.model_code,
            machine_name=machine.name,
            model_used=primary.model_used,
            model_forecasts=outputs,
            unavailable_models=failed,
            mape_score=primary.mape_score,
            confidence_pct=primary.confidence_pct,
            generated_at=generated_at,
            points=primary.points,
            historical_last_12=_historical_for_chart(historical),
        )

        if not settings.CHRONOS_ENABLED or len(outputs) == len(MODEL_IDS):
            set_cache(cache_key, response.model_dump())
        return response


def _mirror_job_to_runs(db: Session, job: ForecastJob) -> ForecastRun:
    run = db.get(ForecastRun, job.id)
    if run is None:
        run = ForecastRun(
            id=job.id,
            task_id=job.task_id,
            status=job.status,
            trigger_source=job.trigger_source,
            data_version=job.data_version,
            config_hash=job.config_hash,
            machines_total=job.machines_total,
            machines_completed=job.machines_completed,
            machines_failed=job.machines_failed,
            error_details=job.error_details,
            started_at=job.started_at,
            finished_at=job.finished_at,
            requested_by_user_id=job.requested_by_user_id,
        )
        db.add(run)
    else:
        run.task_id = job.task_id
        run.status = job.status
        run.trigger_source = job.trigger_source
        run.data_version = job.data_version
        run.config_hash = job.config_hash
        run.machines_total = job.machines_total
        run.machines_completed = job.machines_completed
        run.machines_failed = job.machines_failed
        run.error_details = job.error_details
        run.started_at = job.started_at
        run.finished_at = job.finished_at
        run.requested_by_user_id = job.requested_by_user_id
    db.flush()
    return run


def _find_deduped_job(db: Session, data_version: int, config_hash: str) -> Optional[ForecastJob]:
    return (
        db.query(ForecastJob)
        .filter(
            ForecastJob.data_version == data_version,
            ForecastJob.config_hash == config_hash,
            ForecastJob.status.in_(FORECAST_DEDUPE_STATUSES),
        )
        .order_by(ForecastJob.id.desc())
        .first()
    )


def create_forecast_run(
    db: Session,
    trigger_source: str,
    user_id: Optional[int] = None,
    forecast_months: int = 5,
) -> Tuple[ForecastRun, bool]:
    """Stage a queued forecast job or return a deduped existing one.

    Returns ``(run, deduplicated)``. ``run`` is the FK-compatible
    ``forecast_runs`` row (mirrored from the canonical ``forecast_jobs`` row).
    """
    data_version = get_data_version(db)
    cfg_hash = forecast_config_hash(forecast_months)

    existing = _find_deduped_job(db, data_version, cfg_hash)
    if existing is not None and existing.status == "success":
        # Another model may have replaced this job's future rows since completion.
        current = db.query(ForecastResult.machine_id).filter(
            ForecastResult.data_version == data_version,
            (ForecastResult.model_used == settings.CHRONOS_MODEL_ID if settings.CHRONOS_ENABLED
             else ForecastResult.model_used.like("Statistical Baseline%")),
            ForecastResult.forecast_month >= date.today(),
        ).group_by(ForecastResult.machine_id).having(func.count() >= forecast_months)
        if db.query(Machine).filter(Machine.is_active == True, ~Machine.id.in_(current)).first():
            existing = None
    if existing is not None:
        run = _mirror_job_to_runs(db, existing)
        logger.info(
            f"Forecast dedupe hit: job {existing.id} ({existing.status}) for "
            f"data_version={data_version} config_hash={cfg_hash}"
        )
        return run, True

    job = ForecastJob(
        task_id=str(uuid.uuid4()),
        status="queued",
        trigger_source=trigger_source,
        data_version=data_version,
        config_hash=cfg_hash,
        requested_by_user_id=user_id,
    )
    db.add(job)
    db.flush()
    run = _mirror_job_to_runs(db, job)
    return run, False


def execute_forecast_run(run_id: int, db_factory) -> None:
    """Background worker: recompute every active machine's forecast.

    Only one execution can move a run/job out of ``queued``; duplicate task
    scheduling and deduped repeats are harmless. Per-machine advisory locks
    serialise computation across workers. Failed machines are skipped and
    previously persisted forecasts are preserved for them.
    """
    db = db_factory()
    try:
        claimed = (
            db.query(ForecastJob)
            .filter(ForecastJob.id == run_id, ForecastJob.status == "queued")
            .update(
                {"status": "running", "started_at": utcnow()},
                synchronize_session=False,
            )
        )
        if claimed:
            db.query(ForecastRun).filter(ForecastRun.id == run_id).update(
                {"status": "running", "started_at": utcnow()},
                synchronize_session=False,
            )
        db.commit()
        if not claimed:
            return

        job = db.get(ForecastJob, run_id)
        if job is None:
            return

        if job.config_hash != forecast_config_hash():
            raise ValueError("Queued forecast configuration has changed")
        machines = db.query(Machine).filter(Machine.is_active == True).all()
        job.machines_total = len(machines)
        job.data_version = get_data_version(db)
        run = db.get(ForecastRun, run_id)
        if run is not None:
            run.machines_total = job.machines_total
            run.data_version = job.data_version
        db.commit()

        errors: List[str] = []
        completed = 0
        failed = 0

        for machine in machines:
            try:
                run_forecast_for_machine(
                    machine.id,
                    db,
                    forecast_months=5,
                    force_retrain=True,
                    run_id=run_id,
                )
                completed += 1
            except Exception as exc:  # keep remaining machines and previous results
                db.rollback()
                failed += 1
                message = f"{machine.model_code}: {type(exc).__name__}: {exc}"
                errors.append(message)
                logger.error(f"Forecast job {run_id} failed for {message}")

            job = db.get(ForecastJob, run_id)
            run = db.get(ForecastRun, run_id)
            if job is None:
                return
            job.machines_completed = completed
            job.machines_failed = failed
            job.error_details = "\n".join(errors[-20:]) if errors else None
            if run is not None:
                run.machines_completed = completed
                run.machines_failed = failed
                run.error_details = job.error_details
            db.commit()

        job = db.get(ForecastJob, run_id)
        run = db.get(ForecastRun, run_id)
        if job is None:
            return
        finished_at = utcnow()
        if failed == 0:
            final_status = "success"
        elif completed > 0:
            final_status = "partial"
        else:
            final_status = "failed"
        job.machines_completed = completed
        job.machines_failed = failed
        job.finished_at = finished_at
        job.status = final_status
        if run is not None:
            run.machines_completed = completed
            run.machines_failed = failed
            run.finished_at = finished_at
            run.status = final_status
        db.commit()
        logger.info(
            f"Forecast job {run_id} {final_status}: {completed} completed, {failed} failed."
        )
    except Exception as exc:
        logger.exception(f"Forecast job {run_id} crashed: {exc}")
        try:
            db.rollback()
            finished_at = utcnow()
            err = f"{type(exc).__name__}: {exc}"
            job = db.get(ForecastJob, run_id)
            run = db.get(ForecastRun, run_id)
            if job is not None:
                job.status = "failed"
                job.finished_at = finished_at
                job.error_details = err
            if run is not None:
                run.status = "failed"
                run.finished_at = finished_at
                run.error_details = err
            if job is not None or run is not None:
                db.commit()
        except Exception:
            db.rollback()
    finally:
        db.close()


def get_all_model_comparisons(db: Session) -> List[ModelComparisonItem]:
    """Model comparison computed from the forecasts that actually ran.

    Every number here is aggregated from ``forecast_results`` for the next
    future months: MAPE and confidence come from the persisted rows, so the page
    cannot show a benchmark that no run produced.
    """
    rows = (
        db.query(
            ForecastResult.model_used,
            func.avg(ForecastResult.mape_score),
            func.avg(ForecastResult.confidence_pct),
            func.count(func.distinct(ForecastResult.machine_id)),
            func.count(ForecastResult.id),
        )
        .filter(ForecastResult.forecast_month >= date.today(), active_forecast_filter())
        .group_by(ForecastResult.model_used)
        .all()
    )
    if not rows:
        return []

    best_mape = min(float(r[1] or 0.0) for r in rows)
    items: List[ModelComparisonItem] = []
    for model_used, avg_mape, avg_conf, machines, points in rows:
        mape = round(float(avg_mape or 0.0), 2)
        is_baseline = "Baseline" in (model_used or "")
        items.append(
            ModelComparisonItem(
                model_name=model_used,
                model_type="Statistical baseline" if is_baseline else "Trained time-series model",
                mape=mape,
                confidence_score=round(float(avg_conf or 0.0), 1),
                status="Selected" if mape == best_mape else "Runner-up",
                strengths=f"Persisted for {machines} machine(s), {points} forecast month(s)",
                selected_for="Lowest measured MAPE across the current forecast set",
            )
        )
    return sorted(items, key=lambda i: i.mape)
