from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


class SKUCreate(BaseModel):
    code: str
    name: str
    category: str = ""
    unit_cost: float = 0.0
    holding_cost_rate: float = 0.25
    ordering_cost: float = 50.0
    lead_time_days: int = 3


class SKUResponse(SKUCreate):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


class WarehouseCreate(BaseModel):
    code: str
    name: str
    level: str
    parent_id: Optional[int] = None


class WarehouseResponse(WarehouseCreate):
    id: int

    class Config:
        from_attributes = True


class InventoryCreate(BaseModel):
    sku_id: int
    warehouse_id: int
    quantity: int = 0
    max_capacity: int = 1000


class InventoryResponse(InventoryCreate):
    id: int
    updated_at: datetime

    class Config:
        from_attributes = True


class OutboundCreate(BaseModel):
    sku_id: int
    warehouse_id: int
    quantity: int
    date: datetime


class OutboundResponse(OutboundCreate):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


class ReplenishmentSuggestion(BaseModel):
    warehouse_id: int
    warehouse_name: str
    warehouse_level: str
    sku_id: int
    sku_code: str
    sku_name: str
    current_stock: int
    safety_stock: float
    reorder_point: float
    eoq: float
    avg_daily_demand: float
    suggested_order_qty: float
    urgency: str  # "critical", "warning", "normal"


class InventoryMetrics(BaseModel):
    warehouse_id: int
    warehouse_name: str
    sku_id: int
    sku_code: str
    turnover_rate: float
    stockout_rate: float
    holding_cost: float
    days_of_supply: float


class SimulationParams(BaseModel):
    service_level: float = 0.95
    lead_time_override: Optional[int] = None
    demand_multiplier: float = 1.0
    n_simulations: int = 200
    random_seed: Optional[int] = None


class SimulationResult(BaseModel):
    service_level: float
    suggestions: List[ReplenishmentSuggestion]
    total_holding_cost: float
    avg_stockout_rate: float
    total_safety_stock_value: float


class DashboardItem(BaseModel):
    warehouse_id: int
    warehouse_name: str
    warehouse_level: str
    sku_id: int
    sku_code: str
    sku_name: str
    current_stock: int
    max_capacity: int
    utilization: float
    reorder_point: float
    status: str  # "normal", "warning", "critical"
