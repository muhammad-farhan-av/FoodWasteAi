from datetime import date

import pytest

from kitchen.knowledge import calendar_day, dish, dishes_for, menu


def test_menu_card_loads_every_dish():
    m = menu()
    assert len(m) == 11
    assert {d.slot for d in m.values()} == {"Breakfast", "Lunch", "Snacks"}
    assert all(d.price > d.cost > 0 for d in m.values())


def test_unknown_dish_has_clear_error():
    with pytest.raises(KeyError, match="not on the menu"):
        dish("Pizza")


def test_weekly_menu_schedule():
    assert "Chicken Biryani" in dishes_for("Wed")
    assert "Chicken Biryani" not in dishes_for("Tue")
    assert "Veg Biryani" in dishes_for("Mon")
    assert len(dishes_for("Sun")) < len(dishes_for("Mon"))


@pytest.mark.parametrize("name", list(menu()))
def test_critical_ratio_is_a_probability(name):
    d = dish(name)
    assert 0.1 <= d.critical_ratio() <= 0.9
    assert d.critical_ratio(-0.15) < d.critical_ratio() < d.critical_ratio(0.15)


@pytest.mark.parametrize("day, expected", [
    (date(2026, 1, 26), "Holiday"),
    (date(2026, 12, 28), "Vacation"),          # break wraps over the new year
    (date(2027, 1, 2), "Vacation"),
    (date(2026, 6, 15), "Vacation"),
    (date(2026, 11, 30), "End-semester exams"),
    (date(2026, 3, 10), "Mid-term exams"),
    (date(2026, 9, 9), "Regular"),
])
def test_calendar_day_types(day, expected):
    assert calendar_day(day)[0] == expected


def test_calendar_events_and_notes():
    assert calendar_day(date(2026, 3, 26))[1] == "Cultural fest"
    assert calendar_day(date(2026, 8, 15))[2] == "Independence Day"
