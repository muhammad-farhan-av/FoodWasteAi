"""Build the synthetic canteen history used to train the demand model.

The data imitate two years of token-counter records from a college canteen
with about 1,200 students. Every row is one menu item on one day:

    plates_demanded  tokens asked for at the counter (true demand, counted even after a sell-out)
    plates_prepared  what the kitchen actually cooked, using the staff's usual rule of thumb
    plates_sold      min(prepared, demanded)
    plates_left      prepared - sold  (the food waste we want to cut)

Demand is driven by the weekday, the academic calendar (exams, holidays,
vacations), campus events, the weather, a slow enrolment trend and random
day-to-day noise. The staff rule ("last four weeks' average + 20 % + a few
extra") ignores weather and exams, which is why it over-cooks on rainy days and
holidays and under-cooks during fests: exactly the behaviour seen in real
canteens and the gap the agent is meant to close.

Run:  python -m modelling.make_dataset
"""
from __future__ import annotations

import math
from collections import defaultdict, deque
from datetime import date, timedelta

import numpy as np
import pandas as pd

import settings
from kitchen.knowledge import calendar_day, menu

START = date(2024, 12, 2)
END = date(2026, 11, 30)
SEED = 8068

WEEKDAY_FACTOR = {"Mon": 1.05, "Tue": 1.0, "Wed": 1.0, "Thu": 0.98, "Fri": 0.9, "Sat": 0.55, "Sun": 0.3}

# How many students are on campus, relative to a normal class day.
DAY_TYPE_FACTOR = {"Regular": 1.0, "Mid-term exams": 0.97, "End-semester exams": 0.72,
                   "Holiday": 0.30, "Vacation": 0.24}
# On holidays and in vacations only hostel students eat, every day of the week alike,
# and the canteen runs its short Sunday menu.
HOSTEL_DAYS = ("Holiday", "Vacation")
# Extra effect of the day type on each meal slot.
DAY_TYPE_SLOT = {
    "Mid-term exams": {"Breakfast": 1.10, "Snacks": 1.22},
    "End-semester exams": {"Breakfast": 1.12, "Snacks": 1.18, "Lunch": 0.95},
}
EVENT_FACTOR = {"None": 1.0, "Cultural fest": 1.30, "Sports meet": 1.12, "Placement drive": 1.06, "Seminar": 1.04}
EVENT_SLOT = {
    "Cultural fest": {"Snacks": 1.55, "Lunch": 1.10},
    "Sports meet": {"Snacks": 1.30},
    "Placement drive": {"Lunch": 1.12},
    "Seminar": {"Snacks": 1.18},
}
EVENT_ITEM = {"Cultural fest": {"Chicken Biryani": 1.25, "Veg Biryani": 1.25},
              "Sports meet": {"Fruit Bowl": 1.45}}
WEATHER_FACTOR = {"Sunny": 1.0, "Cloudy": 1.0, "Rainy": 0.9, "Heavy rain": 0.7}
RAIN_ITEM = {"Samosa": 1.30, "Veg Puff": 1.25, "Masala Dosa": 1.08, "Fruit Bowl": 0.70, "Curd Rice": 0.80}
HEAT_ITEM = {"Curd Rice": 1.35, "Fruit Bowl": 1.40, "Chicken Biryani": 0.90, "Veg Biryani": 0.92,
             "Samosa": 0.85, "Veg Puff": 0.90}

# Monthly rain probability and mean temperature (a South-Indian city).
RAIN_P = {1: .04, 2: .05, 3: .08, 4: .18, 5: .30, 6: .62, 7: .68, 8: .64, 9: .55, 10: .45, 11: .28, 12: .10}
TEMP_MEAN = {1: 27, 2: 30, 3: 33, 4: 34, 5: 33, 6: 29, 7: 28, 8: 28, 9: 29, 10: 29, 11: 28, 12: 27}


def _weather(rng: np.random.Generator, day: date) -> tuple[str, float]:
    m = day.month
    temp = rng.normal(TEMP_MEAN[m], 1.6)
    if rng.random() < RAIN_P[m]:
        heavy = rng.random() < 0.25
        return ("Heavy rain" if heavy else "Rainy"), round(temp - (4 if heavy else 2.5), 1)
    return ("Cloudy" if rng.random() < 0.35 else "Sunny"), round(temp - (1 if rng.random() < .35 else 0), 1)


