"""DECIDE: from forecasts to a cooking plan the kitchen can follow.

For every dish the planner
1. corrects the model forecast with the agent's memory of its own recent bias,
2. reads the demand distribution around it (P10 / P50 / P90),
3. picks the quantity that minimises expected cost (newsvendor rule), shifted
   by the manager's priority ("Cut waste first", "Never run out"),
4. lets the guard rules cap or flag the quantity,
5. splits batch-cookable dishes into a first batch and a top-up,
6. rates its confidence and writes down the reasons.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

import settings
from kitchen import guard
from kitchen.knowledge import dish
from kitchen.newsvendor import demand_quantile, expected_outcome, plan_quantity

FIRST_BATCH_QUANTILE = 0.35


@dataclass
class ItemPlan:
    item: str
    slot: str
    raw_forecast: float
    memory_factor: float
    memory_days: int
    forecast: float
    low: float
    high: float
    critical_ratio: float
    recommended: int
    first_batch: int
    top_up: int
    old_rule_qty: int
    expected_left: float
    expected_short: float
    old_expected_left: float
    confidence: str
    drivers: list[tuple[str, str, float]] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    findings: list[guard.Finding] = field(default_factory=list)
    safety: list[str] = field(default_factory=list)

    @property
    def food_cost(self) -> float:
        return self.recommended * dish(self.item).cost


def old_kitchen_rule(avg_4wk: float, day_type: str, event: str) -> int:
    """The rule of thumb the kitchen used before (the same one behind the history file)."""
    qty = avg_4wk * 1.2 + 10
    if event == "Cultural fest":
        qty *= 1.25
    if day_type == "Holiday":
        qty *= 0.45
    return int(round(qty))


def memory_correction(errors: list[float]) -> tuple[float, int]:
    """Median of recent actual/forecast ratios, shrunk towards 1 and clipped."""
    n = len(errors)
    if n < settings.MEMORY_MIN_SAMPLES:
        return 1.0, n
    med = float(np.median(errors))
    shrunk = 1 + (med - 1) * n / (n + 3)          # trust grows with the number of logged days
    factor = float(np.clip(shrunk, 1 - settings.MEMORY_MAX_SHIFT, 1 + settings.MEMORY_MAX_SHIFT))
    return (factor if abs(factor - 1) >= 0.02 else 1.0), n


def confidence_of(width: float, findings: list[guard.Finding], stale: bool) -> str:
    if width > settings.WIDE_INTERVAL or stale or any(f.level == "confirm" for f in findings):
        return "Low"
    if width < 0.40 and not any(f.level == "warn" for f in findings):
        return "High"
    return "Medium"


def plan_items(obs, forecaster, ledger=None, item_findings: dict | None = None) -> list[ItemPlan]:
    if not obs.items:
        return []
    rows = [obs.feature_row(i) for i in obs.items]
    raw = forecaster.predict(rows)
    shift = settings.PRIORITIES[obs.priority]
    quiet = obs.hostel_day or obs.day_type.endswith("exams")
    plans = []
    for item, row, r in zip(obs.items, rows, raw):
        d = dish(item)
        errors = ledger.forecast_errors(item, obs.day) if ledger is not None else []
        factor, n_mem = memory_correction(errors)
        p50 = float(r) * factor
        levels, factors = forecaster.levels, forecaster.factors(d.slot)
        p10, p90 = forecaster.band(p50, d.slot)
        cr = d.critical_ratio(shift)
        qty = plan_quantity(p50, levels, factors, cr, settings.MIN_PLATES)
        past = obs.past[item]
        qty, found = guard.limit_quantity(item, qty, past.avg_4wk, quiet_day=quiet)
        found = (item_findings or {}).get(item, []) + found
        if d.batch_cookable and qty > 20:
            first = min(qty, int(round(demand_quantile(p50, levels, factors, FIRST_BATCH_QUANTILE))))
        else:
            first = qty
        old_qty = old_kitchen_rule(past.avg_4wk, obs.day_type, obs.event)
        left, short = expected_outcome(qty, p50, levels, factors)
        old_left, _ = expected_outcome(old_qty, p50, levels, factors)
        width = (p90 - p10) / max(p50, 1)
        drivers = forecaster.explain(row, float(r))

        reasons = [f"Recent {obs.weekday} demand: about {past.avg_4wk:.0f} plates "
                   f"({past.source}{', old data' if past.stale else ''})."]
        for factor_name, value, change in drivers[:3]:
            reasons.append(f"{factor_name} '{value}' moves the forecast {change:+.0%} against an ordinary day.")
        if factor != 1.0:
            reasons.append(f"Memory: on the last {n_mem} logged days demand ran {factor - 1:+.0%} against the "
                           "model, so the forecast was adjusted.")
        elif n_mem:
            reasons.append(f"Memory: {n_mem} logged day(s), no consistent bias to correct.")
        reasons.append(f"Cooking up to the {cr:.0%} demand level balances a wasted plate "
                       f"(Rs {d.cost + settings.DISPOSAL_COST:.0f}) against a student turned away "
                       f"(Rs {d.margin + settings.GOODWILL_COST:.0f}).")
        plans.append(ItemPlan(
            item=item, slot=d.slot, raw_forecast=round(float(r), 1), memory_factor=round(factor, 3),
            memory_days=n_mem, forecast=round(p50, 1), low=round(p10, 1), high=round(p90, 1),
            critical_ratio=round(cr, 3), recommended=qty, first_batch=first, top_up=qty - first,
            old_rule_qty=old_qty, expected_left=round(left, 1), expected_short=round(short, 1),
            old_expected_left=round(old_left, 1), confidence=confidence_of(width, found, past.stale),
            drivers=drivers, reasons=reasons, findings=found, safety=guard.food_safety(item, obs.temp_c)))
    order = {s: i for i, s in enumerate(settings.SLOTS)}
    return sorted(plans, key=lambda p: (order[p.slot], p.item))
