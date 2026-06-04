from collections import defaultdict

from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import List, Dict, Tuple, Optional
from datetime import datetime, timedelta
import numpy as np

from .models import SKU, Warehouse, Inventory, OutboundHistory, WarehouseLevel
from .schemas import ReplenishmentSuggestion, InventoryMetrics, SimulationResult, SimulationParams, DashboardItem
from .engine import (
    compute_replenishment, aggregate_child_demand, forecast_demand,
    calculate_turnover_rate, calculate_holding_cost,
    estimate_avg_inventory, compute_historical_stockout_rate,
    simulate_inventory_forward
)


def _preload_lookup_maps(db: Session):
    skus = {s.id: s for s in db.query(SKU).all()}
    warehouses = {w.id: w for w in db.query(Warehouse).all()}
    return skus, warehouses


def _batch_load_daily_demand(db: Session, days: int = 90) -> Dict[Tuple[int, int], List[float]]:
    cutoff = datetime.utcnow() - timedelta(days=days)
    records = (
        db.query(
            OutboundHistory.warehouse_id,
            OutboundHistory.sku_id,
            func.date(OutboundHistory.date),
            func.sum(OutboundHistory.quantity)
        )
        .filter(OutboundHistory.date >= cutoff)
        .group_by(OutboundHistory.warehouse_id, OutboundHistory.sku_id, func.date(OutboundHistory.date))
        .all()
    )

    grouped: Dict[Tuple[int, int], Dict[str, float]] = defaultdict(dict)
    for wh_id, sku_id, date_val, qty_sum in records:
        grouped[(wh_id, sku_id)][str(date_val)] = float(qty_sum)

    today = datetime.utcnow().date()
    date_keys = [(today - timedelta(days=days - 1 - i)).isoformat() for i in range(days)]

    result: Dict[Tuple[int, int], List[float]] = {}
    for key, date_map in grouped.items():
        result[key] = [date_map.get(d, 0.0) for d in date_keys]

    return result


def _get_daily_from_batch(
    batch: Dict[Tuple[int, int], List[float]],
    warehouse_id: int,
    sku_id: int,
    days: int = 90
) -> List[float]:
    data = batch.get((warehouse_id, sku_id))
    if data is None:
        return [0.0] * days
    return data


def get_daily_demand(db: Session, warehouse_id: int, sku_id: int, days: int = 90) -> List[float]:
    cutoff = datetime.utcnow() - timedelta(days=days)
    records = (
        db.query(func.date(OutboundHistory.date), func.sum(OutboundHistory.quantity))
        .filter(OutboundHistory.warehouse_id == warehouse_id)
        .filter(OutboundHistory.sku_id == sku_id)
        .filter(OutboundHistory.date >= cutoff)
        .group_by(func.date(OutboundHistory.date))
        .all()
    )

    date_map = {}
    for r in records:
        date_key = str(r[0])
        date_map[date_key] = float(r[1])

    today = datetime.utcnow().date()
    daily = []
    for i in range(days):
        d = (today - timedelta(days=days - 1 - i)).isoformat()
        daily.append(date_map.get(d, 0.0))

    return daily


