"""SENSE: turn what the manager tells the agent into a complete, checked picture of the day.

The manager gives a date and the weather forecast; everything else can be
left blank. The agent then
  * works out the weekday and asks the college calendar for the day type and any event,
  * chooses the dishes that are normally served on such a day,
  * looks up recent sales of each dish ("past sales"), preferring the ledger
    (newest, logged by the manager) over the stored history file,
  * records where every value came from, so the activity log can show it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import lru_cache

import numpy as np
import pandas as pd

import settings
from kitchen.knowledge import calendar_day, dish, menu

HOSTEL_DAY_TYPES = ("Holiday", "Vacation")


@dataclass
class PastSales:
    lag_7: float
    avg_4wk: float
    points: int            # how many same-weekday observations were found
    newest: str | None     # date of the newest one
    source: str            # ledger / history / menu estimate / manager
    stale: bool = False    # newest observation is more than five weeks old


@dataclass
class Observation:
    day: date
    weekday: str
    day_type: str
    event: str
    weather: str
    temp_c: float
    priority: str
    items: list[str]
    calendar_note: str = ""
    filled: dict[str, str] = field(default_factory=dict)   # field -> where the value came from
    past: dict[str, PastSales] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)      # inputs that could not be used

    @property
    def hostel_day(self) -> bool:
        return self.day_type in HOSTEL_DAY_TYPES

    def feature_row(self, item: str) -> dict:
        d = dish(item)
        p = self.past[item]
        return {"item": item, "slot": d.slot, "weekday": self.weekday, "day_type": self.day_type,
                "event": self.event, "weather": self.weather, "month": self.day.month, "price_inr": d.price,
                "temp_c": self.temp_c, "lag_7": p.lag_7, "avg_4wk": p.avg_4wk}


@lru_cache(maxsize=1)
def _history() -> pd.DataFrame:
    df = pd.read_csv(settings.DATA_CSV, usecols=["date", "item", "plates_demanded"])
    df["date"] = pd.to_datetime(df["date"]).dt.date
    return df


def default_items(weekday: str, day_type: str) -> list[str]:
    """Dishes on the menu for this kind of day (hostel days run the short Sunday menu)."""
    key = "Sun" if day_type in HOSTEL_DAY_TYPES else weekday
    return [d.name for d in menu().values() if d.served(key)]


def past_sales(item: str, day: date, ledger=None) -> PastSales:
    """Same-weekday demand for a dish before `day`: last week and the four-week average."""
    obs: dict[date, float] = {}
    hist = _history()
    sub = hist[(hist["item"] == item) & (hist["date"] < day)]
    for d, v in zip(sub["date"], sub["plates_demanded"]):
        if d.weekday() == day.weekday():
            obs[d] = float(v)
    source = "history"
    if ledger is not None:
        for d_iso, v in ledger.recent_demand(item, day, weeks=10):
            d = date.fromisoformat(d_iso)
            if d.weekday() == day.weekday():
                obs[d] = float(v)       # the manager's own log wins over the history file
                source = "ledger"
    if not obs:
        guess = dish(item).base_plates * 0.8
        return PastSales(guess, guess, 0, None, "menu estimate", stale=True)
    last4 = sorted(obs)[-4:]
    newest = last4[-1]
    lag_7 = obs.get(day - timedelta(days=7))
    avg = float(np.mean([obs[d] for d in last4]))
    return PastSales(lag_7=float(lag_7) if lag_7 is not None else avg, avg_4wk=round(avg, 1), points=len(last4),
                     newest=newest.isoformat(), source=source, stale=(day - newest).days > 35)


def observe(day: date, weather: str, temp_c: float, *, day_type: str | None = None, event: str | None = None,
            items: list[str] | None = None, priority: str = "Balanced",
            past_override: dict[str, tuple[float, float]] | None = None, ledger=None) -> Observation:
    weekday = settings.WEEKDAYS[day.weekday()]
    cal_type, cal_event, note = calendar_day(day)
    filled: dict[str, str] = {}
    problems: list[str] = []

    if day_type is None:
        day_type, filled["day_type"] = cal_type, "calendar"
    else:
        filled["day_type"] = "manager"
    if event is None:
        event, filled["event"] = cal_event, "calendar"
    else:
        filled["event"] = "manager"

    if weather not in settings.WEATHER:
        problems.append(f"Unknown weather '{weather}'; using Cloudy.")
        weather = "Cloudy"
    if day_type not in settings.DAY_TYPES:
        problems.append(f"Unknown day type '{day_type}'; using the calendar value.")
        day_type = cal_type
    if event not in settings.EVENTS:
        problems.append(f"Unknown event '{event}'; ignoring it.")
        event = "None"
    if priority not in settings.PRIORITIES:
        problems.append(f"Unknown priority '{priority}'; using Balanced.")
        priority = "Balanced"
    try:
        temp_c = float(temp_c)
    except (TypeError, ValueError):
        problems.append("Temperature is not a number; using 29 °C.")
        temp_c = 29.0

    if items is None:
        items, filled["items"] = default_items(weekday, day_type), "menu card"
    else:
        filled["items"] = "manager"
        unknown = [i for i in items if i not in menu()]
        if unknown:
            problems.append("Not on the menu card, skipped: " + ", ".join(unknown))
        items = [i for i in items if i in menu()]

    obs = Observation(day, weekday, day_type, event, weather, temp_c, priority, list(items), note, filled, {}, problems)
    for item in obs.items:
        if past_override and item in past_override:
            lag, avg = past_override[item]
            obs.past[item] = PastSales(float(lag), float(avg), 4, None, "manager")
        else:
            obs.past[item] = past_sales(item, day, ledger)
    return obs
