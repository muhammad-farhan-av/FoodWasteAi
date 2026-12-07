from datetime import date

import pytest

from kitchen import review
from kitchen.planner import confidence_of, memory_correction, old_kitchen_rule
from kitchen.guard import Finding


def _plan_row(day, item="Samosa", forecast=100.0, rec=110, old=150, factor=1.0):
    return {"plan_date": day, "item": item, "slot": "Snacks", "weekday": "Mon", "day_type": "Regular",
            "event": "None", "weather": "Sunny", "temp_c": 29.0, "priority": "Balanced", "forecast": forecast,
            "low": forecast * .8, "high": forecast * 1.2, "memory_factor": factor, "recommended": rec,
            "first_batch": rec, "old_rule_qty": old, "confidence": "High"}


def test_save_plan_upserts(ledger):
    ledger.save_plan([_plan_row("2026-12-01")])
    ledger.save_plan([_plan_row("2026-12-01", rec=120)])
    plans = ledger.plans()
    assert len(plans) == 1 and plans.iloc[0]["recommended"] == 120


@pytest.mark.parametrize("prepared, sold, demanded, msg", [
    (10, 12, 12, "cannot be more than prepared"),
    (10, 8, 5, "cannot be fewer"),
    (-1, 0, 0, "negative"),
])
def test_log_actual_validation(ledger, prepared, sold, demanded, msg):
    with pytest.raises(ValueError, match=msg):
        ledger.log_actual("2026-12-01", "Samosa", prepared, sold, demanded)


def test_counts_delete_and_clear(ledger):
    for d in ("2026-12-01", "2026-12-02"):
        ledger.save_plan([_plan_row(d)])
        ledger.log_actual(d, "Samosa", 110, 100, 100)
    assert ledger.counts() == {"plan_rows": 2, "plan_days": 2, "actual_rows": 2}
    assert ledger.delete_days(["2026-12-01"]) == 1
    assert ledger.counts()["actual_rows"] == 1
    ledger.clear()
    assert ledger.counts()["plan_rows"] == 0


def test_forecast_errors_use_raw_forecast(ledger):
    ledger.save_plan([_plan_row("2026-12-01", forecast=110.0, factor=1.1)])   # raw model said 100
    ledger.log_actual("2026-12-01", "Samosa", 110, 110, 120)
    assert ledger.forecast_errors("Samosa", date(2026, 12, 5)) == [pytest.approx(1.2)]
    assert ledger.forecast_errors("Samosa", date(2026, 12, 1)) == []      # only days before


def test_review_summary_and_reflection(ledger):
    ledger.save_plan([_plan_row("2026-12-01"), _plan_row("2026-12-01", item="Veg Puff", forecast=50, rec=55, old=80)])
    ledger.log_actual("2026-12-01", "Samosa", 110, 104, 104)
    ledger.log_actual("2026-12-01", "Veg Puff", 55, 55, 70)
    s = review.summary(ledger.joined())
    assert s["days"] == 1 and s["leftover"] == 6
    assert s["old_leftover"] == (150 - 104) + (80 - 70)
    assert s["plates_saved"] == s["old_leftover"] - 6
    notes = review.reflect(ledger.joined())
    assert any("Sold out: Veg Puff (15 short)" in n for n in notes)
    assert any("Biggest miss: Veg Puff" in n for n in notes)


def test_review_of_unlogged_day(ledger):
    ledger.save_plan([_plan_row("2026-12-01")])
    assert review.summary(ledger.joined()) == {"days": 0}
    assert "No actual" in review.reflect(ledger.joined())[0]


def test_memory_correction_rules():
    assert memory_correction([1.3, 1.3]) == (1.0, 2)                 # too few days
    f, n = memory_correction([1.3] * 5)
    assert n == 5 and 1.0 < f <= 1.15                                  # shrunk and clipped
    assert memory_correction([1.01] * 6)[0] == 1.0                     # tiny bias ignored
    assert memory_correction([0.5] * 30)[0] == pytest.approx(0.85)


def test_old_kitchen_rule():
    assert old_kitchen_rule(100, "Regular", "None") == 130
    assert old_kitchen_rule(100, "Regular", "Cultural fest") == round(130 * 1.25)
    assert old_kitchen_rule(100, "Holiday", "None") == round(130 * 0.45)


def test_confidence_levels():
    assert confidence_of(0.3, [], False) == "High"
    assert confidence_of(0.45, [], False) == "Medium"
    assert confidence_of(0.3, [Finding("confirm", "x")], False) == "Low"
    assert confidence_of(0.3, [], True) == "Low"
