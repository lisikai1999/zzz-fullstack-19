"""Integration tests for the API endpoints."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app

TEST_DATABASE_URL = "sqlite:///./test_inventory.db"
engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


class TestSKUEndpoints:
    def test_create_and_list(self):
        resp = client.post("/api/skus", json={
            "code": "TEST001", "name": "Test SKU", "category": "test",
            "unit_cost": 10.0, "lead_time_days": 3
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["code"] == "TEST001"

        resp = client.get("/api/skus")
        assert resp.status_code == 200
        assert len(resp.json()) == 1


class TestWarehouseEndpoints:
    def test_create_hierarchy(self):
        resp = client.post("/api/warehouses", json={
            "code": "C01", "name": "Central", "level": "central"
        })
        assert resp.status_code == 200
        central_id = resp.json()["id"]

        resp = client.post("/api/warehouses", json={
            "code": "R01", "name": "Regional", "level": "regional", "parent_id": central_id
        })
        assert resp.status_code == 200
        assert resp.json()["parent_id"] == central_id


class TestReplenishmentEndpoint:
    def test_empty_database(self):
        resp = client.get("/api/replenishment")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_with_data(self):
        client.post("/api/seed")
        resp = client.get("/api/replenishment?service_level=0.95")
        assert resp.status_code == 200
        suggestions = resp.json()
        assert len(suggestions) > 0
        for s in suggestions:
            assert s["urgency"] in ["critical", "warning", "normal"]
            assert s["safety_stock"] >= 0
            assert s["reorder_point"] >= 0


class TestMetricsEndpoint:
    def test_with_seeded_data(self):
        client.post("/api/seed")
        resp = client.get("/api/metrics?days=30")
        assert resp.status_code == 200
        metrics = resp.json()
        assert len(metrics) > 0
        for m in metrics:
            assert m["turnover_rate"] >= 0
            assert 0 <= m["stockout_rate"] <= 1


class TestSimulationEndpoint:
    def test_simulation(self):
        client.post("/api/seed")
        resp = client.post("/api/simulate", json={
            "service_level": 0.99,
            "demand_multiplier": 1.2
        })
        assert resp.status_code == 200
        result = resp.json()
        assert result["service_level"] == 0.99
        assert result["total_holding_cost"] > 0

    def test_service_level_impact(self):
        client.post("/api/seed")
        resp_low = client.post("/api/simulate", json={"service_level": 0.90})
        resp_high = client.post("/api/simulate", json={"service_level": 0.99})
        low = resp_low.json()
        high = resp_high.json()
        assert high["total_safety_stock_value"] > low["total_safety_stock_value"]


class TestDashboardEndpoint:
    def test_dashboard(self):
        client.post("/api/seed")
        resp = client.get("/api/dashboard")
        assert resp.status_code == 200
        items = resp.json()
        assert len(items) > 0
        for item in items:
            assert item["status"] in ["critical", "warning", "normal"]
            assert 0 <= item["utilization"] <= 1


class TestForecastEndpoint:
    def test_forecast(self):
        client.post("/api/seed")
        resp = client.get("/api/forecast/1/1?horizon=7")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["forecast"]) == 7
