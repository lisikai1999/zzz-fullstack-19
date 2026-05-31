"""Tests for the core replenishment engine."""
import pytest
import numpy as np
from app.engine import (
    moving_average,
    seasonal_decompose,
    forecast_demand,
    calculate_safety_stock,
    calculate_rop,
    calculate_eoq,
    aggregate_child_demand,
    calculate_turnover_rate,
    calculate_stockout_rate,
    calculate_holding_cost,
    compute_replenishment,
    estimate_avg_inventory,
    compute_historical_stockout_rate,
    simulate_inventory_forward,
)


class TestMovingAverage:
    def test_basic(self):
        data = [10, 20, 30, 40, 50, 60, 70]
        result = moving_average(data, window=3)
        assert result == pytest.approx(60.0)  # mean of last 3: 50,60,70

    def test_empty(self):
        assert moving_average([]) == 0.0

    def test_short_data(self):
        data = [5, 10]
        assert moving_average(data, window=7) == pytest.approx(7.5)


class TestSafetyStock:
    def test_normal_case(self):
        # Z(0.95) ≈ 1.645, std=10, LT=4 → 1.645 * 10 * 2 = 32.9
        ss = calculate_safety_stock(daily_demand_std=10, lead_time_days=4, service_level=0.95)
        assert ss == pytest.approx(32.9, rel=0.01)

    def test_higher_service_level(self):
        ss_95 = calculate_safety_stock(10, 4, 0.95)
        ss_99 = calculate_safety_stock(10, 4, 0.99)
        assert ss_99 > ss_95

    def test_zero_std(self):
        assert calculate_safety_stock(0, 5, 0.95) == 0.0

    def test_zero_lead_time(self):
        assert calculate_safety_stock(10, 0, 0.95) == 0.0

    def test_longer_lead_time_increases_ss(self):
        ss_short = calculate_safety_stock(10, 2, 0.95)
        ss_long = calculate_safety_stock(10, 8, 0.95)
        assert ss_long > ss_short


class TestROP:
    def test_basic(self):
        # ROP = 20 * 5 + 30 = 130
        rop = calculate_rop(avg_daily_demand=20, lead_time_days=5, safety_stock=30)
        assert rop == pytest.approx(130.0)

    def test_zero_demand(self):
        rop = calculate_rop(0, 5, 10)
        assert rop == pytest.approx(10.0)

    def test_zero_lead_time(self):
        rop = calculate_rop(20, 0, 15)
        assert rop == pytest.approx(15.0)


class TestEOQ:
    def test_classic_formula(self):
        # EOQ = sqrt(2 * 10000 * 100 / 5) = sqrt(400000) ≈ 632.46
        eoq = calculate_eoq(annual_demand=10000, ordering_cost=100, holding_cost_per_unit=5)
        assert eoq == pytest.approx(632.46, rel=0.01)

    def test_zero_demand(self):
        assert calculate_eoq(0, 100, 5) == 0.0

    def test_zero_ordering_cost(self):
        assert calculate_eoq(10000, 0, 5) == 0.0

    def test_zero_holding_cost(self):
        assert calculate_eoq(10000, 100, 0) == 0.0

    def test_higher_demand_larger_eoq(self):
        eoq_low = calculate_eoq(5000, 100, 5)
        eoq_high = calculate_eoq(20000, 100, 5)
        assert eoq_high > eoq_low


