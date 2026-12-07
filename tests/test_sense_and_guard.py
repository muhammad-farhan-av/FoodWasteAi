from datetime import date

from kitchen import guard, sense
from kitchen.knowledge import menu


def test_calendar_fills_missing_inputs():
    obs = sense.observe(date(2026, 3, 26), "Sunny", 31)
    assert obs.day_type == "Regular" and obs.event == "Cultural fest"
    assert obs.filled["event"] == "calendar" and obs.filled["items"] == "menu card"
    assert obs.weekday == "Thu" and "Veg Biryani" in obs.items


def test_manager_choice_overrides_calendar():
    obs = sense.observe(date(2026, 3, 26), "Sunny", 31, event="None", day_type="Mid-term exams")
    assert obs.event == "None" and obs.day_type == "Mid-term exams"
    assert obs.filled["day_type"] == "manager"


def test_bad_inputs_are_repaired_and_reported():
    obs = sense.observe(date(2026, 9, 9), "Snow", "hot", items=["Samosa", "Pizza"], priority="Fast")
    assert obs.weather == "Cloudy" and obs.temp_c == 29.0 and obs.priority == "Balanced"
    assert obs.items == ["Samosa"]
    assert len(obs.problems) == 4


def test_hostel_day_runs_short_menu():
    obs = sense.observe(date(2026, 8, 15), "Cloudy", 28)
    assert obs.hostel_day
    assert set(obs.items) == {d.name for d in menu().values() if d.served("Sun")}


def test_past_sales_from_history():
    p = sense.past_sales("Veg Meals", date(2026, 11, 30))
    assert p.source == "history" and p.points == 4 and not p.stale
    assert p.avg_4wk > 0 and p.lag_7 > 0


def test_ledger_sales_take_priority(ledger):
    ledger.log_actual("2026-12-01", "Veg Meals", 400, 380, 390)
    p = sense.past_sales("Veg Meals", date(2026, 12, 8), ledger)
    assert p.source == "ledger" and p.lag_7 == 390


def test_far_future_history_is_stale():
    assert sense.past_sales("Samosa", date(2027, 6, 1)).stale


def test_no_history_falls_back_to_menu_estimate():
    p = sense.past_sales("Samosa", date(2024, 12, 2))
    assert p.source == "menu estimate" and p.points == 0


def test_guard_flags_unusual_context():
    obs = sense.observe(date(2026, 8, 15), "Heavy rain", 34, event="Cultural fest")
    levels = {f.level for f in guard.check_context(obs, today=date(2026, 8, 14))}
    texts = " ".join(f.text for f in guard.check_context(obs, today=date(2026, 8, 14)))
    assert "confirm" in levels and "unlikely" in texts


def test_guard_dates():
    obs = sense.observe(date(2026, 9, 9), "Sunny", 30)
    past = guard.check_context(obs, today=date(2026, 9, 20))
    far = guard.check_context(obs, today=date(2026, 8, 1))
    assert any("replay" in f.text for f in past)
    assert any("days ahead" in f.text for f in far)


def test_quantity_limits():
    qty, found = guard.limit_quantity("Upma", 10_000, 100)
    assert qty == int(menu()["Upma"].base_plates * 2.2) and any(f.level == "confirm" for f in found)
    qty, found = guard.limit_quantity("Upma", 1, 3)
    assert qty == 5


def test_big_jump_needs_confirmation_unless_expected():
    _, found = guard.limit_quantity("Samosa", 500, 200)
    assert any(f.level == "confirm" for f in found)
    _, found = guard.limit_quantity("Samosa", 50, 200, quiet_day=True)
    assert found and all(f.level == "info" for f in found)


def test_food_safety_notes():
    rice = guard.food_safety("Veg Meals", 35)
    assert any("Bacillus" in n for n in rice) and any("Hot day" in n for n in rice)
    samosa = guard.food_safety("Samosa", 35)
    assert not any("Hot day" in n for n in samosa)
    assert guard.general_rules()