def _random_events(rng: np.random.Generator) -> dict[date, str]:
    """Placement drives (term time, Aug-Mar) and seminars sprinkled through the year."""
    out: dict[date, str] = {}
    d = START
    while d <= END:
        dtype, _, _ = calendar_day(d)
        weekday = settings.WEEKDAYS[d.weekday()]
        if dtype == "Regular" and weekday in ("Tue", "Wed", "Thu"):
            if d.month in (8, 9, 10, 11, 1, 2, 3) and rng.random() < 0.06:
                out[d] = "Placement drive"
            elif rng.random() < 0.05:
                out[d] = "Seminar"
        d += timedelta(days=1)
    return out


def expected_demand(item: str, weekday: str, day_type: str, event: str, weather: str,
                    temp: float, years_in: float) -> float:
    """Mean number of plates students would ask for (the hidden 'truth')."""
    dish = menu()[item]
    week = 1.0 if day_type in HOSTEL_DAYS else WEEKDAY_FACTOR[weekday]
    mu = dish.base_plates * week * DAY_TYPE_FACTOR[day_type]
    mu *= DAY_TYPE_SLOT.get(day_type, {}).get(dish.slot, 1.0)
    mu *= EVENT_FACTOR[event] * EVENT_SLOT.get(event, {}).get(dish.slot, 1.0) * EVENT_ITEM.get(event, {}).get(item, 1.0)
    mu *= WEATHER_FACTOR[weather]
    if weather in ("Rainy", "Heavy rain"):
        mu *= RAIN_ITEM.get(item, 1.0)
    if temp >= 32.5:
        mu *= HEAT_ITEM.get(item, 1.0)
    mu *= 1.0 + 0.04 * years_in          # slow growth in enrolment
    return mu


def served_today(item: str, weekday: str, day_type: str) -> bool:
    dish = menu()[item]
    if day_type in HOSTEL_DAYS:
        return dish.served("Sun")
    return dish.served(weekday)


def staff_rule(history: deque, base: int, day_type: str, event: str) -> int:
    """How the kitchen decided quantities before the agent: recent average plus a safety margin."""
    avg = float(np.mean(history)) if history else base * 0.8
    qty = avg * 1.2 + 10
    if event == "Cultural fest":
        qty *= 1.25           # staff do plan for the fest...
    if day_type == "Holiday":
        qty *= 0.45           # ...and for announced holidays, but not for weather or exams
    return int(round(qty))


def build(seed: int = SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    extra_events = _random_events(rng)
    seen: dict[tuple[str, str], deque] = defaultdict(lambda: deque(maxlen=4))  # (item, weekday) -> recent demand
    rows = []
    d = START
    while d <= END:
        weekday = settings.WEEKDAYS[d.weekday()]
        day_type, event, _ = calendar_day(d)
        if d in extra_events and event == "None":
            event = extra_events[d]
        weather, temp = _weather(rng, d)
        years_in = (d - START).days / 365.0
        for item, dish in menu().items():
            if not served_today(item, weekday, day_type):
                continue
            mu = expected_demand(item, weekday, day_type, event, weather, temp, years_in)
            noisy = mu * math.exp(rng.normal(0, 0.09))
            demanded = int(rng.poisson(max(noisy, 1.0)))
            hist = seen[(item, weekday)]
            lag_7 = hist[-1] if hist and (d - timedelta(days=7)) >= START else np.nan
            avg_4wk = float(np.mean(hist)) if hist else np.nan
            prepared = max(5, staff_rule(hist, dish.base_plates, day_type, event) + int(rng.integers(-5, 6)))
            sold = min(prepared, demanded)
            rows.append({
                "date": d.isoformat(), "weekday": weekday, "month": d.month, "item": item, "slot": dish.slot,
                "price_inr": dish.price, "day_type": day_type, "event": event, "weather": weather,
                "temp_c": temp, "lag_7": lag_7, "avg_4wk": round(avg_4wk, 1) if hist else np.nan,
                "plates_demanded": demanded, "plates_prepared": prepared, "plates_sold": sold,
                "plates_left": prepared - sold, "sold_out": int(demanded > prepared),
            })
            hist.append(demanded)
        d += timedelta(days=1)
    return pd.DataFrame(rows)


def main() -> None:
    df = build()
    settings.DATA_CSV.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(settings.DATA_CSV, index=False)
    waste = df.plates_left.sum() / df.plates_prepared.sum()
    print(f"{len(df):,} rows, {df.date.nunique()} days, {df.item.nunique()} items -> {settings.DATA_CSV}")
    print(f"staff rule: {waste:.1%} of cooked plates left over, sold out on {df.sold_out.mean():.1%} of item-days")


if __name__ == "__main__":
    main()