class TestDemandAggregation:
    def test_basic_aggregation(self):
        child1 = [10.0, 20.0, 30.0]
        child2 = [5.0, 15.0, 25.0]
        result = aggregate_child_demand([child1, child2], dampening_factor=1.0)
        assert result == pytest.approx([15.0, 35.0, 55.0])

    def test_dampening_smooths(self):
        child1 = [10.0, 50.0, 10.0, 50.0]
        result_full = aggregate_child_demand([child1], dampening_factor=1.0)
        result_damp = aggregate_child_demand([child1], dampening_factor=0.7)
        # Dampened version should have less variance
        assert np.std(result_damp) < np.std(result_full)

    def test_empty_input(self):
        assert aggregate_child_demand([]) == []

    def test_single_child(self):
        data = [10.0, 20.0, 30.0]
        result = aggregate_child_demand([data], dampening_factor=1.0)
        assert result == pytest.approx(data)

    def test_bullwhip_mitigation(self):
        # Simulate variance amplification scenario
        child1 = [100.0, 50.0, 100.0, 50.0, 100.0]
        child2 = [80.0, 120.0, 80.0, 120.0, 80.0]
        raw_sum = [180.0, 170.0, 180.0, 170.0, 180.0]
        dampened = aggregate_child_demand([child1, child2], dampening_factor=0.8)
        assert np.std(dampened) <= np.std(raw_sum)


class TestTurnoverRate:
    def test_normal(self):
        assert calculate_turnover_rate(1000, 200) == pytest.approx(5.0)

    def test_zero_inventory(self):
        assert calculate_turnover_rate(1000, 0) == 0.0

    def test_zero_outbound(self):
        assert calculate_turnover_rate(0, 200) == 0.0


class TestStockoutRate:
    def test_normal(self):
        assert calculate_stockout_rate(3, 30) == pytest.approx(0.1)

    def test_zero_days(self):
        assert calculate_stockout_rate(0, 0) == 0.0

    def test_full_stockout(self):
        assert calculate_stockout_rate(30, 30) == pytest.approx(1.0)


class TestHoldingCost:
    def test_basic(self):
        # 100 units * $10/unit * 0.25 rate = $250
        cost = calculate_holding_cost(100, 10, 0.25)
        assert cost == pytest.approx(250.0)

    def test_zero_inventory(self):
        assert calculate_holding_cost(0, 10, 0.25) == 0.0


class TestComputeReplenishment:
    def test_below_safety_stock(self):
        daily_data = [40.0, 55.0, 60.0, 45.0, 50.0, 65.0, 48.0] * 4
        result = compute_replenishment(
            current_stock=10,
            daily_data=daily_data,
            lead_time_days=3,
            service_level=0.95,
            unit_cost=5.0,
            holding_cost_rate=0.25,
            ordering_cost=50.0
        )
        assert result["urgency"] == "critical"
        assert result["suggested_qty"] > 0

    def test_below_rop(self):
        daily_data = [15.0, 22.0, 18.0, 25.0, 20.0, 28.0, 19.0] * 4
        result = compute_replenishment(
            current_stock=80,
            daily_data=daily_data,
            lead_time_days=5,
            service_level=0.95,
            unit_cost=5.0,
            holding_cost_rate=0.25,
            ordering_cost=50.0
        )
        assert result["urgency"] == "warning"
        assert result["suggested_qty"] > 0

    def test_well_stocked(self):
        daily_data = [10.0] * 30
        result = compute_replenishment(
            current_stock=500,
            daily_data=daily_data,
            lead_time_days=3,
            service_level=0.95,
            unit_cost=5.0,
            holding_cost_rate=0.25,
            ordering_cost=50.0
        )
        assert result["urgency"] == "normal"
        assert result["suggested_qty"] == 0

    def test_empty_data(self):
        result = compute_replenishment(
            current_stock=100,
            daily_data=[],
            lead_time_days=3,
            service_level=0.95,
            unit_cost=5.0,
            holding_cost_rate=0.25,
            ordering_cost=50.0
        )
        assert result["urgency"] == "normal"
        assert result["suggested_qty"] == 0

    def test_lead_time_boundary_one_day(self):
        daily_data = [30.0] * 14
        result = compute_replenishment(
            current_stock=25,
            daily_data=daily_data,
            lead_time_days=1,
            service_level=0.95,
            unit_cost=5.0,
            holding_cost_rate=0.25,
            ordering_cost=50.0
        )
        assert result["rop"] == pytest.approx(30.0, rel=0.01)

    def test_lead_time_boundary_large(self):
        daily_data = [15.0, 22.0, 18.0, 25.0, 20.0, 28.0, 19.0] * 4
        result_short = compute_replenishment(100, daily_data, 2, 0.95, 5.0, 0.25, 50.0)
        result_long = compute_replenishment(100, daily_data, 14, 0.95, 5.0, 0.25, 50.0)
        assert result_long["rop"] > result_short["rop"]
        assert result_long["safety_stock"] > result_short["safety_stock"]


