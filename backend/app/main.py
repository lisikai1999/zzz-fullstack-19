from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import List
from datetime import datetime, timedelta
import numpy as np

from .database import engine, get_db, Base
from .models import SKU, Warehouse, Inventory, OutboundHistory, WarehouseLevel
from .schemas import (
    SKUCreate, SKUResponse, WarehouseCreate, WarehouseResponse,
    InventoryCreate, InventoryResponse, OutboundCreate, OutboundResponse,
    ReplenishmentSuggestion, InventoryMetrics, SimulationParams,
    SimulationResult, DashboardItem
)
from .engine import (
    compute_replenishment, aggregate_child_demand, forecast_demand,
    calculate_turnover_rate, calculate_stockout_rate, calculate_holding_cost,
    estimate_avg_inventory, compute_historical_stockout_rate,
    simulate_inventory_forward
)

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Inventory Optimization System", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/skus", response_model=List[SKUResponse])
def list_skus(db: Session = Depends(get_db)):
    return db.query(SKU).all()


@app.post("/api/skus", response_model=SKUResponse)
def create_sku(sku: SKUCreate, db: Session = Depends(get_db)):
    db_sku = SKU(**sku.model_dump())
    db.add(db_sku)
    db.commit()
    db.refresh(db_sku)
    return db_sku


@app.get("/api/warehouses", response_model=List[WarehouseResponse])
def list_warehouses(db: Session = Depends(get_db)):
    return db.query(Warehouse).all()


@app.post("/api/warehouses", response_model=WarehouseResponse)
def create_warehouse(wh: WarehouseCreate, db: Session = Depends(get_db)):
    db_wh = Warehouse(**wh.model_dump())
    db.add(db_wh)
    db.commit()
    db.refresh(db_wh)
    return db_wh


@app.get("/api/inventory", response_model=List[InventoryResponse])
def list_inventory(warehouse_id: int = None, db: Session = Depends(get_db)):
    q = db.query(Inventory)
    if warehouse_id:
        q = q.filter(Inventory.warehouse_id == warehouse_id)
    return q.all()


@app.post("/api/inventory", response_model=InventoryResponse)
def create_inventory(inv: InventoryCreate, db: Session = Depends(get_db)):
    db_inv = Inventory(**inv.model_dump())
    db.add(db_inv)
    db.commit()
    db.refresh(db_inv)
    return db_inv


@app.put("/api/inventory/{inv_id}", response_model=InventoryResponse)
def update_inventory(inv_id: int, inv: InventoryCreate, db: Session = Depends(get_db)):
    db_inv = db.query(Inventory).filter(Inventory.id == inv_id).first()
    if not db_inv:
        raise HTTPException(status_code=404, detail="Inventory record not found")
    for key, val in inv.model_dump().items():
        setattr(db_inv, key, val)
    db.commit()
    db.refresh(db_inv)
    return db_inv


@app.get("/api/outbound", response_model=List[OutboundResponse])
def list_outbound(warehouse_id: int = None, sku_id: int = None, days: int = 90, db: Session = Depends(get_db)):
    q = db.query(OutboundHistory)
    if warehouse_id:
        q = q.filter(OutboundHistory.warehouse_id == warehouse_id)
    if sku_id:
        q = q.filter(OutboundHistory.sku_id == sku_id)
    cutoff = datetime.utcnow() - timedelta(days=days)
    q = q.filter(OutboundHistory.date >= cutoff)
    return q.order_by(OutboundHistory.date.asc()).all()


@app.post("/api/outbound", response_model=OutboundResponse)
def create_outbound(record: OutboundCreate, db: Session = Depends(get_db)):
    db_rec = OutboundHistory(**record.model_dump())
    db.add(db_rec)
    db.commit()
    db.refresh(db_rec)
    return db_rec


def _get_daily_demand(db: Session, warehouse_id: int, sku_id: int, days: int = 90) -> List[float]:
    """
    Get daily outbound quantities over the last N calendar days.
    Fills ALL calendar dates — missing dates get 0 (meaning no outbound recorded,
    which could be zero demand or data gap; the stockout logic distinguishes later).
    """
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


@app.get("/api/replenishment", response_model=List[ReplenishmentSuggestion])
def get_replenishment_suggestions(service_level: float = 0.95, db: Session = Depends(get_db)):
    suggestions = []
    inventories = db.query(Inventory).all()

    for inv in inventories:
        sku = db.query(SKU).filter(SKU.id == inv.sku_id).first()
        wh = db.query(Warehouse).filter(Warehouse.id == inv.warehouse_id).first()
        if not sku or not wh:
            continue

        daily_data = _get_daily_demand(db, inv.warehouse_id, inv.sku_id)

        if wh.level == WarehouseLevel.REGIONAL or wh.level == WarehouseLevel.CENTRAL:
            children = db.query(Warehouse).filter(Warehouse.parent_id == wh.id).all()
            child_demands = []
            for child in children:
                child_daily = _get_daily_demand(db, child.id, inv.sku_id)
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


@app.get("/api/metrics", response_model=List[InventoryMetrics])
def get_metrics(days: int = 30, db: Session = Depends(get_db)):
    metrics = []
    inventories = db.query(Inventory).all()

    for inv in inventories:
        sku = db.query(SKU).filter(SKU.id == inv.sku_id).first()
        wh = db.query(Warehouse).filter(Warehouse.id == inv.warehouse_id).first()
        if not sku or not wh:
            continue

        daily_data = _get_daily_demand(db, inv.warehouse_id, inv.sku_id, days=days)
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


