import json
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.audit import AuditLog
from app.models.branch import Branch
from app.models.forecast import ForecastResult
from app.models.inventory import Component, ComponentStock, InventoryLevel, StockMovement
from app.models.machine import Machine
from app.models.operations import ProductionDecision, StockRequest
from app.models.user import UserRole
from app.schemas.inventory import (
    BranchStockBreakdown,
    ComponentResponse,
    InventoryLevelResponse,
    InventoryUpdate,
    ProductionRecommendation,
    StockMovementResponse,
    StockTransferCreate,
    StockTransferResponse,
)
from app.schemas.operations import (
    ComponentEdit,
    ProductionDecisionCreate,
    ProductionDecisionResponse,
    StockRequestCreate,
    StockRequestResponse,
)
from app.services.data_version import bump_data_version, get_data_version, invalidate_data_cache
from app.services.production_service import (
    generate_production_recommendations,
    get_components_status,
)
from app.services.stock_service import (
    InsufficientStockError,
    InvalidStockChangeError,
    UnknownItemError,
    apply_stock_change,
    ensure_today_snapshot,
    today_snapshot,
    transfer_stock,
)
from app.utils.auth import get_display_name, require_role
from app.utils.branch_scope import (
    BranchScope,
    apply_scope,
    enforce_same_branch,
    get_branch_scope,
    require_branch_for_write,
)
from app.utils.time import utcnow


def _forecast_totals_by_machine(db: Session) -> dict:
    """3-month persisted forecast totals per machine (company-wide forecasts)."""
    data_version = get_data_version(db)
    today = date.today()
    rows = (
        db.query(ForecastResult)
        .filter(ForecastResult.forecast_month >= today)
        .order_by(ForecastResult.machine_id.asc(), ForecastResult.forecast_month.asc())
        .all()
    )
    current = [r for r in rows if r.data_version == data_version]
    rows = current or rows
    totals = {}
    counts = {}
    for row in rows:
        if counts.get(row.machine_id, 0) >= 3:
            continue
        totals[row.machine_id] = totals.get(row.machine_id, 0) + row.predicted_qty
        counts[row.machine_id] = counts.get(row.machine_id, 0) + 1
    return totals


def _stock_alert(current_stock: int, in_production: int, safety_stock: int) -> str:
    """Alert level from the existing safety-stock thresholds (no new formula)."""
    if current_stock + in_production <= 0:
        return "Out of Stock"
    if current_stock <= safety_stock:
        return "Low"
    return "OK"


def _branch_lookup(db: Session) -> dict:
    return {b.id: b for b in db.query(Branch).all()}


def _movement_response(
    movement: StockMovement, branch_map: dict, item_names: dict
) -> StockMovementResponse:
    branch = branch_map.get(movement.branch_id)
    related = branch_map.get(movement.related_branch_id)
    return StockMovementResponse(
        id=movement.id,
        branch_id=movement.branch_id,
        branch_code=branch.code if branch else None,
        branch_name=branch.name if branch else None,
        item_type=movement.item_type,
        item_id=movement.item_id,
        item_name=item_names.get((movement.item_type, movement.item_id), f"#{movement.item_id}"),
        movement_type=movement.movement_type,
        quantity_delta=movement.quantity_delta,
        quantity_before=movement.quantity_before,
        quantity_after=movement.quantity_after,
        reference_type=movement.reference_type,
        reference_id=movement.reference_id,
        related_branch_id=movement.related_branch_id,
        related_branch_code=related.code if related else None,
        reason=movement.reason,
        performed_by_name=movement.performed_by_name,
        performed_by_email=movement.performed_by_email,
        occurred_at=movement.occurred_at,
    )


def _latest_inventory_by_branch(db: Session, machine_id: int, scope: BranchScope):
    """Return latest inventory snapshot(s) for machine in scope.
    - specific branch: at most one (latest for that branch)
    - company-wide admin: latest per branch (for consolidation)
    """
    q = db.query(InventoryLevel).filter(InventoryLevel.machine_id == machine_id)
    q = apply_scope(q, InventoryLevel.branch_id, scope)
    rows = q.order_by(
        InventoryLevel.branch_id.asc(),
        InventoryLevel.as_of_date.desc(),
        InventoryLevel.id.desc(),
    ).all()
    if scope.branch_id is not None:
        return rows[:1]
    latest_per_branch = {}
    for row in rows:
        if row.branch_id not in latest_per_branch:
            latest_per_branch[row.branch_id] = row
    return list(latest_per_branch.values())


