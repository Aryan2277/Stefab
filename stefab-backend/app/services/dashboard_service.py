"""Shared, branch-scoped dashboard/report query functions.

These functions are the single source of truth for Dashboard and Reports so both
surfaces show the same numbers for the same scope and date range. Forecasts stay
company-wide by design; stock/orders/decisions are scoped via BranchScope.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.category import Category
from app.models.forecast import ForecastResult
from app.models.inventory import InventoryLevel
from app.models.machine import Machine
from app.models.operations import ProductionDecision
from app.models.order import Order
from app.services.data_version import get_data_version
from app.services.production_service import get_components_status
from app.utils.branch_scope import BranchScope, apply_scope


@dataclass(frozen=True)
class DateWindow:
    start: Optional[date]
    end: Optional[date]
    compare_start: Optional[date]
    compare_end: Optional[date]


def resolve_date_window(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> DateWindow:
    """Resolve a filter window and the immediately preceding comparison window."""
    if start_date and end_date and end_date < start_date:
        start_date, end_date = end_date, start_date

    compare_start = compare_end = None
    if start_date and end_date:
        days = (end_date - start_date).days + 1
        compare_end = start_date - timedelta(days=1)
        compare_start = compare_end - timedelta(days=days - 1)

    return DateWindow(
        start=start_date,
        end=end_date,
        compare_start=compare_start,
        compare_end=compare_end,
    )


def _apply_order_date_filters(query, window: DateWindow, for_comparison: bool = False):
    if for_comparison:
        if window.compare_start:
            query = query.filter(Order.order_date >= window.compare_start)
        if window.compare_end:
            query = query.filter(Order.order_date <= window.compare_end)
    else:
        if window.start:
            query = query.filter(Order.order_date >= window.start)
        if window.end:
            query = query.filter(Order.order_date <= window.end)
    return query


def latest_inventory_rows(db: Session, scope: BranchScope):
    """Latest snapshot per machine inside the caller's scope."""
    latest_ids = (
        db.query(InventoryLevel.id)
        .distinct(InventoryLevel.machine_id)
        .order_by(
            InventoryLevel.machine_id,
            InventoryLevel.as_of_date.desc(),
            InventoryLevel.id.desc(),
        )
    )
    latest_ids = apply_scope(latest_ids, InventoryLevel.branch_id, scope)
    ids = [row[0] for row in latest_ids.all()]
    if not ids:
        return []
    return (
        db.query(InventoryLevel, Machine)
        .join(Machine, InventoryLevel.machine_id == Machine.id)
        .filter(InventoryLevel.id.in_(ids))
        .order_by(Machine.id)
        .all()
    )


def persisted_forecast_by_machine(db: Session, data_version: int) -> Dict[int, List[ForecastResult]]:
    """Future persisted forecasts (company-wide), preferring current data version."""
    today = date.today()
    rows = (
        db.query(ForecastResult)
        .filter(ForecastResult.forecast_month >= today)
        .order_by(ForecastResult.machine_id.asc(), ForecastResult.forecast_month.asc())
        .all()
    )
    current_rows = [row for row in rows if row.data_version == data_version]
    rows = current_rows or rows
    grouped: Dict[int, List[ForecastResult]] = {}
    for row in rows:
        bucket = grouped.setdefault(row.machine_id, [])
        if len(bucket) < 3:
            bucket.append(row)
    return grouped


def _order_aggregates(db: Session, scope: BranchScope, window: DateWindow, for_comparison: bool = False):
    q = apply_scope(db.query(Order), Order.branch_id, scope)
    q = _apply_order_date_filters(q, window, for_comparison=for_comparison)
    total_units = q.with_entities(func.coalesce(func.sum(Order.quantity), 0)).scalar() or 0
    total_sales_val = q.with_entities(
        func.coalesce(func.sum(Order.quantity * Order.unit_price_at_sale), 0)
    ).scalar() or 0
    count = q.count()
    return {
        "order_count": int(count),
        "total_units": int(total_units),
        "total_sales_value": float(total_sales_val),
    }


def _pct_change(current: float, previous: float) -> Optional[float]:
    if previous in (0, 0.0, None):
        return None
    return round(((current - previous) / previous) * 100.0, 1)


