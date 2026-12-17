from typing import Optional, List
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func, desc
from math import ceil

from app.database import get_db
from app.models.audit import AuditLog
from app.models.order import Order
from app.models.machine import Machine
from app.models.region import Region
from app.models.customer_segment import CustomerSegment
from app.models.user import UserRole
from app.schemas.order import OrderResponse, OrderCreate, RegionalSummary, SegmentSummary
from app.schemas.common import PaginatedResponse
from app.services.data_version import bump_data_version, invalidate_data_cache
from app.utils.branch_scope import BranchScope, apply_scope, get_branch_scope, require_branch_for_write

router = APIRouter(prefix="/orders", tags=["Orders & Demand"])


@router.get("", response_model=PaginatedResponse[OrderResponse])
def list_orders(
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=100),
    machine_id: Optional[int] = Query(None),
    region_id: Optional[int] = Query(None),
    segment_id: Optional[int] = Query(None),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    scope: BranchScope = Depends(get_branch_scope),
    db: Session = Depends(get_db),
):
    """
    List sales orders with pagination and server-derived branch scoping.
    ADMIN: all branches by default, optional ?branch_id filter. PM: own branch only.
    """
    query = db.query(Order).options(
        joinedload(Order.machine),
        joinedload(Order.region),
        joinedload(Order.customer_segment),
        joinedload(Order.branch),
    )
    query = apply_scope(query, Order.branch_id, scope)

    if machine_id:
        query = query.filter(Order.machine_id == machine_id)
    if region_id:
        query = query.filter(Order.region_id == region_id)
    if segment_id:
        query = query.filter(Order.segment_id == segment_id)
    if start_date:
        query = query.filter(Order.order_date >= start_date)
    if end_date:
        query = query.filter(Order.order_date <= end_date)

    total = query.count()
    offset = (page - 1) * per_page
    orders = query.order_by(Order.order_date.desc(), Order.id.desc()).offset(offset).limit(per_page).all()

    items = [
        OrderResponse(
            id=o.id,
            machine_id=o.machine_id,
            machine_code=o.machine.model_code if o.machine else None,
            machine_name=o.machine.name if o.machine else None,
            region_id=o.region_id,
            region_name=o.region.name if o.region else None,
            segment_id=o.segment_id,
            segment_name=o.customer_segment.name if o.customer_segment else None,
            branch_id=o.branch_id,
            branch_name=o.branch.name if getattr(o, "branch", None) else None,
            branch_code=o.branch.code if getattr(o, "branch", None) else None,
            order_date=o.order_date,
            quantity=o.quantity,
            unit_price_at_sale=o.unit_price_at_sale,
            status=o.status,
        )
        for o in orders
    ]

    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        per_page=per_page,
        pages=ceil(total / per_page) if per_page else 1,
    )


@router.get("/regional", response_model=List[RegionalSummary])
def get_regional_analytics(
    months: int = Query(24, ge=1, le=60),
    scope: BranchScope = Depends(get_branch_scope),
    db: Session = Depends(get_db),
):
    """
    Returns aggregated demand and financial metrics broken down by sales region.
    Scoped to the user's branch context (PM own branch, ADMIN filtered/all).
    """
    regions = db.query(Region).order_by(Region.market_weight.desc()).all()
    summaries = []

    for r in regions:
        stats_q = (
            db.query(
                func.count(Order.id).label("total_orders"),
                func.sum(Order.quantity).label("total_units"),
                func.sum(Order.quantity * Order.unit_price_at_sale).label("revenue"),
            )
            .filter(Order.region_id == r.id)
        )
        stats_q = apply_scope(stats_q, Order.branch_id, scope)
        stats = stats_q.first()

        total_orders = stats.total_orders or 0
        total_units = stats.total_units or 0
        revenue = float(stats.revenue or 0.0)

        top_seg_q = (
            db.query(CustomerSegment.name, func.sum(Order.quantity).label("seg_units"))
            .join(Order, Order.segment_id == CustomerSegment.id)
            .filter(Order.region_id == r.id)
        )
        top_seg_q = apply_scope(top_seg_q, Order.branch_id, scope)
        top_seg_row = (
            top_seg_q.group_by(CustomerSegment.name).order_by(desc("seg_units")).first()
        )
        top_segment = top_seg_row[0] if top_seg_row else "Hotels"

        forecast_demand = int(round(total_units * 0.25 * (1 + r.historical_growth_pct / 100)))

        summaries.append(
            RegionalSummary(
                region_id=r.id,
                region=r.name,
                short_name=r.short_name or r.name.split()[0],
                weight=r.market_weight,
                total_orders=total_orders,
                total_units=total_units,
                revenue=revenue,
                growth_pct=r.historical_growth_pct,
                top_segment=top_segment,
                forecast_demand=forecast_demand,
            )
        )

    return summaries


