"""Turning a demand forecast into a cooking quantity.

The canteen faces the classic *newsvendor* problem: food is cooked once,
before the day's demand is known, and what is not sold is wasted.

* Cooking one plate too many costs its food cost plus disposal (c_over).
* Cooking one plate too few costs the lost margin plus goodwill (c_under).

The quantity that minimises the expected total cost is the demand quantile at
the *critical ratio* c_under / (c_under + c_over). The forecast model gives the
median; the spread around it comes from the model's own out-of-sample errors,
stored as quantiles of actual / predicted.
"""
from __future__ import annotations

import math
from typing import Sequence

import numpy as np


def quantile_factor(levels: Sequence[float], factors: Sequence[float], q: float) -> float:
    """Interpolate the actual/predicted ratio at quantile q."""
    return float(np.interp(q, levels, factors))


def demand_quantile(p50: float, levels, factors, q: float) -> float:
    median_factor = quantile_factor(levels, factors, 0.5)
    return max(0.0, p50 * quantile_factor(levels, factors, q) / max(median_factor, 1e-9))


def plan_quantity(p50: float, levels, factors, critical_ratio: float, floor: int = 0) -> int:
    """Cooking quantity that minimises expected cost (rounded up to whole plates)."""
    return max(floor, int(math.ceil(demand_quantile(p50, levels, factors, critical_ratio))))


def expected_outcome(qty: int, p50: float, levels, factors) -> tuple[float, float]:
    """Expected (leftover, shortage) in plates for a quantity, by integrating
    over the stored demand distribution."""
    grid = np.linspace(0.01, 0.99, 99)
    median_factor = quantile_factor(levels, factors, 0.5)
    demand = p50 * np.interp(grid, levels, factors) / max(median_factor, 1e-9)
    left = np.clip(qty - demand, 0, None).mean()
    short = np.clip(demand - qty, 0, None).mean()
    return float(left), float(short)
