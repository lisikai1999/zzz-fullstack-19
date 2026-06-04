"""
Core replenishment calculation engine.
Implements demand forecasting, safety stock, ROP, EOQ, and multi-level aggregation.
"""
import numpy as np
from scipy import stats
from typing import List, Dict, Tuple
from datetime import datetime, timedelta


def moving_average(data: List[float], window: int = 7) -> float:
    if not data:
        return 0.0
    if len(data) <= window:
        return np.mean(data)
    return np.mean(data[-window:])


def seasonal_decompose(daily_data: List[float], period: int = 7) -> Tuple[List[float], List[float]]:
    """Simple additive seasonal decomposition. Returns (trend, seasonal_indices)."""
    if len(daily_data) < period * 2:
        return daily_data, [1.0] * period

    n = len(daily_data)
    trend = []
    for i in range(n):
        start = max(0, i - period // 2)
        end = min(n, i + period // 2 + 1)
        trend.append(np.mean(daily_data[start:end]))

    seasonal = [0.0] * period
    counts = [0] * period
    for i in range(n):
        idx = i % period
        if trend[i] != 0:
            seasonal[idx] += daily_data[i] / trend[i]
            counts[idx] += 1

    seasonal_indices = [
        seasonal[i] / counts[i] if counts[i] > 0 else 1.0
        for i in range(period)
    ]

    norm = np.mean(seasonal_indices)
    if norm > 0:
        seasonal_indices = [s / norm for s in seasonal_indices]

    return trend, seasonal_indices


def forecast_demand(daily_data: List[float], horizon_days: int = 7, period: int = 7) -> List[float]:
    """Forecast future daily demand using moving average + seasonality."""
    if not daily_data:
        return [0.0] * horizon_days

    trend, seasonal_indices = seasonal_decompose(daily_data, period)
    base = moving_average(daily_data, window=period)

    forecasts = []
    n = len(daily_data)
    for d in range(horizon_days):
        idx = (n + d) % period
        forecasts.append(base * seasonal_indices[idx])

    return forecasts


def calculate_safety_stock(
    daily_demand_std: float,
    lead_time_days: int,
    service_level: float = 0.95
) -> float:
    """Safety Stock = Z * σ_d * √L"""
    if daily_demand_std <= 0 or lead_time_days <= 0:
        return 0.0
    z = stats.norm.ppf(service_level)
    return z * daily_demand_std * np.sqrt(lead_time_days)


def calculate_rop(
    avg_daily_demand: float,
    lead_time_days: int,
    safety_stock: float
) -> float:
    """ROP = avg_daily_demand * lead_time + safety_stock"""
    return avg_daily_demand * lead_time_days + safety_stock


def calculate_eoq(
    annual_demand: float,
    ordering_cost: float,
    holding_cost_per_unit: float
) -> float:
    """EOQ = √(2DS/H)"""
    if annual_demand <= 0 or ordering_cost <= 0 or holding_cost_per_unit <= 0:
        return 0.0
    return np.sqrt(2 * annual_demand * ordering_cost / holding_cost_per_unit)


def aggregate_child_demand(
    child_demands: List[List[float]],
    dampening_factor: float = 0.9
) -> List[float]:
    """
    Aggregate demand from child warehouses to parent with dampening
    to mitigate bullwhip effect. Dampening smooths the variance amplification.
    """
    if not child_demands:
        return []

    max_len = max(len(d) for d in child_demands)
    aggregated = [0.0] * max_len

    for demand_series in child_demands:
        for i, val in enumerate(demand_series):
            aggregated[i] += val

    smoothed = []
    prev = aggregated[0] if aggregated else 0
    for val in aggregated:
        smoothed_val = dampening_factor * val + (1 - dampening_factor) * prev
        smoothed.append(smoothed_val)
        prev = smoothed_val

    return smoothed


def calculate_turnover_rate(
    total_outbound: float,
    avg_inventory: float
) -> float:
    """Inventory turnover = Total outbound / Average inventory over the period."""
    if avg_inventory <= 0:
        return 0.0
    return total_outbound / avg_inventory


def calculate_stockout_rate(
    stockout_days: int,
    total_days: int
) -> float:
    """Stockout rate = days inventory couldn't meet demand / total days with expected demand."""
    if total_days <= 0:
        return 0.0
    return stockout_days / total_days


def calculate_holding_cost(
    avg_inventory: float,
    unit_cost: float,
    holding_cost_rate: float
) -> float:
    """Holding cost = avg_inventory * unit_cost * holding_rate"""
    return avg_inventory * unit_cost * holding_cost_rate


def reconstruct_inventory_trajectory(
    current_stock: int,
    daily_outbound: List[float],
    total_calendar_days: int
) -> List[float]:
    """
    Estimate average inventory over the period using outbound data.
    Since we lack inbound records, we cannot reconstruct the true curve.
    Instead we estimate via the sawtooth model: for a product that depletes and
    gets replenished, the mean inventory ≈ current_stock + total_outbound/2
    (midpoint between replenishment peaks and depletions).
    Returns a synthetic trajectory for average-inventory estimation only.
    """
    if total_calendar_days <= 0:
        return []

    total_out = sum(daily_outbound[:total_calendar_days])
    peak_estimate = current_stock + total_out
    avg_estimate = (peak_estimate + current_stock) / 2

    return [avg_estimate] * total_calendar_days


def estimate_avg_inventory(
    current_stock: int,
    daily_outbound: List[float],
    total_calendar_days: int
) -> float:
    """
    Estimate true average inventory over the period.
    Model: inventory follows a sawtooth — rises on replenishment, falls from demand.
    Best unbiased estimate without inbound data: midpoint between
    (current + total_period_outbound) and current_stock.
    """
    if total_calendar_days <= 0:
        return float(current_stock)
    total_out = sum(daily_outbound[:total_calendar_days])
    peak = current_stock + total_out
    return (peak + current_stock) / 2


def compute_historical_stockout_rate(
    daily_outbound: List[float],
    avg_daily_demand: float,
    daily_demand_std: float
) -> float:
    """
    Detect probable stockout days from the outbound pattern.

    Logic: if a product with avg demand μ and std σ shows zero (or near-zero)
    outbound on a given day, ask "how likely is true demand = 0?"
    If P(demand=0) is negligible (product sells reliably), then zero-outbound
    days almost certainly mean the warehouse was empty — a stockout.

    For consecutive zero-outbound runs, only the first day might be ambiguous;
    multi-day zeros on a high-demand product are definitive stockouts.
    """
    if avg_daily_demand <= 0 or not daily_outbound:
        return 0.0

    # Probability of genuine zero-demand day (from normal approximation)
    if daily_demand_std > 0:
        p_zero_demand = stats.norm.cdf(0, loc=avg_daily_demand, scale=daily_demand_std)
    else:
        p_zero_demand = 0.0

    # Threshold: if actual outbound < this fraction of expected, likely stockout
    shortfall_threshold = avg_daily_demand * 0.2

    stockout_days = 0
    consecutive_low = 0
    total_days = len(daily_outbound)

    for outbound in daily_outbound:
        if outbound <= shortfall_threshold:
            consecutive_low += 1
            # Single low day: could be genuine low demand or stockout
            # Multiple consecutive low days on a reliable product: almost certainly stockout
            if consecutive_low >= 2 or p_zero_demand < 0.05:
                stockout_days += 1
            elif consecutive_low == 1 and p_zero_demand < 0.15:
                stockout_days += 1
        else:
            consecutive_low = 0

    return stockout_days / total_days


def simulate_inventory_forward(
    current_stock: int,
    avg_daily_demand: float,
    daily_demand_std: float,
    lead_time_days: int,
    reorder_point: float,
    order_quantity: float,
    horizon_days: int = 180,
    n_simulations: int = 200,
    random_seed: int = None
) -> float:
    """
    Monte Carlo forward simulation of inventory under a (ROP, Q) policy.
    Starts from actual current_stock, generates random demand each day,
    triggers reorder at ROP, receives after lead_time. Counts fraction of
    days where demand > available stock (unfulfilled demand = stockout day).

    Returns average stockout rate across simulations.
    """
    if avg_daily_demand <= 0 or horizon_days <= 0:
        return 0.0

    rng = np.random.default_rng(random_seed)
    total_stockout_days = 0
    total_sim_days = n_simulations * horizon_days

    for _ in range(n_simulations):
        stock = float(current_stock)
        orders_in_transit = []  # list of (arrival_day,)
        stockout_count = 0

        for day in range(horizon_days):
            # Receive arriving orders
            arrivals = [q for (arrive_day, q) in orders_in_transit if arrive_day == day]
            for q in arrivals:
                stock += q
            orders_in_transit = [(a, q) for (a, q) in orders_in_transit if a > day]

            # Generate demand (truncated at 0)
            demand = max(0.0, rng.normal(avg_daily_demand, daily_demand_std))

            # Fulfill demand
            if stock >= demand:
                stock -= demand
            else:
                stockout_count += 1
                stock = 0.0

            # Check reorder policy
            if stock <= reorder_point and not orders_in_transit:
                orders_in_transit.append((day + lead_time_days, order_quantity))

        total_stockout_days += stockout_count

    return total_stockout_days / total_sim_days


def compute_replenishment(
    current_stock: int,
    daily_data: List[float],
    lead_time_days: int,
    service_level: float,
    unit_cost: float,
    holding_cost_rate: float,
    ordering_cost: float
) -> Dict:
    """Compute full replenishment recommendation for a single SKU/warehouse."""
    if not daily_data:
        return {
            "avg_daily_demand": 0,
            "safety_stock": 0,
            "rop": 0,
            "eoq": 0,
            "suggested_qty": 0,
            "urgency": "normal"
        }

    avg_daily = np.mean(daily_data) if daily_data else 0
    std_daily = np.std(daily_data) if len(daily_data) > 1 else 0

    safety = calculate_safety_stock(std_daily, lead_time_days, service_level)
    rop = calculate_rop(avg_daily, lead_time_days, safety)

    annual_demand = avg_daily * 365
    holding_per_unit = unit_cost * holding_cost_rate
    eoq = calculate_eoq(annual_demand, ordering_cost, holding_per_unit)

    suggested_qty = 0.0
    urgency = "normal"

    if current_stock <= safety:
        suggested_qty = max(eoq, rop - current_stock + eoq)
        urgency = "critical"
    elif current_stock <= rop:
        suggested_qty = eoq
        urgency = "warning"

    return {
        "avg_daily_demand": round(avg_daily, 2),
        "safety_stock": round(safety, 2),
        "rop": round(rop, 2),
        "eoq": round(eoq, 2),
        "suggested_qty": round(suggested_qty, 2),
        "urgency": urgency
    }
