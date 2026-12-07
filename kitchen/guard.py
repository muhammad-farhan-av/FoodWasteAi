"""GUARD: rules that sit above the model and protect people and the kitchen.

The model only predicts demand. Whether a plan is safe to act on is decided
here by explicit, readable rules:

* context checks - contradictory or unusual inputs are flagged before planning;
* plan limits    - a minimum quantity for every dish on the menu, a kitchen
                   capacity cap, and a "please confirm" flag when the plan jumps
                   far away from recent sales;
* food safety    - how leftovers of each dish may be kept, reheated or donated.

Each finding has a level: "info", "warn" or "confirm". A plan with any
"confirm" finding is shown, but must be confirmed by the manager before it is saved.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from functools import lru_cache

import settings
from kitchen.knowledge import dish


@dataclass
class Finding:
    level: str      # info / warn / confirm
    text: str
    item: str | None = None


@lru_cache(maxsize=1)
def safety_kb() -> dict:
    return json.loads((settings.KB_DIR / "food_safety.json").read_text(encoding="utf-8"))


def check_context(obs, today: date | None = None) -> list[Finding]:
    today = today or date.today()
    out: list[Finding] = [Finding("warn", p) for p in obs.problems]
    ahead = (obs.day - today).days
    if ahead < 0:
        out.append(Finding("info", f"{obs.day:%d %b %Y} is in the past: this is a replay, not a live plan."))
    elif ahead > settings.HORIZON_DAYS:
        out.append(Finding("warn", f"Planning {ahead} days ahead: the weather and head count may change. "
                                   "Re-plan the day before."))
    if obs.hostel_day and obs.event != "None":
        out.append(Finding("confirm", f"A {obs.event.lower()} on a {obs.day_type.lower()} is unusual. "
                                      "Check the date; the model has never seen this combination."))
    if obs.day_type.endswith("exams") and obs.event in ("Cultural fest", "Sports meet"):
        out.append(Finding("confirm", f"{obs.event} during {obs.day_type.lower()} is unusual: please confirm."))
    if obs.weather == "Heavy rain" and obs.temp_c >= 33:
        out.append(Finding("warn", "Heavy rain at 33 °C or more is unlikely: check the temperature."))
    if not (10 <= obs.temp_c <= 45):
        out.append(Finding("confirm", f"{obs.temp_c:.0f} °C is outside the range seen in the history (10-45 °C)."))
    if obs.filled.get("day_type") == "manager":
        from kitchen.knowledge import calendar_day
        cal = calendar_day(obs.day)[0]
        if cal != obs.day_type:
            out.append(Finding("info", f"The calendar says '{cal}' for this date; using your choice '{obs.day_type}'."))
    for item in obs.items:
        if not obs.hostel_day and not dish(item).served(obs.weekday):
            out.append(Finding("warn", f"{item} is not normally served on {obs.weekday}; the forecast has little "
                                       "history to go on.", item))
        p = obs.past.get(item)
        if p is not None and p.stale and p.source != "manager":
            out.append(Finding("warn", f"No recent sales found for {item} (newest {p.newest or 'none'}). "
                                       "Log actuals so the agent can use fresh numbers.", item))
    return out


def limit_quantity(item: str, qty: int, recent_avg: float, quiet_day: bool = False) -> tuple[int, list[Finding]]:
    """Apply the minimum and the kitchen capacity, and flag big jumps.

    A large drop on a holiday, vacation or exam day is expected, so it is only
    reported; any other jump of more than JUMP_LIMIT needs the manager's confirmation.
    """
    d = dish(item)
    found: list[Finding] = []
    capacity = int(d.base_plates * 2.2)
    if qty > capacity:
        found.append(Finding("confirm", f"{item}: {qty} plates is above the kitchen's capacity of {capacity}; "
                                        f"capped. Arrange extra staff if the demand is real.", item))
        qty = capacity
    if qty < settings.MIN_PLATES:
        qty = settings.MIN_PLATES
        found.append(Finding("info", f"{item}: raised to the minimum of {settings.MIN_PLATES} plates.", item))
    if recent_avg > 0:
        jump = qty / recent_avg - 1
        if abs(jump) > settings.JUMP_LIMIT:
            way = "more" if jump > 0 else "less"
            level = "info" if (jump < 0 and quiet_day) else "confirm"
            found.append(Finding(level, f"{item}: plan is {abs(jump):.0%} {way} than the recent average of "
                                            f"{recent_avg:.0f}." + ("" if level == "info" else " Confirm before cooking."), item))
    return qty, found


def food_safety(item: str, temp_c: float) -> list[str]:
    kb = safety_kb()
    d = dish(item)
    risk = kb["by_risk"][d.spoilage_risk]
    notes = [f"{risk['label']}: " + risk["leftover_rule"].format(hours=d.leftover_life_hours), risk["donate"]]
    if item in kb["item_notes"]:
        notes.append(kb["item_notes"][item])
    if temp_c >= kb["hot_day"]["threshold_c"] and d.spoilage_risk != "low":
        notes.append(kb["hot_day"]["note"])
    return notes


def general_rules() -> list[str]:
    return list(safety_kb()["general"])