@app.post("/api/simulate", response_model=SimulationResult)
def simulate(params: SimulationParams, db: Session = Depends(get_db)):
    suggestions = []
    total_holding = 0.0
    stockout_rates = []
    total_ss_value = 0.0

    inventories = db.query(Inventory).all()

    for inv in inventories:
        sku = db.query(SKU).filter(SKU.id == inv.sku_id).first()
        wh = db.query(Warehouse).filter(Warehouse.id == inv.warehouse_id).first()
        if not sku or not wh:
            continue

        daily_data = _get_daily_demand(db, inv.warehouse_id, inv.sku_id)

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

        # Monte Carlo: start from ACTUAL current stock, apply proposed (ROP, EOQ) policy
        stockout_rate = simulate_inventory_forward(
            current_stock=inv.quantity,
            avg_daily_demand=avg_daily,
            daily_demand_std=std_daily,
            lead_time_days=lead_time,
            reorder_point=result["rop"],
            order_quantity=result["eoq"],
            horizon_days=90,
            n_simulations=100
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


@app.get("/api/dashboard", response_model=List[DashboardItem])
def get_dashboard(service_level: float = 0.95, db: Session = Depends(get_db)):
    items = []
    inventories = db.query(Inventory).all()

    for inv in inventories:
        sku = db.query(SKU).filter(SKU.id == inv.sku_id).first()
        wh = db.query(Warehouse).filter(Warehouse.id == inv.warehouse_id).first()
        if not sku or not wh:
            continue

        daily_data = _get_daily_demand(db, inv.warehouse_id, inv.sku_id)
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


@app.get("/api/forecast/{warehouse_id}/{sku_id}")
def get_forecast(warehouse_id: int, sku_id: int, horizon: int = 14, db: Session = Depends(get_db)):
    daily_data = _get_daily_demand(db, warehouse_id, sku_id)
    forecasts = forecast_demand(daily_data, horizon_days=horizon)
    return {
        "warehouse_id": warehouse_id,
        "sku_id": sku_id,
        "historical": daily_data[-30:] if len(daily_data) > 30 else daily_data,
        "forecast": [round(f, 2) for f in forecasts]
    }


@app.post("/api/seed")
def seed_data(db: Session = Depends(get_db)):
    """Seed database with sample data for demo purposes."""
    import random

    if db.query(SKU).count() > 0:
        return {"message": "Database already seeded"}

    skus = [
        SKU(code="SKU001", name="矿泉水550ml", category="饮料", unit_cost=1.5, lead_time_days=2, ordering_cost=30),
        SKU(code="SKU002", name="方便面桶装", category="食品", unit_cost=4.0, lead_time_days=3, ordering_cost=50),
        SKU(code="SKU003", name="洗衣液2L", category="日化", unit_cost=18.0, lead_time_days=5, ordering_cost=80),
        SKU(code="SKU004", name="薯片大包", category="零食", unit_cost=6.5, lead_time_days=3, ordering_cost=40),
        SKU(code="SKU005", name="纸巾抽纸", category="日化", unit_cost=3.0, lead_time_days=4, ordering_cost=35),
    ]
    db.add_all(skus)
    db.flush()

    central = Warehouse(code="WH-C01", name="总仓-华东", level=WarehouseLevel.CENTRAL)
    db.add(central)
    db.flush()

    regionals = [
        Warehouse(code="WH-R01", name="区域仓-上海", level=WarehouseLevel.REGIONAL, parent_id=central.id),
        Warehouse(code="WH-R02", name="区域仓-杭州", level=WarehouseLevel.REGIONAL, parent_id=central.id),
    ]
    db.add_all(regionals)
    db.flush()

    stores = [
        Warehouse(code="WH-S01", name="门店-浦东", level=WarehouseLevel.STORE, parent_id=regionals[0].id),
        Warehouse(code="WH-S02", name="门店-徐汇", level=WarehouseLevel.STORE, parent_id=regionals[0].id),
        Warehouse(code="WH-S03", name="门店-西湖", level=WarehouseLevel.STORE, parent_id=regionals[1].id),
    ]
    db.add_all(stores)
    db.flush()

    all_warehouses = [central] + regionals + stores
    capacities = {
        WarehouseLevel.CENTRAL: 5000,
        WarehouseLevel.REGIONAL: 2000,
        WarehouseLevel.STORE: 500,
    }

    for wh in all_warehouses:
        for sku in skus:
            cap = capacities[wh.level]
            qty = random.randint(int(cap * 0.1), int(cap * 0.8))
            db.add(Inventory(sku_id=sku.id, warehouse_id=wh.id, quantity=qty, max_capacity=cap))

    base_demands = {"SKU001": 80, "SKU002": 40, "SKU003": 15, "SKU004": 30, "SKU005": 25}
    now = datetime.utcnow()

    for wh in all_warehouses:
        level_factor = {WarehouseLevel.CENTRAL: 3.0, WarehouseLevel.REGIONAL: 1.5, WarehouseLevel.STORE: 1.0}
        for sku in skus:
            base = base_demands[sku.code] * level_factor[wh.level]
            for day_offset in range(90):
                date = now - timedelta(days=90 - day_offset)
                weekday = date.weekday()
                seasonal = 1.3 if weekday >= 5 else 1.0
                qty = max(1, int(base * seasonal * random.uniform(0.6, 1.4)))
                db.add(OutboundHistory(sku_id=sku.id, warehouse_id=wh.id, quantity=qty, date=date))

    db.commit()
    return {"message": "Database seeded with sample data"}