class TestForecastDemand:
    def test_basic_forecast(self):
        data = [10.0] * 28
        forecasts = forecast_demand(data, horizon_days=7)
        assert len(forecasts) == 7
        for f in forecasts:
            assert f == pytest.approx(10.0, rel=0.1)

    def test_empty_data(self):
        forecasts = forecast_demand([], horizon_days=7)
        assert forecasts == [0.0] * 7

    def test_seasonal_pattern(self):
        # Weekday=10, weekend=20 pattern
        data = []
        for week in range(8):
            data.extend([10, 10, 10, 10, 10, 20, 20])
        forecasts = forecast_demand(data, horizon_days=7, period=7)
        assert len(forecasts) == 7
        # Should capture that some days are higher
        assert max(forecasts) > min(forecasts)


class TestReconstructInventory:
    def test_avg_inventory_basic(self):
        # current=100, outbound=[20,30,10] over 3 days → total_out=60
        # peak = 100+60=160, avg = (160+100)/2 = 130
        avg = estimate_avg_inventory(100, [20.0, 30.0, 10.0], 3)
        assert avg == pytest.approx(130.0)

    def test_no_outbound(self):
        avg = estimate_avg_inventory(100, [0.0, 0.0, 0.0], 3)
        assert avg == pytest.approx(100.0)

    def test_zero_days(self):
        avg = estimate_avg_inventory(50, [10.0], 0)
        assert avg == pytest.approx(50.0)

    def test_high_outbound_gives_higher_avg(self):
        avg_low = estimate_avg_inventory(100, [10.0] * 30, 30)
        avg_high = estimate_avg_inventory(100, [50.0] * 30, 30)
        assert avg_high > avg_low


class TestHistoricalStockoutRate:
    def test_consistent_demand_no_gaps(self):
        # Product sells ~50/day reliably, no zero days → no stockout
        daily = [48.0, 52.0, 50.0, 55.0, 47.0, 51.0, 49.0] * 4
        rate = compute_historical_stockout_rate(daily, avg_daily_demand=50.0, daily_demand_std=3.0)
        assert rate == 0.0

    def test_clear_stockout_pattern(self):
        # Product normally sells 50/day, then 5 consecutive days of zero → stockout
        daily = [50.0, 48.0, 52.0, 50.0, 0.0, 0.0, 0.0, 0.0, 0.0, 55.0, 52.0]
        rate = compute_historical_stockout_rate(daily, avg_daily_demand=45.0, daily_demand_std=5.0)
        assert rate > 0

    def test_zero_demand_product_no_false_positive(self):
        # Product with very low/zero expected demand → zeros are not stockouts
        daily = [0.0, 0.0, 0.0, 0.0, 0.0]
        rate = compute_historical_stockout_rate(daily, avg_daily_demand=0.0, daily_demand_std=0.0)
        assert rate == 0.0

    def test_distinguishes_single_zero_from_run(self):
        # Single zero on a moderate-demand product vs multi-day run
        single = [20.0, 20.0, 0.0, 20.0, 20.0, 20.0, 20.0, 20.0, 20.0, 20.0]
        run = [20.0, 20.0, 0.0, 0.0, 0.0, 20.0, 20.0, 20.0, 20.0, 20.0]
        rate_single = compute_historical_stockout_rate(single, avg_daily_demand=18.0, daily_demand_std=4.0)
        rate_run = compute_historical_stockout_rate(run, avg_daily_demand=18.0, daily_demand_std=4.0)
        # Multi-day run is more definitively a stockout
        assert rate_run > rate_single

    def test_high_variance_product_tolerates_zeros(self):
        # Product with high std relative to mean → zeros more likely to be genuine
        daily = [30.0, 0.0, 45.0, 5.0, 0.0, 60.0, 10.0]
        rate_high_var = compute_historical_stockout_rate(daily, avg_daily_demand=20.0, daily_demand_std=20.0)
        rate_low_var = compute_historical_stockout_rate(daily, avg_daily_demand=20.0, daily_demand_std=2.0)
        # Low variance product: zeros are suspicious → higher stockout rate
        assert rate_low_var >= rate_high_var