def compute_replenishment_suggestions(db: Session, service_level: float = 0.95) -> List[ReplenishmentSuggestion]:
    suggestions = []
    inventories = db.query(Inventory).all()
    skus, warehouses = _preload_lookup_maps(db)
    demand_batch = _batch_load_daily_demand(db, days=90)

    for inv in inventories:
        sku = skus.get(inv.sku_id)
        wh = warehouses.get(inv.warehouse_id)
        if not sku or not wh:
            continue

        daily_data = _get_daily_from_batch(demand_batch, inv.warehouse_id, inv.sku_id)

        if wh.level == WarehouseLevel.REGIONAL or wh.level == WarehouseLevel.CENTRAL:
            children = [w for w in warehouses.values() if w.parent_id == wh.id]
            child_demands = []
            for child in children:
                child_daily = _get_daily_from_batch(demand_batch, child.id, inv.sku_id)
                if child_daily:
                    child_demands.append(child_daily)
            if child_demands:
                aggregated = aggregate_child_demand(child_demands)
                if aggregated:
                    daily_data = aggregated

        result = compute_replenishment(
            current_stock=inv.quantity,
            daily_data=daily_data,
            lead_time_days=sku.lead_time_days,
            service_level=service_level,
            unit_cost=sku.unit_cost,
            holding_cost_rate=sku.holding_cost_rate,
            ordering_cost=sku.ordering_cost
        )

        suggestions.append(ReplenishmentSuggestion(
            warehouse_id=wh.id,
            warehouse_name=wh.name,
            warehouse_level=wh.level.value,
            sku_id=sku.id,
            sku_code=sku.code,
            sku_name=sku.name,
            current_stock=inv.quantity,
            safety_stock=result["safety_stock"],
            reorder_point=result["rop"],
            eoq=result["eoq"],
            avg_daily_demand=result["avg_daily_demand"],
            suggested_order_qty=result["suggested_qty"],
            urgency=result["urgency"]
        ))

    suggestions.sort(key=lambda s: {"critical": 0, "warning": 1, "normal": 2}[s.urgency])
    return suggestions


def compute_metrics(db: Session, days: int = 30) -> List[InventoryMetrics]:
    metrics = []
    inventories = db.query(Inventory).all()
    skus, warehouses = _preload_lookup_maps(db)
    demand_batch = _batch_load_daily_demand(db, days=days)

    for inv in inventories:
        sku = skus.get(inv.sku_id)
        wh = warehouses.get(inv.warehouse_id)
        if not sku or not wh:
            continue

        daily_data = _get_daily_from_batch(demand_batch, inv.warehouse_id, inv.sku_id, days=days)
        total_outbound = sum(daily_data)

        avg_inv = estimate_avg_inventory(
            current_stock=inv.quantity,
            daily_outbound=daily_data,
            total_calendar_days=days
        )

        turnover = calculate_turnover_rate(total_outbound, avg_inv)

        avg_daily = total_outbound / days if days > 0 else 0
        std_daily = float(np.std(daily_data)) if len(daily_data) > 1 else 0.0

        stockout_rate = compute_historical_stockout_rate(
            daily_outbound=daily_data,
            avg_daily_demand=avg_daily,
            daily_demand_std=std_daily
        )

        holding = calculate_holding_cost(avg_inv, sku.unit_cost, sku.holding_cost_rate / 12 * (days / 30))

        dos = inv.quantity / avg_daily if avg_daily > 0 else 999

        metrics.append(InventoryMetrics(
            warehouse_id=wh.id,
            warehouse_name=wh.name,
            sku_id=sku.id,
            sku_code=sku.code,
            turnover_rate=round(turnover, 2),
            stockout_rate=round(stockout_rate, 4),
            holding_cost=round(holding, 2),
            days_of_supply=round(dos, 1)
        ))

    return metrics


