from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from datetime import datetime, timedelta

from .database import get_db
from .models import SKU, Warehouse, Inventory, OutboundHistory
from .schemas import (
    SKUCreate, SKUResponse, WarehouseCreate, WarehouseResponse,
    InventoryCreate, InventoryResponse, OutboundCreate, OutboundResponse,
    ReplenishmentSuggestion, InventoryMetrics, SimulationParams,
    SimulationResult, DashboardItem
)
from .services import (
    compute_replenishment_suggestions, compute_metrics,
    run_simulation, compute_dashboard, compute_forecast
)
from .seed import seed_database

router = APIRouter(prefix="/api")


@router.get("/skus", response_model=List[SKUResponse])
def list_skus(db: Session = Depends(get_db)):
    return db.query(SKU).all()


@router.post("/skus", response_model=SKUResponse)
def create_sku(sku: SKUCreate, db: Session = Depends(get_db)):
    db_sku = SKU(**sku.model_dump())
    db.add(db_sku)
    db.commit()
    db.refresh(db_sku)
    return db_sku


@router.get("/warehouses", response_model=List[WarehouseResponse])
def list_warehouses(db: Session = Depends(get_db)):
    return db.query(Warehouse).all()


@router.post("/warehouses", response_model=WarehouseResponse)
def create_warehouse(wh: WarehouseCreate, db: Session = Depends(get_db)):
    db_wh = Warehouse(**wh.model_dump())
    db.add(db_wh)
    db.commit()
    db.refresh(db_wh)
    return db_wh


@router.get("/inventory", response_model=List[InventoryResponse])
def list_inventory(warehouse_id: int = None, db: Session = Depends(get_db)):
    q = db.query(Inventory)
    if warehouse_id:
        q = q.filter(Inventory.warehouse_id == warehouse_id)
    return q.all()


@router.post("/inventory", response_model=InventoryResponse)
def create_inventory(inv: InventoryCreate, db: Session = Depends(get_db)):
    db_inv = Inventory(**inv.model_dump())
    db.add(db_inv)
    db.commit()
    db.refresh(db_inv)
    return db_inv


@router.put("/inventory/{inv_id}", response_model=InventoryResponse)
def update_inventory(inv_id: int, inv: InventoryCreate, db: Session = Depends(get_db)):
    db_inv = db.query(Inventory).filter(Inventory.id == inv_id).first()
    if not db_inv:
        raise HTTPException(status_code=404, detail="Inventory record not found")
    for key, val in inv.model_dump().items():
        setattr(db_inv, key, val)
    db.commit()
    db.refresh(db_inv)
    return db_inv


@router.get("/outbound", response_model=List[OutboundResponse])
def list_outbound(warehouse_id: int = None, sku_id: int = None, days: int = 90, db: Session = Depends(get_db)):
    q = db.query(OutboundHistory)
    if warehouse_id:
        q = q.filter(OutboundHistory.warehouse_id == warehouse_id)
    if sku_id:
        q = q.filter(OutboundHistory.sku_id == sku_id)
    cutoff = datetime.utcnow() - timedelta(days=days)
    q = q.filter(OutboundHistory.date >= cutoff)
    return q.order_by(OutboundHistory.date.asc()).all()


@router.post("/outbound", response_model=OutboundResponse)
def create_outbound(record: OutboundCreate, db: Session = Depends(get_db)):
    db_rec = OutboundHistory(**record.model_dump())
    db.add(db_rec)
    db.commit()
    db.refresh(db_rec)
    return db_rec


@router.get("/replenishment", response_model=List[ReplenishmentSuggestion])
def get_replenishment_suggestions(service_level: float = 0.95, db: Session = Depends(get_db)):
    return compute_replenishment_suggestions(db, service_level)


@router.get("/metrics", response_model=List[InventoryMetrics])
def get_metrics(days: int = 30, db: Session = Depends(get_db)):
    return compute_metrics(db, days)


@router.post("/simulate", response_model=SimulationResult)
def simulate(params: SimulationParams, db: Session = Depends(get_db)):
    return run_simulation(db, params)


@router.get("/dashboard", response_model=List[DashboardItem])
def get_dashboard(service_level: float = 0.95, db: Session = Depends(get_db)):
    return compute_dashboard(db, service_level)


@router.get("/forecast/{warehouse_id}/{sku_id}")
def get_forecast(warehouse_id: int, sku_id: int, horizon: int = 14, db: Session = Depends(get_db)):
    return compute_forecast(db, warehouse_id, sku_id, horizon)


@router.post("/seed")
def seed_data(db: Session = Depends(get_db)):
    return seed_database(db)