class TestSimulateInventoryForward:
    def test_well_stocked_low_stockout(self):
        # Current stock far above ROP, generous policy → near-zero stockouts
        rate = simulate_inventory_forward(
            current_stock=500,
            avg_daily_demand=20.0,
            daily_demand_std=5.0,
            lead_time_days=3,
            reorder_point=80.0,
            order_quantity=200.0,
            horizon_days=90,
            n_simulations=50
        )
        assert rate < 0.05

    def test_understocked_high_stockout(self):
        # Current stock near zero, high demand, slow replenishment
        rate = simulate_inventory_forward(
            current_stock=5,
            avg_daily_demand=50.0,
            daily_demand_std=10.0,
            lead_time_days=10,
            reorder_point=100.0,
            order_quantity=200.0,
            horizon_days=90,
            n_simulations=50
        )
        assert rate > 0.05

    def test_higher_rop_reduces_stockout(self):
        # Same starting stock, but higher ROP → triggers reorder earlier → fewer stockouts
        rate_low_rop = simulate_inventory_forward(
            current_stock=100,
            avg_daily_demand=20.0,
            daily_demand_std=8.0,
            lead_time_days=5,
            reorder_point=40.0,
            order_quantity=150.0,
            horizon_days=90,
            n_simulations=100
        )
        rate_high_rop = simulate_inventory_forward(
            current_stock=100,
            avg_daily_demand=20.0,
            daily_demand_std=8.0,
            lead_time_days=5,
            reorder_point=120.0,
            order_quantity=150.0,
            horizon_days=90,
            n_simulations=100
        )
        assert rate_high_rop <= rate_low_rop

    def test_zero_demand(self):
        rate = simulate_inventory_forward(
            current_stock=100,
            avg_daily_demand=0.0,
            daily_demand_std=0.0,
            lead_time_days=3,
            reorder_point=20.0,
            order_quantity=50.0
        )
        assert rate == 0.0

    def test_longer_lead_time_increases_risk(self):
        rate_short = simulate_inventory_forward(
            current_stock=80,
            avg_daily_demand=20.0,
            daily_demand_std=8.0,
            lead_time_days=2,
            reorder_point=50.0,
            order_quantity=100.0,
            horizon_days=90,
            n_simulations=100
        )
        rate_long = simulate_inventory_forward(
            current_stock=80,
            avg_daily_demand=20.0,
            daily_demand_std=8.0,
            lead_time_days=12,
            reorder_point=50.0,
            order_quantity=100.0,
            horizon_days=90,
            n_simulations=100
        )
        assert rate_long >= rate_short

    def test_demand_multiplier_effect(self):
        # Higher demand with same policy → more stockouts
        rate_normal = simulate_inventory_forward(
            current_stock=100,
            avg_daily_demand=20.0,
            daily_demand_std=5.0,
            lead_time_days=3,
            reorder_point=70.0,
            order_quantity=100.0,
            horizon_days=90,
            n_simulations=100
        )
        rate_doubled = simulate_inventory_forward(
            current_stock=100,
            avg_daily_demand=40.0,
            daily_demand_std=10.0,
            lead_time_days=3,
            reorder_point=70.0,
            order_quantity=100.0,
            horizon_days=90,
            n_simulations=100
        )
        assert rate_doubled > rate_normal