def run_simulation(db: Session, params: SimulationParams) -> SimulationResult:
    suggestions = []
    total_holding = 0.0
    stockout_rates = []
    total_ss_value = 0.0

    inventories = db.query(Inventory).all()
    skus, warehouses = _preload_lookup_maps(db)
    demand_batch = _batch_load_daily_demand(db, days=90)

    n_simulations = params.n_simulations
    random_seed = params.random_seed

    for inv in inventories:
        sku = skus.get(inv.sku_id)
        wh = warehouses.get(inv.warehouse_id)
        if not sku or not wh:
            continue

        daily_data = _get_daily_from_batch(demand_batch, inv.warehouse_id, inv.sku_id)

        if params.demand_multiplier != 1.0:
            daily_data = [d * params.demand_multiplier for d in daily_data]

        lead_time = params.lead_time_override if params.lead_time_override else sku.lead_time_days

        result = compute_replenishment(
            current_stock=inv.quantity,
            daily_data=daily_data,
            lead_time_days=lead_time,
            service_level=params.service_level,
            unit_cost=sku.unit_cost,
            holding_cost_rate=sku.holding_cost_rate,
            ordering_cost=sku.ordering_cost
        )

        avg_daily = result["avg_daily_demand"]
        std_daily = float(np.std(daily_data)) if len(daily_data) > 1 else 0.0

        stockout_rate = simulate_inventory_forward(
            current_stock=inv.quantity,
            avg_daily_demand=avg_daily,
            daily_demand_std=std_daily,
            lead_time_days=lead_time,
            reorder_point=result["rop"],
            order_quantity=result["eoq"],
            horizon_days=90,
            n_simulations=n_simulations,
            random_seed=random_seed
        )
        if avg_daily > 0:
            stockout_rates.append(stockout_rate)

        avg_inv_under_policy = result["safety_stock"] + result["eoq"] / 2
        holding = calculate_holding_cost(
            avg_inv_under_policy,
            sku.unit_cost,
            sku.holding_cost_rate
        )
        total_holding += holding
        total_ss_value += result["safety_stock"] * sku.unit_cost

        suggestions.append(ReplenishmentSuggestion(
            warehouse_id=wh.id,
            warehouse_name=wh.name,
            warehouse_level=wh.level.value,
            sku_id=sku.id,
            sku_code=sku.code,
            sku_name=sku.name,
            current_stock=inv.quantity,
            safety_stock=result["safety_stock"],
            reorder_point=result["rop"],
            eoq=result["eoq"],
            avg_daily_demand=result["avg_daily_demand"],
            suggested_order_qty=result["suggested_qty"],
            urgency=result["urgency"]
        ))

    avg_stockout = sum(stockout_rates) / len(stockout_rates) if stockout_rates else 0

    return SimulationResult(
        service_level=params.service_level,
        suggestions=suggestions,
        total_holding_cost=round(total_holding, 2),
        avg_stockout_rate=round(avg_stockout, 4),
        total_safety_stock_value=round(total_ss_value, 2)
    )


def compute_dashboard(db: Session, service_level: float = 0.95) -> List[DashboardItem]:
    items = []
    inventories = db.query(Inventory).all()
    skus, warehouses = _preload_lookup_maps(db)
    demand_batch = _batch_load_daily_demand(db, days=90)

    for inv in inventories:
        sku = skus.get(inv.sku_id)
        wh = warehouses.get(inv.warehouse_id)
        if not sku or not wh:
            continue

        daily_data = _get_daily_from_batch(demand_batch, inv.warehouse_id, inv.sku_id)
        result = compute_replenishment(
            current_stock=inv.quantity,
            daily_data=daily_data,
            lead_time_days=sku.lead_time_days,
            service_level=service_level,
            unit_cost=sku.unit_cost,
            holding_cost_rate=sku.holding_cost_rate,
            ordering_cost=sku.ordering_cost
        )

        utilization = inv.quantity / inv.max_capacity if inv.max_capacity > 0 else 0
        status = result["urgency"]

        items.append(DashboardItem(
            warehouse_id=wh.id,
            warehouse_name=wh.name,
            warehouse_level=wh.level.value,
            sku_id=sku.id,
            sku_code=sku.code,
            sku_name=sku.name,
            current_stock=inv.quantity,
            max_capacity=inv.max_capacity,
            utilization=round(utilization, 3),
            reorder_point=result["rop"],
            status=status
        ))

    return items


def compute_forecast(db: Session, warehouse_id: int, sku_id: int, horizon: int = 14):
    daily_data = get_daily_demand(db, warehouse_id, sku_id)
    forecasts = forecast_demand(daily_data, horizon_days=horizon)
    return {
        "warehouse_id": warehouse_id,
        "sku_id": sku_id,
        "historical": daily_data[-30:] if len(daily_data) > 30 else daily_data,
        "forecast": [round(f, 2) for f in forecasts]
    }
