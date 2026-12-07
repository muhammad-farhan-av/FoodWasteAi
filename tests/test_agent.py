from datetime import date

import pytest

TODAY = date(2026, 9, 1)
TUE = date(2026, 9, 8)          # a regular class day


def _plan(agent, day=TUE, weather="Cloudy", temp=29.0, **kw):
    return agent.plan_day(day, weather, temp, today=kw.pop("today", TODAY), **kw)


def _qty(plan, item):
    return next(p for p in plan.items if p.item == item)


def test_full_cycle_and_trace(kitchen_agent):
    plan = _plan(kitchen_agent)
    assert [s.name for s in plan.trace] == ["SENSE", "RECALL", "FORECAST", "DECIDE", "GUARD", "ADVISE"]
    assert len(plan.items) == 9 and not plan.saved
    for p in plan.items:
        assert p.low <= p.forecast <= p.high
        assert p.first_batch + p.top_up == p.recommended >= 5
        assert p.reasons and p.safety


def test_plan_table_and_totals(kitchen_agent):
    plan = _plan(kitchen_agent)
    assert list(plan.table()["Dish"]) == [p.item for p in plan.items]
    assert plan.totals["plates"] == sum(p.recommended for p in plan.items)


def test_rain_shifts_demand_to_hot_snacks(kitchen_agent):
    dry, wet = _plan(kitchen_agent), _plan(kitchen_agent, weather="Rainy", temp=25)
    assert _qty(wet, "Samosa").forecast > _qty(dry, "Samosa").forecast
    assert _qty(wet, "Fruit Bowl").forecast < _qty(dry, "Fruit Bowl").forecast
    assert any(f[0] == "Weather" for f in _qty(wet, "Samosa").drivers)


def test_fest_raises_snacks(kitchen_agent):
    normal, fest = _plan(kitchen_agent), _plan(kitchen_agent, event="Cultural fest")
    assert _qty(fest, "Samosa").forecast > 1.2 * _qty(normal, "Samosa").forecast


def test_holiday_lowers_everything(kitchen_agent):
    normal = _plan(kitchen_agent)
    hol = _plan(kitchen_agent, day_type="Holiday")
    assert hol.totals["plates"] < 0.5 * normal.totals["plates"]


def test_priority_order(kitchen_agent):
    q = {p: _qty(_plan(kitchen_agent, priority=p), "Veg Meals").recommended
         for p in ("Cut waste first", "Balanced", "Never run out")}
    assert q["Cut waste first"] < q["Balanced"] < q["Never run out"]


def test_batch_split_only_for_quick_dishes(kitchen_agent):
    plan = _plan(kitchen_agent)
    assert _qty(plan, "Samosa").top_up > 0
    assert _qty(plan, "Veg Meals").top_up == 0


def test_agent_plans_less_waste_than_old_rule(kitchen_agent):
    plan = _plan(kitchen_agent)
    assert plan.totals["expected_left"] < plan.totals["old_expected_left"]


def test_confirmation_required_for_odd_inputs(kitchen_agent):
    plan = _plan(kitchen_agent, day=date(2026, 8, 15), event="Sports meet")
    assert plan.needs_confirmation
    assert any(s.name == "GUARD" and "confirmation" in s.summary for s in plan.trace)


def test_save_and_record(kitchen_agent):
    plan = _plan(kitchen_agent, save=True)
    assert plan.saved and plan.trace[-1].name == "RECORD"
    assert kitchen_agent.ledger.counts()["plan_rows"] == len(plan.items)
    notes = kitchen_agent.record_actuals(TUE.isoformat(), [
        {"item": p.item, "prepared": p.recommended, "sold": min(p.recommended, round(p.forecast)),
         "demanded": round(p.forecast)} for p in plan.items])
    assert notes[0].startswith("Overall forecast error")
    assert kitchen_agent.performance()["days"] == 1


def test_memory_learns_from_repeated_under_forecast(kitchen_agent):
    # five Tuesdays where Samosa demand ran 30 % above the model
    for d in ("2026-08-11", "2026-08-18", "2026-08-25", "2026-09-01", "2026-08-28"):
        plan = kitchen_agent.plan_day(date.fromisoformat(d), "Cloudy", 29, items=["Samosa"],
                                      today=date.fromisoformat(d), save=True)
        p = plan.items[0]
        real = round(p.forecast * 1.3)
        kitchen_agent.record_actuals(d, [{"item": "Samosa", "prepared": p.recommended,
                                          "sold": min(p.recommended, real), "demanded": real}])
    before = kitchen_agent.plan_day(TUE, "Cloudy", 29, items=["Samosa"], today=TODAY).items[0]
    assert before.memory_factor > 1.05 and before.memory_days >= 3
    assert any("Memory" in r for r in before.reasons)


def test_sample_days_fill_dashboard(kitchen_agent):
    n = kitchen_agent.load_sample_days(days=5)
    assert n == 5
    s = kitchen_agent.performance()
    assert s["days"] == 5 and s["plates_saved"] > 0 and 0 < s["waste_pct"] < s["old_waste_pct"]
    assert set(kitchen_agent.ledger.plans()["source"]) == {"sample"}


@pytest.mark.parametrize("weather", ["Sunny", "Cloudy", "Rainy", "Heavy rain"])
def test_every_weather_plans(kitchen_agent, weather):
    assert _plan(kitchen_agent, weather=weather).items