router = APIRouter(tags=["Inventory & Production Planning"])


@router.get("/inventory", response_model=List[InventoryLevelResponse])
def get_inventory_overview(
    scope: BranchScope = Depends(get_branch_scope),
    db: Session = Depends(get_db),
):
    """
    Returns inventory status and coverage. Branch-scoped for PM/specific branch;
    consolidated across branches for ADMIN company-wide view.
    Forecasts remain company-wide.
    """
    machines = db.query(Machine).filter(Machine.is_active == True).all()  # noqa: E712
    results = []
    forecast_totals = _forecast_totals_by_machine(db)
    branch_map = _branch_lookup(db)

    for m in machines:
        snapshots = _latest_inventory_by_branch(db, m.id, scope)
        if snapshots:
            current_stock = sum(s.current_stock for s in snapshots)
            in_prod = sum(s.in_production for s in snapshots)
            safety = sum(s.safety_stock for s in snapshots)
            as_of = max(s.as_of_date for s in snapshots)
            inv_id = snapshots[0].id
        else:
            # No branch data yet for this scope: show empty/zero state rather than fabricated values.
            current_stock = 0
            in_prod = 0
            safety = 0
            as_of = date.today()
            inv_id = m.id

        forecast_q = forecast_totals.get(m.id)
        if not forecast_q:
            forecast_q = 55 if "AXS" in m.model_code or "D" in m.model_code else 20
        total_avail = current_stock + in_prod
        coverage_pct = round((total_avail / max(forecast_q, 1)) * 100, 1)

        if coverage_pct < 50.0:
            inv_status = "Critical"
        elif coverage_pct < 80.0:
            inv_status = "Low"
        else:
            inv_status = "Healthy"

        breakdown = None
        if scope.branch_id is None and snapshots:
            # Company-wide ADMIN view: expose the branch-wise split behind the total.
            breakdown = []
            for s in sorted(snapshots, key=lambda row: row.branch_id):
                branch = branch_map.get(s.branch_id)
                breakdown.append(
                    BranchStockBreakdown(
                        branch_id=s.branch_id,
                        branch_code=branch.code if branch else str(s.branch_id),
                        branch_name=branch.name if branch else "Unknown branch",
                        current_stock=s.current_stock,
                        in_production=s.in_production,
                        safety_stock=s.safety_stock,
                        as_of_date=s.as_of_date,
                    )
                )

        results.append(
            InventoryLevelResponse(
                id=inv_id,
                machine_id=m.id,
                machine_code=m.model_code,
                machine_name=m.name,
                current_stock=current_stock,
                in_production=in_prod,
                safety_stock=safety,
                forecast_demand_q3=forecast_q,
                lead_time_days=m.lead_time_days,
                coverage_pct=coverage_pct,
                status=inv_status,
                as_of_date=as_of,
                alert=_stock_alert(current_stock, in_prod, safety),
                branch_breakdown=breakdown,
            )
        )

    return results


