"""The FoodWaste AI agent: one object that runs the whole planning cycle.

    SENSE -> RECALL -> FORECAST -> DECIDE -> GUARD -> ADVISE -> RECORD
                                    ... and after service: REVIEW -> LEARN

Every step appends a line to the activity log (`DayPlan.trace`) so the
manager can see exactly how a number was reached.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date

import pandas as pd

import settings
from kitchen import advisor, guard, review, sense
from kitchen.forecast import DemandForecaster
from kitchen.ledger import Ledger
from kitchen.planner import ItemPlan, plan_items
from modelling.features import load_history


@dataclass
class Step:
    name: str
    summary: str
    details: list[str] = field(default_factory=list)


@dataclass
class DayPlan:
    obs: sense.Observation
    items: list[ItemPlan]
    findings: list[guard.Finding]
    tips: list[advisor.Tip]
    trace: list[Step]
    saved: bool = False

    @property
    def needs_confirmation(self) -> bool:
        return any(f.level == "confirm" for f in self.all_findings)

    @property
    def all_findings(self) -> list[guard.Finding]:
        seen, out = set(), []
        for f in self.findings + [f for p in self.items for f in p.findings]:
            if f.text not in seen:
                seen.add(f.text)
                out.append(f)
        return out

    @property
    def totals(self) -> dict:
        return {
            "plates": sum(p.recommended for p in self.items),
            "old_plates": sum(p.old_rule_qty for p in self.items),
            "food_cost": round(sum(p.food_cost for p in self.items)),
            "expected_left": round(sum(p.expected_left for p in self.items)),
            "old_expected_left": round(sum(p.old_expected_left for p in self.items)),
            "expected_short": round(sum(p.expected_short for p in self.items)),
        }

    def table(self) -> pd.DataFrame:
        return pd.DataFrame([{
            "Meal": p.slot, "Dish": p.item, "Forecast": round(p.forecast), "Likely range": f"{p.low:.0f}-{p.high:.0f}",
            "Cook": p.recommended, "First batch": p.first_batch, "Top-up": p.top_up,
            "Old rule": p.old_rule_qty, "Confidence": p.confidence} for p in self.items])


class KitchenAgent:
    def __init__(self, ledger: Ledger | None = None, forecaster: DemandForecaster | None = None):
        self.ledger = ledger or Ledger()
        self.forecaster = forecaster or DemandForecaster()

    # ------------------------------------------------------------------ planning
    def plan_day(self, day: date, weather: str, temp_c: float, *, day_type: str | None = None,
                 event: str | None = None, items: list[str] | None = None, priority: str = "Balanced",
                 past_override: dict | None = None, today: date | None = None, save: bool = False) -> DayPlan:
        trace: list[Step] = []

        obs = sense.observe(day, weather, temp_c, day_type=day_type, event=event, items=items,
                            priority=priority, past_override=past_override, ledger=self.ledger)
        filled = [f"{k}: {v}" for k, v in obs.filled.items()]
        trace.append(Step("SENSE", f"{obs.weekday} {obs.day:%d %b %Y}: {obs.day_type}, event {obs.event}, "
                                   f"{obs.weather} {obs.temp_c:.0f} °C, {len(obs.items)} dishes.",
                          (["Calendar note: " + obs.calendar_note] if obs.calendar_note else []) +
                          ["Values taken from " + ", ".join(filled)] + obs.problems))

        recall = []
        for item, p in obs.past.items():
            recall.append(f"{item}: last {obs.weekday} {p.lag_7:.0f}, 4-week average {p.avg_4wk:.0f} "
                          f"({p.points} points from {p.source}{'; old' if p.stale else ''})")
        sources = sorted({p.source for p in obs.past.values()})
        trace.append(Step("RECALL", f"Past sales found for {len(obs.past)} dishes (source: {', '.join(sources) or '-'}).",
                          recall))

        context_findings = guard.check_context(obs, today=today)
        per_item: dict[str, list[guard.Finding]] = {}
        for f in context_findings:
            if f.item:
                per_item.setdefault(f.item, []).append(f)
        general = [f for f in context_findings if not f.item]

        items_plan = plan_items(obs, self.forecaster, self.ledger, per_item)
        trace.append(Step("FORECAST", f"{self.forecaster.name} predicted {sum(p.raw_forecast for p in items_plan):.0f} "
                                      "plates in total.",
                          [f"{p.item}: {p.raw_forecast:.0f} (likely {p.low:.0f}-{p.high:.0f})"
                           + (f"; memory x{p.memory_factor:.2f}" if p.memory_factor != 1 else "") for p in items_plan]))
        trace.append(Step("DECIDE", f"Priority '{obs.priority}': cook {sum(p.recommended for p in items_plan)} plates "
                                    f"(old rule: {sum(p.old_rule_qty for p in items_plan)}).",
                          [f"{p.item}: cook {p.recommended} at the {p.critical_ratio:.0%} level"
                           + (f", first batch {p.first_batch} + top-up {p.top_up}" if p.top_up else "")
                           + f"; confidence {p.confidence}" for p in items_plan]))

        all_findings = general + [f for p in items_plan for f in p.findings if f not in general]
        n_conf = sum(f.level == "confirm" for f in all_findings)
        trace.append(Step("GUARD", f"{len(all_findings)} check(s) raised, {n_conf} need confirmation."
                          if all_findings else "All context and quantity checks passed.",
                          [f"[{f.level}] {f.text}" for f in all_findings]))

        tips = advisor.advise(obs, items_plan)
        trace.append(Step("ADVISE", f"{len(tips)} waste-cutting tips selected for this day.", [t.text for t in tips]))

        plan = DayPlan(obs, items_plan, general, tips, trace)
        if save:
            self.save(plan)
        return plan

    def save(self, plan: DayPlan, source: str = "planner") -> int:
        o = plan.obs
        rows = [{"plan_date": o.day.isoformat(), "item": p.item, "slot": p.slot, "weekday": o.weekday,
                 "day_type": o.day_type, "event": o.event, "weather": o.weather, "temp_c": o.temp_c,
                 "priority": o.priority, "forecast": p.forecast, "low": p.low, "high": p.high,
                 "memory_factor": p.memory_factor, "recommended": p.recommended, "first_batch": p.first_batch,
                 "old_rule_qty": p.old_rule_qty, "confidence": p.confidence,
                 "flags": [f.text for f in p.findings], "trace": [asdict(s) for s in plan.trace],
                 "source": source} for p in plan.items]
        n = self.ledger.save_plan(rows)
        plan.saved = True
        plan.trace.append(Step("RECORD", f"Plan for {o.day:%d %b %Y} saved to the ledger ({n} dishes)."))
        return n

    # ------------------------------------------------------------------ after service
    def record_actuals(self, plan_date: str, rows: list[dict]) -> list[str]:
        """Store the real numbers for a day, then review the day (REVIEW -> LEARN)."""
        for r in rows:
            self.ledger.log_actual(plan_date, r["item"], r["prepared"], r["sold"], r.get("demanded"), r.get("note", ""))
        joined = self.ledger.joined()
        return review.reflect(joined[joined["plan_date"] == plan_date])

    def performance(self) -> dict:
        return review.summary(self.ledger.joined())

    # ------------------------------------------------------------------ demo data
    def load_sample_days(self, days: int = 21, end: str = "2026-11-28") -> int:
        """Replay the last weeks of the history file through the agent, so the dashboard
        has something to show. Each day is planned (with the agent's memory of the
        days before it) and then the recorded token counts are logged as actuals; the
        kitchen is assumed to cook what the agent recommended."""
        hist = load_history()
        all_days = sorted(d for d in hist["date"].unique() if d <= end)[-days:]
        for d_iso in all_days:
            day_rows = hist[hist["date"] == d_iso]
            first = day_rows.iloc[0]
            plan = self.plan_day(date.fromisoformat(d_iso), first["weather"], float(first["temp_c"]),
                                 day_type=first["day_type"], event=first["event"], items=list(day_rows["item"]),
                                 today=date.fromisoformat(d_iso))
            self.save(plan, source="sample")
            cooked = {p.item: p.recommended for p in plan.items}
            self.record_actuals(d_iso, [{"item": r.item, "prepared": cooked[r.item],
                                         "sold": min(cooked[r.item], int(r.plates_demanded)),
                                         "demanded": int(r.plates_demanded), "note": "sample"}
                                        for r in day_rows.itertuples()])
        return len(all_days)
