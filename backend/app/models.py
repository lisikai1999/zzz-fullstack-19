from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Enum as SAEnum
from sqlalchemy.orm import relationship
from datetime import datetime
import enum

from .database import Base


class WarehouseLevel(str, enum.Enum):
    CENTRAL = "central"
    REGIONAL = "regional"
    STORE = "store"


class SKU(Base):
    __tablename__ = "skus"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=False)
    category = Column(String, default="")
    unit_cost = Column(Float, default=0.0)
    holding_cost_rate = Column(Float, default=0.25)
    ordering_cost = Column(Float, default=50.0)
    lead_time_days = Column(Integer, default=3)
    created_at = Column(DateTime, default=datetime.utcnow)

    inventory_records = relationship("Inventory", back_populates="sku")
    history_records = relationship("OutboundHistory", back_populates="sku")


class Warehouse(Base):
    __tablename__ = "warehouses"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=False)
    level = Column(SAEnum(WarehouseLevel), nullable=False)
    parent_id = Column(Integer, ForeignKey("warehouses.id"), nullable=True)

    parent = relationship("Warehouse", remote_side=[id], backref="children")
    inventory_records = relationship("Inventory", back_populates="warehouse")
    history_records = relationship("OutboundHistory", back_populates="warehouse")


class Inventory(Base):
    __tablename__ = "inventory"

    id = Column(Integer, primary_key=True, index=True)
    sku_id = Column(Integer, ForeignKey("skus.id"), nullable=False)
    warehouse_id = Column(Integer, ForeignKey("warehouses.id"), nullable=False)
    quantity = Column(Integer, default=0)
    max_capacity = Column(Integer, default=1000)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    sku = relationship("SKU", back_populates="inventory_records")
    warehouse = relationship("Warehouse", back_populates="inventory_records")


class OutboundHistory(Base):
    __tablename__ = "outbound_history"

    id = Column(Integer, primary_key=True, index=True)
    sku_id = Column(Integer, ForeignKey("skus.id"), nullable=False)
    warehouse_id = Column(Integer, ForeignKey("warehouses.id"), nullable=False)
    quantity = Column(Integer, nullable=False)
    date = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    sku = relationship("SKU", back_populates="history_records")
    warehouse = relationship("Warehouse", back_populates="history_records")