@router.put("/inventory/{machine_id}", response_model=InventoryLevelResponse)
def update_inventory_level(
    machine_id: int,
    body: InventoryUpdate,
    scope: BranchScope = Depends(require_branch_for_write),
    db: Session = Depends(get_db),
):
    """
    Update machine inventory for the current branch. Production Manager only.
    Creates/updates today's snapshot for the scoped branch.
    """
    if (scope.user.role or "").lower() != UserRole.PRODUCTION_MANAGER.lower():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    machine = db.query(Machine).filter(Machine.id == machine_id).first()
    if not machine:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Machine not found")

    # Row-locked write through the stock service: serialises concurrent edits for
    # the machine and records one ledger row for the stock change.
    try:
        if body.current_stock is not None:
            apply_stock_change(
                db,
                item_type="machine",
                item_id=machine_id,
                branch_id=scope.branch_id,
                user=scope.user,
                current_stock=body.current_stock,
                reason=body.reason,
                movement_type="adjustment",
                reference_type="inventory_edit",
            )
            inv = today_snapshot(db, "machine", machine_id, scope.branch_id)
        else:
            inv = ensure_today_snapshot(db, "machine", machine_id, scope.branch_id)
    except (InvalidStockChangeError, UnknownItemError) as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    before = {
        "current_stock": inv.current_stock,
        "in_production": inv.in_production,
        "safety_stock": inv.safety_stock,
    }
    if body.in_production is not None:
        inv.in_production = body.in_production
    if body.safety_stock is not None:
        inv.safety_stock = body.safety_stock

    db.add(
        AuditLog(
            user_id=scope.user.id,
            branch_id=scope.branch_id,
            action="INVENTORY_EDIT",
            resource=f"inventory:{machine_id}",
            details=json.dumps(
                {
                    "machine": machine.model_code,
                    "before": before,
                    "after": {
                        "current_stock": inv.current_stock,
                        "in_production": inv.in_production,
                        "safety_stock": inv.safety_stock,
                    },
                    "reason": body.reason,
                },
                default=str,
            ),
        )
    )

    bump_data_version(db)
    db.commit()
    invalidate_data_cache()
    db.refresh(inv)

    forecast_totals = _forecast_totals_by_machine(db)
    forecast_q = forecast_totals.get(
        machine.id, 55 if "AXS" in machine.model_code or "D" in machine.model_code else 20
    )
    coverage_pct = round(((inv.current_stock + inv.in_production) / max(forecast_q, 1)) * 100, 1)
    status_str = "Healthy" if coverage_pct >= 80 else "Low" if coverage_pct >= 50 else "Critical"
    return InventoryLevelResponse(
        id=inv.id,
        machine_id=machine.id,
        machine_code=machine.model_code,
        machine_name=machine.name,
        current_stock=inv.current_stock,
        in_production=inv.in_production,
        safety_stock=inv.safety_stock,
        forecast_demand_q3=forecast_q,
        lead_time_days=machine.lead_time_days,
        coverage_pct=coverage_pct,
        status=status_str,
        as_of_date=inv.as_of_date,
        alert=_stock_alert(inv.current_stock, inv.in_production, inv.safety_stock),
    )


@router.get("/inventory/components", response_model=List[ComponentResponse])
def get_component_inventory(
    scope: BranchScope = Depends(get_branch_scope),
    db: Session = Depends(get_db),
):
    """Returns component inventory and supplier status scoped by branch."""
    return get_components_status(db, scope=scope)


@router.put("/inventory/components/{component_id}", response_model=ComponentResponse)
def update_component(
    component_id: int,
    body: ComponentEdit,
    scope: BranchScope = Depends(require_branch_for_write),
    db: Session = Depends(get_db),
):
    """Edit supplier, lead time or component stock for current branch. PM only."""
    if (scope.user.role or "").lower() != UserRole.PRODUCTION_MANAGER.lower():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    component = db.query(Component).filter(Component.id == component_id).first()
    if not component:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Component not found")

    if body.supplier is None and body.lead_time_days is None and body.current_stock is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide at least one field to update.",
        )

    before = {
        "supplier": component.supplier,
        "lead_time_days": component.lead_time_days,
    }

    if body.supplier is not None:
        supplier = body.supplier.strip()
        if len(supplier) < 2:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Supplier must be at least 2 characters.",
            )
        component.supplier = supplier
    if body.lead_time_days is not None:
        component.lead_time_days = body.lead_time_days

    if body.current_stock is not None:
        try:
            _, before_stock, _ = apply_stock_change(
                db,
                item_type="component",
                item_id=component_id,
                branch_id=scope.branch_id,
                user=scope.user,
                current_stock=body.current_stock,
                reason=getattr(body, "reason", None),
                movement_type="adjustment",
                reference_type="component_edit",
            )
        except (InvalidStockChangeError, UnknownItemError) as exc:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        before["current_stock"] = before_stock

    db.add(
        AuditLog(
            user_id=scope.user.id,
            branch_id=scope.branch_id,
            action="COMPONENT_EDIT",
            resource=f"component:{component_id}",
            details=json.dumps(
                {
                    "component": component.name,
                    "before": before,
                    "after": {
                        "supplier": component.supplier,
                        "lead_time_days": component.lead_time_days,
                        "current_stock": body.current_stock,
                    },
                },
                default=str,
            ),
        )
    )
    bump_data_version(db)
    db.commit()
    invalidate_data_cache()

    return next(c for c in get_components_status(db, scope=scope) if c.id == component_id)


@router.get("/production/recommendations", response_model=List[ProductionRecommendation])
def get_production_recommendations_endpoint(
    scope: BranchScope = Depends(get_branch_scope),
    db: Session = Depends(get_db),
):
    """AI-driven production recommendations (branch-scoped stock, company-wide forecasts)."""
    return generate_production_recommendations(db, scope=scope)