def compute_dashboard_payload(
    db: Session,
    scope: BranchScope,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> Dict[str, Any]:
    """Compute the dashboard summary payload (shared with reports)."""
    window = resolve_date_window(start_date, end_date)
    current_user = scope.user
    data_version = get_data_version(db)

    active_machines = db.query(Machine).filter(Machine.is_active == True).all()  # noqa: E712

    # 1. Historical sales by category (branch+date scoped)
    category_sales_q = (
        db.query(Category.name, func.sum(Order.quantity).label("total_qty"))
        .select_from(Machine)
        .join(Category, Machine.category_id == Category.id)
        .join(Order, Machine.id == Order.machine_id)
    )
    category_sales_q = apply_scope(category_sales_q, Order.branch_id, scope)
    category_sales_q = _apply_order_date_filters(category_sales_q, window)
    category_sales = category_sales_q.group_by(Category.name).all()
    category_data = [
        {"name": name, "value": int(qty or 0), "color": "#0F4C81"}
        for name, qty in category_sales
    ]

    # 2. Persisted forecasts (company-wide)
    forecast_by_machine = persisted_forecast_by_machine(db, data_version)

    # 3. Production health from latest branch-scoped inventory snapshot per machine
    health_data = []
    stockout_count = 0
    overproduced_count = 0
    stockout_models = []
    overproduced_models = []
    out_of_stock_models = []
    low_stock_models = []

    inv_levels = latest_inventory_rows(db, scope)
    seen_machines = set()
    for inv, mach in inv_levels:
        if mach.id in seen_machines:
            continue
        seen_machines.add(mach.id)
        forecast_rows = forecast_by_machine.get(mach.id, [])
        forecast_q = sum(row.predicted_qty for row in forecast_rows) if forecast_rows else 50
        coverage = (inv.current_stock + inv.in_production) / (forecast_q or 1)

        if inv.current_stock + inv.in_production <= 0:
            out_of_stock_models.append(mach.model_code)
        elif inv.current_stock <= inv.safety_stock:
            low_stock_models.append(mach.model_code)

        health_status = "optimal"
        if coverage < 0.5:
            health_status = "critical"
            stockout_count += 1
            stockout_models.append(mach.model_code)
        elif coverage > 1.2:
            health_status = "overstocked"
            overproduced_count += 1
            overproduced_models.append(mach.model_code)

        health_data.append(
            {
                "machineId": mach.id,
                "machineCode": mach.model_code,
                "machineName": mach.name,
                "machineCategory": mach.category.name if mach.category else "Machinery",
                "currentStock": inv.current_stock,
                "forecastQ": forecast_q,
                "forecastMonths": len(forecast_rows),
                "leadTime": mach.lead_time_days,
                "inProduction": inv.in_production,
                "status": health_status,
            }
        )

    # 4. Pending production actions = active machines without a decision in scope.
    decided_q = apply_scope(db.query(ProductionDecision.machine_id), ProductionDecision.branch_id, scope)
    decided_machine_ids = {row[0] for row in decided_q.distinct().all()}
    pending_actions = sum(1 for machine in active_machines if machine.id not in decided_machine_ids)

    # 5. Low-stock components (branch-scoped)
    components = get_components_status(db, scope=scope)
    low_stock = [
        {
            "id": comp.id,
            "name": comp.name,
            "unit": comp.unit,
            "supplier": comp.supplier,
            "currentStock": comp.current_stock,
            "daysOfSupply": comp.days_of_supply,
            "leadTimeDays": comp.lead_time_days,
            "status": comp.status,
            "avgDailyUsage": getattr(comp, "avg_daily_usage", 0),
            "unitCost": getattr(comp, "unit_cost", 0),
            "reorderNeeded": getattr(comp, "reorder_needed", False),
        }
        for comp in components
        if comp.reorder_needed
    ]
    low_stock.sort(key=lambda comp: comp["daysOfSupply"])

    # 6. KPIs + comparisons (order KPIs compared to previous period when available)
    cur = _order_aggregates(db, scope, window, for_comparison=False)
    prev = _order_aggregates(db, scope, window, for_comparison=True) if (window.compare_start and window.compare_end) else None
    total_sales_val = cur["total_sales_value"]
    forecasted_units = sum(row.predicted_qty for rows in forecast_by_machine.values() for row in rows)

    def change_for(key: str):
        if not prev:
            return None
        return _pct_change(float(cur[key]), float(prev[key]))

    kpis = {
        "forecastedUnitsNextQuarter": {"value": int(forecasted_units), "change": 0, "sparkline": []},
        "stockoutRiskModels": {"value": stockout_count, "change": 0, "sparkline": [], "models": stockout_models},
        "overproducedModels": {"value": overproduced_count, "change": 0, "sparkline": [], "models": overproduced_models},
        "estimatedCostSavings": {"value": float(total_sales_val) * 0.1, "change": 0, "sparkline": []},
        "totalOrders": {"value": cur["order_count"], "change": change_for("order_count")},
        "totalUnitsSold": {"value": cur["total_units"], "change": change_for("total_units")},
        "totalSalesValue": {"value": float(total_sales_val), "change": change_for("total_sales_value")},
    }

    # 7. Chart data: historical branch+date scoped, forecast company-wide
    monthly: Dict[str, Dict[str, object]] = {}
    historical_monthly_q = db.query(
        func.date_trunc("month", Order.order_date).label("month_dt"),
        func.coalesce(func.sum(Order.quantity), 0).label("qty"),
    )
    historical_monthly_q = apply_scope(historical_monthly_q, Order.branch_id, scope)
    historical_monthly_q = _apply_order_date_filters(historical_monthly_q, window)
    for month_dt, qty in historical_monthly_q.group_by("month_dt").order_by("month_dt").all():
        if not month_dt:
            continue
        dt = month_dt.date() if hasattr(month_dt, "date") else month_dt
        key = dt.strftime("%Y-%m")
        monthly[key] = {"month": dt.strftime("%b-%y"), "Historical": int(qty or 0), "Forecast": None}

    forecast_monthly_rows = db.query(
        func.date_trunc("month", ForecastResult.forecast_month).label("month_dt"),
        func.coalesce(func.sum(ForecastResult.predicted_qty), 0).label("qty"),
    ).filter(ForecastResult.forecast_month >= date.today())
    if data_version is not None:
        current_version_exists = (
            db.query(ForecastResult.id)
            .filter(ForecastResult.forecast_month >= date.today(), ForecastResult.data_version == data_version)
            .first()
        )
        if current_version_exists:
            forecast_monthly_rows = forecast_monthly_rows.filter(ForecastResult.data_version == data_version)
    for month_dt, qty in forecast_monthly_rows.group_by("month_dt").order_by("month_dt").all():
        if not month_dt:
            continue
        dt = month_dt.date() if hasattr(month_dt, "date") else month_dt
        key = dt.strftime("%Y-%m")
        if key not in monthly:
            monthly[key] = {"month": dt.strftime("%b-%y"), "Historical": 0, "Forecast": None}
        monthly[key]["Forecast"] = int(qty or 0)

    chart_data = [monthly[key] for key in sorted(monthly.keys())][-12:]

    comparison = None
    if prev:
        comparison = {
            "period": {"start": window.start.isoformat() if window.start else None, "end": window.end.isoformat() if window.end else None},
            "previousPeriod": {"start": window.compare_start.isoformat() if window.compare_start else None, "end": window.compare_end.isoformat() if window.compare_end else None},
            "current": cur,
            "previous": prev,
            "changePct": {
                "order_count": change_for("order_count"),
                "total_units": change_for("total_units"),
                "total_sales_value": change_for("total_sales_value"),
            },
        }

    return {
        "kpiData": kpis,
        "categoryData": category_data,
        "productionHealth": health_data,
        "inventoryAlerts": {
            "outOfStock": len(out_of_stock_models),
            "lowStock": len(low_stock_models),
            "outOfStockModels": out_of_stock_models,
            "lowStockModels": low_stock_models,
        },
        "chartData": chart_data,
        "dataVersion": data_version,
        "pendingProductionActions": pending_actions,
        "lowStockComponents": low_stock,
        "stockoutModels": stockout_models,
        "overproducedModels": overproduced_models,
        "roleView": current_user.role,
        "branchScopeId": scope.branch_id,
        "isCompanyWide": scope.is_admin and scope.branch_id is None,
        "filters": {
            "startDate": window.start.isoformat() if window.start else None,
            "endDate": window.end.isoformat() if window.end else None,
        },
        "comparison": comparison,
    }
