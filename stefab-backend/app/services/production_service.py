from datetime import date
from typing import List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.forecast import ForecastResult
from app.models.inventory import BOMItem, Component, ComponentStock, InventoryLevel
from app.models.machine import Machine
from app.models.operations import ProductionDecision, StockRequest
from app.schemas.inventory import ComponentResponse, ProductionRecommendation
from app.schemas.operations import ProductionDecisionSummary
from app.utils.branch_scope import BranchScope, apply_scope


def _latest_inventory_for_machine(db: Session, machine_id: int, scope: Optional[BranchScope]):
    query = db.query(InventoryLevel).filter(InventoryLevel.machine_id == machine_id)
    if scope is not None:
        query = apply_scope(query, InventoryLevel.branch_id, scope)
    # When company-wide (admin, no filter), pick the most recent snapshot overall.
    return query.order_by(InventoryLevel.as_of_date.desc(), InventoryLevel.id.desc()).first()


def generate_production_recommendations(
    db: Session, scope: Optional[BranchScope] = None
) -> List[ProductionRecommendation]:
    """
    Computes AI production recommendations by analyzing branch-scoped inventory and
    company-wide forecasted demand (forecasts are not per-branch).
    """
    machines = db.query(Machine).filter(Machine.is_active == True).all()  # noqa: E712
    recommendations = []

    # Latest decision per machine within scope.
    decisions_query = db.query(ProductionDecision)
    if scope is not None:
        decisions_query = apply_scope(decisions_query, ProductionDecision.branch_id, scope)
    decisions_by_machine = {}
    for decision in decisions_query.order_by(
        ProductionDecision.decided_at.desc(), ProductionDecision.id.desc()
    ).all():
        decisions_by_machine.setdefault(decision.machine_id, decision)

    for machine in machines:
        inventory = _latest_inventory_for_machine(db, machine.id, scope)

        # Branch-scoped view should not fabricate stock; company-wide fallback keeps legacy behavior.
        if inventory is None and scope is not None and scope.branch_id is not None:
            current_stock = 0
            in_production = 0
            safety_stock = 0
        else:
            current_stock = inventory.current_stock if inventory else 8
            in_production = inventory.in_production if inventory else 10
            safety_stock = inventory.safety_stock if inventory else 5

        # Forecasted demand for next 3 months (company-wide by design).
        cur_date = date.today()
        forecast_records = (
            db.query(ForecastResult)
            .filter(
                ForecastResult.machine_id == machine.id,
                ForecastResult.forecast_month >= cur_date,
            )
            .order_by(ForecastResult.forecast_month.asc())
            .limit(3)
            .all()
        )

        if forecast_records:
            forecast_demand = sum(f.predicted_qty for f in forecast_records)
            confidence_pct = round(sum(f.confidence_pct for f in forecast_records) / len(forecast_records), 1)
        else:
            forecast_demand = 45 if "AXS" in machine.model_code or "D" in machine.model_code else 20
            confidence_pct = 94.2

        total_available = current_stock + in_production
        coverage_pct = round((total_available / max(forecast_demand, 1)) * 100, 1)

        if coverage_pct < 50.0:
            action = "Increase Production"
            priority = "Critical"
            gap = forecast_demand + safety_stock - total_available
            recommended_prod = max(gap, 10)
            reason = (
                f"Severe stock deficit ({coverage_pct}% coverage vs 3-month forecast of {forecast_demand} units). "
                f"Immediate batch initiation required to avert order fulfillment bottlenecks."
            )
        elif coverage_pct < 80.0:
            action = "Increase Production"
            priority = "High"
            gap = forecast_demand + safety_stock - total_available
            recommended_prod = max(gap, 5)
            reason = (
                f"Inventory coverage at {coverage_pct}% is below the 80% safe buffer. "
                f"Upcoming seasonal procurement cycles in hospitality indicate an impending shortage."
            )
        elif coverage_pct <= 120.0:
            action = "Maintain"
            priority = "Medium"
            recommended_prod = max(0, int(round(forecast_demand / 3)))
            reason = (
                f"Optimal supply balance ({coverage_pct}% coverage). "
                f"Current pipeline of {in_production} units adequately buffers the {forecast_demand} projected quarterly demand."
            )
        else:
            action = "Reduce Production"
            priority = "Low"
            recommended_prod = 0
            reason = (
                f"Over-coverage detected ({coverage_pct}%). Existing stock of {current_stock} units "
                f"exceeds quarterly demand. Reallocate assembly line capacity to high-demand models."
            )

        bom_records = db.query(BOMItem).filter(BOMItem.machine_id == machine.id).all()
        component_names = []
        for b in bom_records:
            if b.component:
                component_names.append(f"{b.component.name} ({b.qty_per_unit}/unit)")
        if not component_names:
            component_names = ["Electric Motors", "Steel Sheets", "Bearings", "Electrical Panels"]

        cat_name = machine.category.name if machine.category else "Machinery"
        decision = decisions_by_machine.get(machine.id)

        recommendations.append(
            ProductionRecommendation(
                machine_id=machine.id,
                machine_code=machine.model_code,
                machine_name=machine.name,
                category=cat_name,
                current_stock=current_stock,
                in_production=in_production,
                safety_stock=safety_stock,
                forecast_demand=forecast_demand,
                recommended_production=recommended_prod,
                coverage_pct=coverage_pct,
                action=action,
                priority=priority,
                confidence_pct=confidence_pct,
                reason=reason,
                required_components=component_names[:4],
                lead_time_days=machine.lead_time_days,
                decision=(
                    ProductionDecisionSummary.model_validate(decision)
                    if decision is not None
                    else None
                ),
            )
        )

    return recommendations


