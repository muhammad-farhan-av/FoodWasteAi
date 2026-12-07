import json

import numpy as np
import pandas as pd
import pytest

import settings
from modelling import make_dataset
from modelling.features import FEATURES, TARGET, load_history, prepare, wape


@pytest.fixture(scope="module")
def history():
    return load_history()


@pytest.fixture(scope="module")
def metrics():
    return json.loads(settings.METRICS_FILE.read_text())


def test_history_columns_and_consistency(history):
    for col in FEATURES + [TARGET, "plates_prepared", "plates_sold", "plates_left", "sold_out"]:
        assert col in history.columns
    assert (history.plates_sold == np.minimum(history.plates_prepared, history.plates_demanded)).all()
    assert (history.plates_left == history.plates_prepared - history.plates_sold).all()
    assert (history[[TARGET, "plates_prepared"]] >= 0).all().all()


def test_history_respects_menu_schedule(history):
    regular = history[history.day_type == "Regular"]
    assert set(regular[regular.item == "Chicken Biryani"].weekday) <= {"Wed", "Fri", "Sun"}
    hostel = history[history.day_type.isin(["Holiday", "Vacation"])]
    assert "Upma" not in set(hostel.item)


def test_generator_is_reproducible():
    a = make_dataset.build(seed=1).head(300)
    b = make_dataset.build(seed=1).head(300)
    pd.testing.assert_frame_equal(a, b)


def test_demand_reacts_to_context():
    args = dict(weekday="Tue", temp=29.0, years_in=1.0)
    rain = make_dataset.expected_demand("Samosa", day_type="Regular", event="None", weather="Rainy", **args)
    dry = make_dataset.expected_demand("Samosa", day_type="Regular", event="None", weather="Cloudy", **args)
    fest = make_dataset.expected_demand("Samosa", day_type="Regular", event="Cultural fest", weather="Cloudy", **args)
    hol = make_dataset.expected_demand("Samosa", day_type="Holiday", event="None", weather="Cloudy", **args)
    assert rain > dry and fest > dry and hol < dry / 2


def test_event_none_is_a_category_not_missing(history):
    assert history["event"].notna().all() and (history["event"] == "None").mean() > 0.9


def test_prepare_fills_and_drops(history):
    p = prepare(history)
    assert p["lag_7"].notna().all() and p["avg_4wk"].notna().all()
    assert len(p) < len(history)


def test_wape():
    assert wape([10, 10], [12, 8]) == pytest.approx(0.2)


def test_selected_model_beats_baselines(metrics):
    best = metrics["selected_model"]
    assert best not in ("Last week (same weekday)", "4-week average")
    for base in ("Last week (same weekday)", "4-week average"):
        assert metrics["test"][best]["wape"] < metrics["test"][base]["wape"] * 0.7
    assert metrics["test"][best]["r2"] > 0.85


def test_uncertainty_band_is_calibrated(metrics):
    assert 0.7 <= metrics["interval"]["p10_p90_coverage"] <= 0.95
    for q in metrics["interval"]["quantiles"].values():
        assert q == sorted(q)


def test_backtest_cuts_waste_without_serving_fewer(metrics):
    bt = metrics["backtest"]
    old, new = bt["Old kitchen rule"], bt["Agent: Balanced"]
    assert new["leftover"] < old["leftover"] * 0.6
    assert new["served_pct"] >= old["served_pct"]
    assert new["total_cost_inr"] < old["total_cost_inr"]
    cut, keep = bt["Agent: Cut waste first"], bt["Agent: Never run out"]
    assert cut["leftover"] < new["leftover"] < keep["leftover"]
    assert cut["short"] > new["short"] > keep["short"]


def test_forecaster_predicts_positive(forecaster):
    row = {"item": "Veg Meals", "slot": "Lunch", "weekday": "Mon", "day_type": "Regular", "event": "None",
           "weather": "Sunny", "month": 9, "price_inr": 70.0, "temp_c": 29.0, "lag_7": 420, "avg_4wk": 410}
    p = forecaster.predict([row])[0]
    assert 250 < p < 600
    lo, hi = forecaster.band(p, "Lunch")
    assert lo < p < hi