@router.post("/production/decisions", response_model=ProductionDecisionResponse)
def decide_production(
    body: ProductionDecisionCreate,
    scope: BranchScope = Depends(require_branch_for_write),
    display_name: Optional[str] = Depends(get_display_name),
    db: Session = Depends(get_db),
):
    """Accept or reject recommendation for one machine in current branch. PM only."""
    if (scope.user.role or "").lower() != UserRole.PRODUCTION_MANAGER.lower():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    machine = db.query(Machine).filter(Machine.id == body.machine_id).first()
    if not machine:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Machine not found")

    recommendation = next(
        (r for r in generate_production_recommendations(db, scope=scope) if r.machine_id == body.machine_id),
        None,
    )
    if recommendation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No current production recommendation for this machine.",
        )

    decided_qty = 0 if body.status == "REJECTED" else (
        body.decided_qty if body.decided_qty is not None else recommendation.recommended_production
    )

    decision = ProductionDecision(
        machine_id=machine.id,
        branch_id=scope.branch_id,
        recommended_qty=recommendation.recommended_production,
        decided_qty=decided_qty,
        status=body.status,
        decided_by_email=scope.user.email,
        decided_by_name=display_name or scope.user.full_name,
        decided_at=utcnow(),
    )
    db.add(decision)
    db.add(
        AuditLog(
            user_id=scope.user.id,
            branch_id=scope.branch_id,
            action=f"PRODUCTION_{body.status}",
            resource=f"machine:{machine.id}",
            details=json.dumps(
                {
                    "machine": machine.model_code,
                    "recommended_qty": recommendation.recommended_production,
                    "decided_qty": decided_qty,
                    "status": body.status,
                },
                default=str,
            ),
        )
    )
    db.commit()
    db.refresh(decision)

    return ProductionDecisionResponse.model_validate(decision)


@router.get("/production/decisions", response_model=List[ProductionDecisionResponse])
def get_production_decisions(
    scope: BranchScope = Depends(get_branch_scope),
    db: Session = Depends(get_db),
):
    """Latest decision per machine within scope."""
    q = db.query(ProductionDecision)
    q = apply_scope(q, ProductionDecision.branch_id, scope)
    latest = {}
    for decision in q.order_by(ProductionDecision.decided_at.desc(), ProductionDecision.id.desc()).all():
        latest.setdefault(decision.machine_id, decision)
    return [ProductionDecisionResponse.model_validate(d) for d in latest.values()]


@router.post("/inventory/stock-requests", response_model=StockRequestResponse)
def create_stock_request(
    body: StockRequestCreate,
    scope: BranchScope = Depends(require_branch_for_write),
    display_name: Optional[str] = Depends(get_display_name),
    db: Session = Depends(get_db),
):
    """Create a stock request in current branch. PM only."""
    if (scope.user.role or "").lower() != UserRole.PRODUCTION_MANAGER.lower():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    component = db.query(Component).filter(Component.id == body.component_id).first()
    if not component:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Component not found")

    request = StockRequest(
        component_id=component.id,
        branch_id=scope.branch_id,
        quantity=body.quantity,
        status="REQUESTED",
        requested_by_email=scope.user.email,
        requested_by_name=display_name or scope.user.full_name,
        requested_at=utcnow(),
    )
    db.add(request)
    db.add(
        AuditLog(
            user_id=scope.user.id,
            branch_id=scope.branch_id,
            action="STOCK_REQUESTED",
            resource=f"component:{component.id}",
            details=f"Requested {body.quantity} of {component.name}",
        )
    )
    db.commit()
    db.refresh(request)

    return StockRequestResponse(
        id=request.id,
        component_id=request.component_id,
        component_name=component.name,
        quantity=request.quantity,
        status=request.status,
        requested_by_email=request.requested_by_email,
        requested_by_name=request.requested_by_name,
        requested_at=request.requested_at,
    )


@router.get("/inventory/stock-requests", response_model=List[StockRequestResponse])
def list_stock_requests(
    component_id: Optional[int] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    scope: BranchScope = Depends(get_branch_scope),
    db: Session = Depends(get_db),
):
    """List stock requests within scope."""
    query = db.query(StockRequest)
    query = apply_scope(query, StockRequest.branch_id, scope)
    if component_id:
        query = query.filter(StockRequest.component_id == component_id)
    rows = query.order_by(StockRequest.requested_at.desc(), StockRequest.id.desc()).limit(limit).all()
    return [
        StockRequestResponse(
            id=r.id,
            component_id=r.component_id,
            component_name=r.component.name if r.component else "",
            quantity=r.quantity,
            status=r.status,
            requested_by_email=r.requested_by_email,
            requested_by_name=r.requested_by_name,
            requested_at=r.requested_at,
        )
        for r in rows
    ]


