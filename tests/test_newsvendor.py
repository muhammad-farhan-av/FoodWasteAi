import numpy as np
import pytest

from kitchen.newsvendor import demand_quantile, expected_outcome, plan_quantity
from modelling.features import LEVELS

FACTORS = list(np.linspace(0.75, 1.30, len(LEVELS)))


def test_quantiles_are_monotonic():
    qs = [demand_quantile(100, LEVELS, FACTORS, q) for q in (0.1, 0.3, 0.5, 0.7, 0.9)]
    assert qs == sorted(qs)


def test_median_returns_point_forecast():
    assert demand_quantile(100, LEVELS, FACTORS, 0.5) == pytest.approx(100)


def test_higher_critical_ratio_cooks_more():
    assert plan_quantity(200, LEVELS, FACTORS, 0.4) < plan_quantity(200, LEVELS, FACTORS, 0.8)


def test_floor_is_respected():
    assert plan_quantity(0.5, LEVELS, FACTORS, 0.5, floor=5) == 5


def test_expected_outcome_trade_off():
    left_small, short_small = expected_outcome(80, 100, LEVELS, FACTORS)
    left_big, short_big = expected_outcome(130, 100, LEVELS, FACTORS)
    assert left_small < left_big and short_small > short_big
