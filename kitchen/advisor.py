"""ADVISE: practical, context-aware ways to cut waste on the planned day.

Tips live in kb/waste_tips.json. Each tip has a trigger ("when"); the advisor
checks which triggers the day and the plan satisfy, fills in the dish names,
and returns the matching tips, the most specific ones first.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache

import settings


@dataclass
class Tip:
    id: str
    text: str
    why: str
    specific: bool


@lru_cache(maxsize=1)
def tip_library() -> list[dict]:
    return json.loads((settings.KB_DIR / "waste_tips.json").read_text(encoding="utf-8"))


def _join(names: list[str]) -> str:
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def triggers(obs, item_plans) -> dict[str, dict]:
    """Which tip triggers are active, with the values to fill into the tip text."""
    on: dict[str, dict] = {"always": {}}
    batch = [p.item for p in item_plans if p.top_up > 0]
    if batch:
        on["batch_items"] = {"items": _join(batch)}
    if obs.weather in ("Rainy", "Heavy rain"):
        on["rain"] = {}
    if obs.weather == "Heavy rain":
        on["heavy_rain"] = {}
    if obs.hostel_day:
        on["hostel_day"] = {}
    if obs.day_type.endswith("exams"):
        on["exams"] = {}
    if obs.event != "None":
        on["event"] = {"event": obs.event}
    wide = [p.item for p in item_plans if p.confidence == "Low"]
    if wide:
        on["wide_band"] = {"items": _join(wide)}
    if obs.temp_c >= 33:
        on["hot_day"] = {}
    return on


def advise(obs, item_plans, limit: int = 6) -> list[Tip]:
    active = triggers(obs, item_plans)
    specific, general = [], []
    for t in tip_library():
        if t["when"] not in active:
            continue
        tip = Tip(t["id"], t["tip"].format(**active[t["when"]]), t["why"], t["when"] != "always")
        (specific if tip.specific else general).append(tip)
    return (specific + general)[:limit]