@router.get("/inventory/movements", response_model=List[StockMovementResponse])
def list_stock_movements(
    item_type: Optional[str] = Query(None, pattern="^(machine|component)$"),
    item_id: Optional[int] = Query(None, ge=1),
    movement_type: Optional[str] = Query(None, max_length=30),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    scope: BranchScope = Depends(get_branch_scope),
    db: Session = Depends(get_db),
):
    """Append-only stock ledger within scope (branch-scoped for PM, filterable for ADMIN)."""
    query = db.query(StockMovement)
    query = apply_scope(query, StockMovement.branch_id, scope)
    if item_type:
        query = query.filter(StockMovement.item_type == item_type)
    if item_id:
        query = query.filter(StockMovement.item_id == item_id)
    if movement_type:
        query = query.filter(StockMovement.movement_type == movement_type)
    if start_date:
        query = query.filter(func.date(StockMovement.occurred_at) >= start_date)
    if end_date:
        query = query.filter(func.date(StockMovement.occurred_at) <= end_date)

    rows = (
        query.order_by(StockMovement.occurred_at.desc(), StockMovement.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    if not rows:
        return []

    branch_map = _branch_lookup(db)
    item_names = {}
    machine_ids = {r.item_id for r in rows if r.item_type == "machine"}
    component_ids = {r.item_id for r in rows if r.item_type == "component"}
    if machine_ids:
        for m in db.query(Machine).filter(Machine.id.in_(machine_ids)).all():
            item_names[("machine", m.id)] = f"{m.model_code} - {m.name}"
    if component_ids:
        for c in db.query(Component).filter(Component.id.in_(component_ids)).all():
            item_names[("component", c.id)] = c.name

    return [_movement_response(r, branch_map, item_names) for r in rows]


@router.post(
    "/inventory/transfers",
    response_model=StockTransferResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_stock_transfer(
    body: StockTransferCreate,
    current_user=Depends(require_role([UserRole.ADMIN])),
    display_name: Optional[str] = Depends(get_display_name),
    db: Session = Depends(get_db),
):
    """Move stock between branches atomically (ADMIN only, two ledger rows, no in-transit state)."""
    branch_ids = {body.from_branch_id, body.to_branch_id}
    branches = {
        b.id: b for b in db.query(Branch).filter(Branch.id.in_(branch_ids)).all()
    }
    for branch_id in branch_ids:
        branch = branches.get(branch_id)
        if branch is None or not branch.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Both source and destination branches must exist and be active.",
            )

    try:
        out_movement, in_movement = transfer_stock(
            db,
            item_type=body.item_type,
            item_id=body.item_id,
            from_branch_id=body.from_branch_id,
            to_branch_id=body.to_branch_id,
            quantity=body.quantity,
            user=current_user,
            reason=body.reason,
            performed_by_name=display_name,
        )
    except UnknownItemError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InsufficientStockError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except InvalidStockChangeError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc

    db.add(
        AuditLog(
            user_id=current_user.id,
            branch_id=body.from_branch_id,
            action="STOCK_TRANSFER",
            resource=f"{body.item_type}:{body.item_id}",
            details=json.dumps(
                {
                    "item_type": body.item_type,
                    "item_id": body.item_id,
                    "from_branch_id": body.from_branch_id,
                    "to_branch_id": body.to_branch_id,
                    "quantity": body.quantity,
                    "reason": body.reason,
                },
                default=str,
            ),
        )
    )
    bump_data_version(db)
    db.commit()
    invalidate_data_cache()

    branch_map = _branch_lookup(db)
    if body.item_type == "machine":
        machine = db.query(Machine).filter(Machine.id == body.item_id).first()
        item_name = f"{machine.model_code} - {machine.name}" if machine else f"#{body.item_id}"
    else:
        component = db.query(Component).filter(Component.id == body.item_id).first()
        item_name = component.name if component else f"#{body.item_id}"
    item_names = {(body.item_type, body.item_id): item_name}

    from_code = branches[body.from_branch_id].code
    to_code = branches[body.to_branch_id].code
    return StockTransferResponse(
        message=f"Transferred {body.quantity} x {item_name} from {from_code} to {to_code}.",
        out_movement=_movement_response(out_movement, branch_map, item_names),
        in_movement=_movement_response(in_movement, branch_map, item_names),
    )
