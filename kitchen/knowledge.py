"""Read-only knowledge the agent relies on: the menu card and the college calendar."""
from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from datetime import date
from functools import lru_cache

import settings


@dataclass(frozen=True)
class Dish:
    name: str
    slot: str
    price: float
    cost: float
    base_plates: int
    served_on: tuple[str, ...]
    spoilage_risk: str          # low / medium / high
    batch_cookable: bool        # can be cooked in small top-up batches during service
    leftover_life_hours: int    # how long a safely chilled leftover may be kept

    @property
    def margin(self) -> float:
        return self.price - self.cost

    def served(self, weekday: str) -> bool:
        return weekday in self.served_on

    def critical_ratio(self, shift: float = 0.0) -> float:
        """Newsvendor critical ratio: cost of one short plate / (short + over)."""
        under = self.margin + settings.GOODWILL_COST
        over = self.cost + settings.DISPOSAL_COST
        ratio = under / (under + over) + shift
        return min(0.9, max(0.1, ratio))


@lru_cache(maxsize=1)
def menu() -> dict[str, Dish]:
    dishes: dict[str, Dish] = {}
    with open(settings.KB_DIR / "menu.csv", newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            dishes[row["item"]] = Dish(
                name=row["item"],
                slot=row["slot"],
                price=float(row["price_inr"]),
                cost=float(row["cost_inr"]),
                base_plates=int(row["base_plates"]),
                served_on=tuple(row["served_on"].split()),
                spoilage_risk=row["spoilage_risk"],
                batch_cookable=row["batch_cookable"] == "yes",
                leftover_life_hours=int(row["leftover_life_hours"]),
            )
    return dishes


def dish(name: str) -> Dish:
    try:
        return menu()[name]
    except KeyError as exc:
        raise KeyError(f"'{name}' is not on the menu card (kb/menu.csv)") from exc


def dishes_for(weekday: str) -> list[str]:
    return [d.name for d in menu().values() if d.served(weekday)]


@lru_cache(maxsize=1)
def _calendar() -> dict:
    return json.loads((settings.KB_DIR / "academic_calendar.json").read_text(encoding="utf-8"))


def _in_span(day: date, span: list[str]) -> bool:
    """True if day falls in a 'MM-DD' span; spans may wrap over the new year."""
    md = day.strftime("%m-%d")
    start, end = span
    return start <= md <= end if start <= end else (md >= start or md <= end)


def calendar_day(day: date) -> tuple[str, str, str]:
    """Return (day_type, event, note) that the calendar suggests for a date."""
    cal = _calendar()
    iso = day.isoformat()
    event = cal["events"].get(iso, "None")
    if iso in cal["holidays"]:
        return "Holiday", "None", cal["holidays"][iso]
    if any(_in_span(day, v) for v in cal["vacations"]):
        return "Vacation", "None", "Semester break"
    for term in cal["terms"]:
        if _in_span(day, term["end_exams"]):
            return "End-semester exams", event, f"{term['name']} final exams"
        if _in_span(day, term["mid_term"]):
            return "Mid-term exams", event, f"{term['name']} mid-term tests"
    return "Regular", event, ""