def get_components_status(db: Session, scope: Optional[BranchScope] = None) -> List[ComponentResponse]:
    """
    Returns component inventory status and reorder warnings, scoped by branch when provided.
    """
    components = db.query(Component).all()
    if not components:
        return []

    comp_ids = [c.id for c in components]

    latest_stock_q = db.query(
        ComponentStock.component_id.label("component_id"),
        func.max(ComponentStock.as_of_date).label("max_date"),
    ).filter(ComponentStock.component_id.in_(comp_ids))
    if scope is not None:
        latest_stock_q = apply_scope(latest_stock_q, ComponentStock.branch_id, scope)
    latest_stock_subq = latest_stock_q.group_by(ComponentStock.component_id).subquery()

    stocks_query = db.query(ComponentStock).join(
        latest_stock_subq,
        (ComponentStock.component_id == latest_stock_subq.c.component_id)
        & (ComponentStock.as_of_date == latest_stock_subq.c.max_date),
    )
    if scope is not None:
        stocks_query = apply_scope(stocks_query, ComponentStock.branch_id, scope)
    latest_stocks = stocks_query.all()

    stock_by_component = {}
    for rec in latest_stocks:
        stock_by_component.setdefault(rec.component_id, rec)

    requests_query = db.query(StockRequest).filter(StockRequest.component_id.in_(comp_ids))
    if scope is not None:
        requests_query = apply_scope(requests_query, StockRequest.branch_id, scope)
    latest_req_rows = requests_query.order_by(
        StockRequest.component_id.asc(), StockRequest.requested_at.desc(), StockRequest.id.desc()
    ).all()
    requests_by_component = {}
    for request in latest_req_rows:
        requests_by_component.setdefault(request.component_id, request)

    results = []
    for comp in components:
        stock_rec = stock_by_component.get(comp.id)
        if stock_rec is None and scope is not None and scope.branch_id is not None:
            current_stock = 0
        else:
            current_stock = stock_rec.current_stock if stock_rec else 100

        days_of_supply = round(current_stock / max(comp.avg_daily_usage, 0.1), 1)
        safe_days = comp.lead_time_days * 1.5
        reorder_needed = days_of_supply < safe_days

        if days_of_supply < comp.lead_time_days:
            status = "Critical Shortage"
        elif reorder_needed:
            status = "Reorder Soon"
        else:
            status = "Normal"

        latest_request = requests_by_component.get(comp.id)
        results.append(
            ComponentResponse(
                id=comp.id,
                name=comp.name,
                unit=comp.unit,
                supplier=comp.supplier,
                unit_cost=comp.unit_cost,
                lead_time_days=comp.lead_time_days,
                current_stock=current_stock,
                avg_daily_usage=comp.avg_daily_usage,
                days_of_supply=days_of_supply,
                reorder_needed=reorder_needed,
                status=status,
                stock_request_status=latest_request.status if latest_request else None,
                stock_request_quantity=latest_request.quantity if latest_request else None,
                stock_requested_by_name=latest_request.requested_by_name if latest_request else None,
                stock_requested_at=latest_request.requested_at if latest_request else None,
            )
        )

    return results
