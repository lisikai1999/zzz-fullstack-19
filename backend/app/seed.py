from sqlalchemy.orm import Session
from datetime import datetime, timedelta
import random

from .models import SKU, Warehouse, Inventory, OutboundHistory, WarehouseLevel


def seed_database(db: Session) -> dict:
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