@router.get("/segments", response_model=List[SegmentSummary])
def get_segment_analytics(
    months: int = Query(24, ge=1, le=60),
    scope: BranchScope = Depends(get_branch_scope),
    db: Session = Depends(get_db),
):
    """
    Returns aggregated demand metrics broken down by customer vertical.
    Scoped to the user's branch context.
    """
    segments = db.query(CustomerSegment).order_by(CustomerSegment.market_weight.desc()).all()
    results = []

    for s in segments:
        stats_q = (
            db.query(
                func.sum(Order.quantity).label("total_units"),
                func.sum(Order.quantity * Order.unit_price_at_sale).label("revenue"),
            )
            .filter(Order.segment_id == s.id)
        )
        stats_q = apply_scope(stats_q, Order.branch_id, scope)
        stats = stats_q.first()

        total_units = stats.total_units or 0
        revenue = float(stats.revenue or 0.0)

        results.append(
            SegmentSummary(
                segment_id=s.id,
                name=s.name,
                total_units=total_units,
                revenue=revenue,
                growth_pct=s.growth_pct,
                color=s.color_hex,
            )
        )

    return results


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def create_order(
    body: OrderCreate,
    scope: BranchScope = Depends(require_branch_for_write),
    db: Session = Depends(get_db),
):
    """
    Create a new sales order in the current (server-derived) branch.
    Production Manager only acts on own branch; ADMIN must select a branch context.
    """
    if (scope.user.role or "").lower() != UserRole.PRODUCTION_MANAGER.lower():
        # Preserve existing permission intent: only PM creates operational orders.
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    machine = db.query(Machine).filter(Machine.id == body.machine_id).first()
    if not machine:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Machine not found")

    order = Order(
        machine_id=body.machine_id,
        region_id=body.region_id,
        segment_id=body.segment_id,
        branch_id=scope.branch_id,
        order_date=body.order_date,
        quantity=body.quantity,
        unit_price_at_sale=body.unit_price_at_sale,
        status=body.status,
    )
    db.add(order)
    db.add(
        AuditLog(
            user_id=scope.user.id,
            branch_id=scope.branch_id,
            action="ORDER_CREATE",
            resource=f"machine:{machine.id}",
            details=f"Created order qty={order.quantity} on {order.order_date}",
        )
    )
    bump_data_version(db)
    db.commit()
    invalidate_data_cache()
    db.refresh(order)

    return OrderResponse(
        id=order.id,
        machine_id=order.machine_id,
        machine_code=machine.model_code,
        machine_name=machine.name,
        region_id=order.region_id,
        region_name=order.region.name if order.region else None,
        segment_id=order.segment_id,
        segment_name=order.customer_segment.name if order.customer_segment else None,
        branch_id=order.branch_id,
        branch_name=order.branch.name if getattr(order, "branch", None) else None,
        branch_code=order.branch.code if getattr(order, "branch", None) else None,
        order_date=order.order_date,
        quantity=order.quantity,
        unit_price_at_sale=order.unit_price_at_sale,
        status=order.status,
    )
