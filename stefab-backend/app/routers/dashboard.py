from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query
from loguru import logger
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.audit import DataImport
from app.models.inventory import InventoryLevel
from app.models.machine import Machine
from app.models.order import Order
from app.models.user import UserRole
from app.services.dashboard_service import compute_dashboard_payload
from app.services.data_version import get_data_version
from app.utils.branch_scope import BranchScope, apply_scope, get_branch_scope

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/summary")
def get_dashboard_summary(
    start_date: Optional[date] = Query(None, description="Filter order metrics from this date (inclusive)"),
    end_date: Optional[date] = Query(None, description="Filter order metrics to this date (inclusive)"),
    scope: BranchScope = Depends(get_branch_scope),
    db: Session = Depends(get_db),
):
    """
    Dashboard summary with server-derived branch scoping and optional date filters.
    Forecasts remain company-wide (not per-branch). When start_date and end_date
    are provided, order KPIs include a comparison to the previous period.
    """
    current_user = scope.user
    payload = compute_dashboard_payload(db, scope, start_date=start_date, end_date=end_date)
    logger.info(
        f"Dashboard summary for {current_user.role} branch={scope.branch_id} "
        f"window={payload.get('filters')} orders={payload.get('kpiData', {}).get('totalOrders', {}).get('value')}"
    )
    return payload


@router.get("/report-summary")
def get_report_summary(
    start_date: Optional[date] = Query(None, description="Filter order metrics from this date (inclusive)"),
    end_date: Optional[date] = Query(None, description="Filter order metrics to this date (inclusive)"),
    scope: BranchScope = Depends(get_branch_scope),
    db: Session = Depends(get_db),
):
    """Shared summary for Reports (same computation as Dashboard for parity)."""
    return compute_dashboard_payload(db, scope, start_date=start_date, end_date=end_date)


@router.get("/debug/row-counts")
def get_db_row_counts(
    scope: BranchScope = Depends(get_branch_scope),
    db: Session = Depends(get_db),
):
    """Debug endpoint: row counts within scope. Admin only for global use."""
    if (scope.user.role or "").lower() != UserRole.ADMIN.lower():
        from fastapi import HTTPException, status

        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    counts = {
        "orders": apply_scope(db.query(Order), Order.branch_id, scope).count(),
        "machines": db.query(Machine).count(),
        "inventory_levels": apply_scope(db.query(InventoryLevel), InventoryLevel.branch_id, scope).count(),
        "data_imports": apply_scope(db.query(DataImport), DataImport.branch_id, scope).count(),
    }
    last_import_q = apply_scope(db.query(DataImport), DataImport.branch_id, scope).filter(
        DataImport.status.in_(["success", "partial_success"])
    )
    last_import = last_import_q.order_by(DataImport.imported_at.desc()).first()
    return {
        "row_counts": counts,
        "data_version": get_data_version(db),
        "last_import_at": last_import.imported_at.isoformat() if last_import else None,
        "last_import_file": last_import.filename if last_import else None,
        "branch_scope_id": scope.branch_id,
        "filters": {
            "startDate": None,
            "endDate": None,
        },
    }
