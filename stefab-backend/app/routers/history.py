from datetime import date, datetime, time, timezone
from math import ceil
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.audit import AuditLog, DataImport
from app.models.operations import ProductionDecision, StockRequest
from app.models.user import User, UserRole
from app.schemas.common import PaginatedResponse
from app.schemas.operations import ActivityLogItem
from app.utils.branch_scope import BranchScope, apply_scope, get_branch_scope

router = APIRouter(prefix="/history", tags=["Admin History"])

EDIT_ACTIONS = {
    "COMPONENT_EDIT",
    "INVENTORY_EDIT",
    "ORDER_CREATE",
    "MACHINE_CREATE",
    "RETRAIN_MODELS",
}


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _matches_user(item: ActivityLogItem, term: Optional[str]) -> bool:
    if not term:
        return True
    needle = term.strip().casefold()
    return needle in (item.user_name or "").casefold() or needle in (
        item.user_email or ""
    ).casefold()


def _like(value: str) -> str:
    return f"%{value.strip()}%"


@router.get("/activity", response_model=PaginatedResponse[ActivityLogItem])
def get_activity_log(
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=100),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    user: Optional[str] = Query(None, description="Filter by name or email"),
    action: Optional[str] = Query(None, description="Filter by action, e.g. LOGIN_FAILED"),
    result: Optional[str] = Query(None, description="Filter by outcome: success | failure"),
    activity_type: Optional[str] = Query(None, description="IMPORT | PRODUCTION_DECISION | STOCK_REQUEST | EDIT | AUDIT"),
    scope: BranchScope = Depends(get_branch_scope),
    db: Session = Depends(get_db),
):
    """
    Admin-only, paginated audit feed.

    Filters are pushed into SQL: date range, branch scope (ADMIN may pass
    ?branch_id, PM stays own-branch), user name/email, action and outcome.
    PM access to this endpoint is not permitted by existing app rules.
    """
    if (scope.user.role or "").lower() != UserRole.ADMIN.lower():
        from fastapi import HTTPException, status

        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    start = (
        datetime.combine(start_date, time.min, tzinfo=timezone.utc) if start_date else None
    )
    end = (
        datetime.combine(end_date, time.max, tzinfo=timezone.utc) if end_date else None
    )
    wanted_type = activity_type.strip().upper() if activity_type else None

    items: List[ActivityLogItem] = []

    # ---- imports -----------------------------------------------------------
    if wanted_type in (None, "IMPORT"):
        imports_q = db.query(DataImport).options(
            joinedload(DataImport.user), joinedload(DataImport.branch)
        )
        imports_q = apply_scope(imports_q, DataImport.branch_id, scope)
        if start:
            imports_q = imports_q.filter(DataImport.imported_at >= start)
        if end:
            imports_q = imports_q.filter(DataImport.imported_at <= end)
        if action:
            imports_q = imports_q.filter(
                DataImport.import_type.ilike(_like(action.upper().removeprefix("IMPORT_")))
            )
        if result:
            if result.strip().lower() == "success":
                imports_q = imports_q.filter(
                    DataImport.status.in_(["success", "partial_success"])
                )
            elif result.strip().lower() in ("failure", "failed"):
                imports_q = imports_q.filter(DataImport.status == "failed")
            else:
                imports_q = None
        if imports_q is not None:
            for record in imports_q.order_by(DataImport.imported_at.desc()).all():
                occurred = _aware(record.imported_at)
                branch = record.branch.code if getattr(record, "branch", None) else None
                import_action = f"IMPORT_{record.import_type.upper()}"
                items.append(
                    ActivityLogItem(
                        id=f"import-{record.id}",
                        activity_type="IMPORT",
                        action=import_action,
                        description=(
                            f"Imported {record.filename} ({record.import_type}) - "
                            f"{record.rows_imported} rows imported, {record.rows_rejected} rejected"
                            + (f" [branch {branch}]" if branch else "")
                        ),
                        status=record.status,
                        result="success" if record.status == "success" else record.status,
                        branch_code=branch,
                        quantity=record.rows_imported,
                        user_name=record.user.full_name if record.user else None,
                        user_email=record.user.email if record.user else None,
                        occurred_at=occurred,
                    )
                )

    # ---- production decisions ---------------------------------------------
    if wanted_type in (None, "PRODUCTION_DECISION"):
        decisions_q = db.query(ProductionDecision).options(
            joinedload(ProductionDecision.machine), joinedload(ProductionDecision.branch)
        )
        decisions_q = apply_scope(decisions_q, ProductionDecision.branch_id, scope)
        if start:
            decisions_q = decisions_q.filter(ProductionDecision.decided_at >= start)
        if end:
            decisions_q = decisions_q.filter(ProductionDecision.decided_at <= end)
        if action:
            decisions_q = decisions_q.filter(
                ProductionDecision.status.ilike(
                    _like(action.upper().removeprefix("PRODUCTION_"))
                )
            )
        for record in decisions_q.order_by(ProductionDecision.decided_at.desc()).all():
            occurred = _aware(record.decided_at)
            code = record.machine.model_code if record.machine else f"machine #{record.machine_id}"
            branch = record.branch.code if getattr(record, "branch", None) else None
            items.append(
                ActivityLogItem(
                    id=f"decision-{record.id}",
                    activity_type="PRODUCTION_DECISION",
                    action=f"PRODUCTION_{record.status}",
                    description=(
                        f"{record.status.title()} production for {code} - "
                        f"recommended {record.recommended_qty}, decided {record.decided_qty}"
                        + (f" [branch {branch}]" if branch else "")
                    ),
                    status=record.status,
                    result="success",
                    branch_code=branch,
                    quantity=record.decided_qty,
                    machine=code,
                    user_name=record.decided_by_name,
                    user_email=record.decided_by_email,
                    occurred_at=occurred,
                )
            )

    # ---- stock requests ----------------------------------------------------
    if wanted_type in (None, "STOCK_REQUEST"):
        requests_q = db.query(StockRequest).options(
            joinedload(StockRequest.component), joinedload(StockRequest.branch)
        )
        requests_q = apply_scope(requests_q, StockRequest.branch_id, scope)
        if start:
            requests_q = requests_q.filter(StockRequest.requested_at >= start)
        if end:
            requests_q = requests_q.filter(StockRequest.requested_at <= end)
        if action:
            requests_q = requests_q.filter(
                StockRequest.status.ilike(_like(action.upper().removeprefix("STOCK_")))
            )
        for record in requests_q.order_by(StockRequest.requested_at.desc()).all():
            occurred = _aware(record.requested_at)
            component_name = (
                record.component.name if record.component else f"component #{record.component_id}"
            )
            unit = record.component.unit if record.component else "units"
            branch = record.branch.code if getattr(record, "branch", None) else None
            items.append(
                ActivityLogItem(
                    id=f"stock-request-{record.id}",
                    activity_type="STOCK_REQUEST",
                    action="STOCK_REQUESTED",
                    description=f"Requested {record.quantity} {unit} of {component_name}"
                    + (f" [branch {branch}]" if branch else ""),
                    status=record.status,
                    result="success",
                    branch_code=branch,
                    quantity=record.quantity,
                    component=component_name,
                    user_name=record.requested_by_name,
                    user_email=record.requested_by_email,
                    occurred_at=occurred,
                )
            )

    # ---- audit trail (all recorded actions) --------------------------------
    if wanted_type in (None, "EDIT", "AUDIT"):
        audits_q = (
            db.query(AuditLog)
            .options(joinedload(AuditLog.user), joinedload(AuditLog.branch))
            .join(User, AuditLog.user_id == User.id, isouter=True)
        )
        audits_q = apply_scope(audits_q, AuditLog.branch_id, scope)
        if start:
            audits_q = audits_q.filter(AuditLog.timestamp >= start)
        if end:
            audits_q = audits_q.filter(AuditLog.timestamp <= end)
        if action:
            audits_q = audits_q.filter(AuditLog.action.ilike(_like(action)))
        if result:
            audits_q = audits_q.filter(AuditLog.result == result.strip().lower())
        if user and user.strip():
            audits_q = audits_q.filter(
                or_(
                    User.email.ilike(_like(user)),
                    User.full_name.ilike(_like(user)),
                )
            )
        for record in audits_q.order_by(AuditLog.timestamp.desc()).limit(2000).all():
            occurred = _aware(record.timestamp)
            branch = record.branch.code if getattr(record, "branch", None) else None
            items.append(
                ActivityLogItem(
                    id=f"audit-{record.id}",
                    activity_type="EDIT" if record.action in EDIT_ACTIONS else "AUDIT",
                    action=record.action,
                    description=(record.details or f"{record.action} on {record.resource}")
                    + (f" [branch {branch}]" if branch else ""),
                    status="RECORDED",
                    result=record.result,
                    branch_code=branch,
                    request_id=record.request_id,
                    user_name=record.user.full_name if record.user else None,
                    user_email=record.user.email if record.user else None,
                    occurred_at=occurred,
                )
            )

    if wanted_type == "AUDIT":
        items = [item for item in items if item.activity_type in ("AUDIT", "EDIT")]
    elif wanted_type == "EDIT":
        items = [item for item in items if item.activity_type == "EDIT"]

    items = [item for item in items if _matches_user(item, user)]
    if result:
        items = [
            item
            for item in items
            if (item.result or "").lower() == result.strip().lower()
        ]
    items.sort(key=lambda item: item.occurred_at, reverse=True)

    total = len(items)
    offset = (page - 1) * per_page
    return PaginatedResponse(
        items=items[offset : offset + per_page],
        total=total,
        page=page,
        per_page=per_page,
        pages=ceil(total / per_page) if per_page else 1,
    )


@router.get("/actions")
def list_audit_actions(
    scope: BranchScope = Depends(get_branch_scope),
    db: Session = Depends(get_db),
):
    """Distinct actions and outcomes present in the audit trail (ADMIN only)."""
    if (scope.user.role or "").lower() != UserRole.ADMIN.lower():
        from fastapi import HTTPException, status

        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    actions_q = apply_scope(db.query(AuditLog.action).distinct(), AuditLog.branch_id, scope)
    results_q = apply_scope(db.query(AuditLog.result).distinct(), AuditLog.branch_id, scope)
    return {
        "actions": sorted({row[0] for row in actions_q.all() if row[0]}),
        "results": sorted({row[0] for row in results_q.all() if row[0]}),
    }
