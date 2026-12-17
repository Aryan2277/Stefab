from typing import List, Optional

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal, get_db
from app.models.audit import DataImport
from app.models.user import UserRole
from app.schemas.upload import ImportHistoryResponse, ImportResult
from app.services.forecast_service import execute_forecast_run
from app.services.import_service import import_inventory_data, import_orders_data
from app.utils.auth import require_role
from app.utils.branch_scope import BranchScope, get_branch_scope, require_branch_for_write, apply_scope
from app.utils.spreadsheet import csv_response

router = APIRouter(prefix="/upload", tags=["Data Import Pipeline"])

ALLOWED_EXTENSIONS = (".csv", ".xlsx")


def _validate_file_meta(file: UploadFile) -> None:
    filename = (file.filename or "").lower()
    if not filename.endswith(ALLOWED_EXTENSIONS):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .csv and .xlsx files are supported.",
        )
    max_bytes = settings.IMPORT_MAX_FILE_SIZE_MB * 1024 * 1024
    if file.size is not None and file.size > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=(
                f"File size exceeds the maximum allowable limit of "
                f"{settings.IMPORT_MAX_FILE_SIZE_MB} MB."
            ),
        )


async def _read_validated_file(file: UploadFile) -> bytes:
    _validate_file_meta(file)
    file_bytes = await file.read()
    max_bytes = settings.IMPORT_MAX_FILE_SIZE_MB * 1024 * 1024
    if len(file_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=(
                f"File size exceeds the maximum allowable limit of "
                f"{settings.IMPORT_MAX_FILE_SIZE_MB} MB."
            ),
        )
    if not file_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded file is empty.",
        )
    return file_bytes


@router.post("/orders", response_model=ImportResult)
async def upload_sales_orders(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    scope: BranchScope = Depends(require_branch_for_write),
    db: Session = Depends(get_db),
):
    """
    Import sales orders from CSV/Excel into the server-derived branch context.
    Optional branch_code column supported; PM rows for another branch are rejected.
    """
    if (scope.user.role or "").lower() != UserRole.PRODUCTION_MANAGER.lower():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    file_bytes = await _read_validated_file(file)
    result = import_orders_data(file_bytes, file.filename, scope, db)

    # Dispatch only when a fresh job was queued; deduped running/success jobs
    # must not spawn duplicate workers.
    if result.forecast_run_id and (result.forecast_status or "").lower() == "queued":
        background_tasks.add_task(execute_forecast_run, result.forecast_run_id, SessionLocal)

    return result


@router.post("/inventory", response_model=ImportResult)
async def upload_inventory_levels(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    scope: BranchScope = Depends(require_branch_for_write),
    db: Session = Depends(get_db),
):
    """
    Import inventory snapshots into the server-derived branch context.
    """
    if (scope.user.role or "").lower() != UserRole.PRODUCTION_MANAGER.lower():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    file_bytes = await _read_validated_file(file)
    return import_inventory_data(file_bytes, file.filename, scope, db)


@router.get("/history", response_model=List[ImportHistoryResponse])
def get_import_history(
    limit: int = 20,
    import_type: Optional[str] = Query(None, description="Filter by import type: orders | inventory"),
    scope: BranchScope = Depends(get_branch_scope),
    db: Session = Depends(get_db),
):
    """
    Returns import history scoped to the user's branch context.
    """
    query = db.query(DataImport)
    query = apply_scope(query, DataImport.branch_id, scope)
    if import_type in ("orders", "inventory"):
        query = query.filter(DataImport.import_type == import_type)
    records = query.order_by(DataImport.imported_at.desc()).limit(max(1, min(limit, 200))).all()

    results = []
    for r in records:
        results.append(
            ImportHistoryResponse(
                id=r.id,
                filename=r.filename,
                import_type=r.import_type,
                status=r.status,
                rows_imported=r.rows_imported,
                rows_rejected=r.rows_rejected,
                error_details=r.error_details,
                imported_at=r.imported_at,
                user_email=r.user.email if r.user else None,
                user_full_name=r.user.full_name if r.user is not None else None,
                branch_id=r.branch_id,
                branch_name=r.branch.name if getattr(r, "branch", None) else None,
                branch_code=r.branch.code if getattr(r, "branch", None) else None,
            )
        )
    return results


@router.get("/template/orders")
def download_orders_template(
    current_user=Depends(require_role([UserRole.PRODUCTION_MANAGER])),
):
    """
    Download a sample CSV template with correct headers for Sales Orders.
    """
    header = [
        "machine_code",
        "region_name",
        "segment_name",
        "order_date",
        "quantity",
        "unit_price",
        "status",
        "branch_code",
    ]
    rows = [
        ["AXS15", "North India", "Hotels", "2026-07-15", 4, 285000, "confirmed", "DEL"],
        ["AXE20", "South India", "Hospitals", "2026-07-18", 2, 345000, "confirmed", "DEL"],
    ]
    return csv_response(header, rows, "stefab_sales_orders_template.csv")


@router.get("/template/inventory")
def download_inventory_template(
    current_user=Depends(require_role([UserRole.PRODUCTION_MANAGER])),
):
    """
    Download a sample CSV template for Inventory Levels.
    """
    header = ["machine_code", "current_stock", "in_production", "safety_stock", "as_of_date", "branch_code"]
    rows = [
        ["AXS15", 12, 15, 8, "2026-08-01", "DEL"],
        ["AXE20", 6, 10, 7, "2026-08-01", "DEL"],
    ]
    return csv_response(header, rows, "stefab_inventory_template.csv")
