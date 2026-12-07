"""Train, compare and save the demand-forecasting model.

Steps
1. Load the canteen history and fill the past-sales inputs (features.prepare).
2. Hold out the last six months (June-November 2026) as an untouched test period.
3. Compare two simple baselines and three learning models with forward-chaining
   time-series cross-validation on the training period (never training on the future).
4. Pick the model with the lowest cross-validated WAPE and measure it on the test period.
5. Keep the out-of-fold errors of the chosen model: their quantiles (actual/predicted,
   per meal slot) become the uncertainty band the planner uses.
6. Back-test the full planning rule against the kitchen's old rule of thumb.
7. Refit the chosen model on all data and save it with the error quantiles.

Run:  python -m modelling.train
"""
from __future__ import annotations

import json
import time
from datetime import datetime

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import PoissonRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

import settings
from kitchen.knowledge import menu
from kitchen.newsvendor import plan_quantity
from modelling.features import CATEGORICAL, FEATURES, LEVELS, NUMERIC, TARGET, load_history, prepare, wape

TEST_START = "2026-06-01"
CV_SPLITS = 4
RANDOM_STATE = 8068


# ------------------------------------------------------------------ candidate models
class SeasonalBaseline:
    """Not learned: predicts one of the past-sales columns directly."""

    def __init__(self, column: str):
        self.column = column

    def fit(self, X, y):
        return self

    def predict(self, X):
        return X[self.column].to_numpy(dtype=float)


def _linear() -> Pipeline:
    pre = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL),
        ("num", StandardScaler(), NUMERIC),
    ])
    return Pipeline([("prep", pre), ("model", PoissonRegressor(alpha=1e-3, max_iter=3000))])


def _forest() -> Pipeline:
    pre = ColumnTransformer([
        ("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1), CATEGORICAL),
        ("num", "passthrough", NUMERIC),
    ])
    return Pipeline([("prep", pre), ("model", RandomForestRegressor(
        n_estimators=250, min_samples_leaf=3, max_features=0.6, n_jobs=-1, random_state=RANDOM_STATE))])


def _boosting() -> Pipeline:
    pre = ColumnTransformer([
        ("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1), CATEGORICAL),
        ("num", "passthrough", NUMERIC),
    ], verbose_feature_names_out=False)
    model = HistGradientBoostingRegressor(
        loss="poisson", learning_rate=0.04, max_iter=400, max_leaf_nodes=12, min_samples_leaf=30,
        l2_regularization=1.0, categorical_features=list(range(len(CATEGORICAL))), random_state=RANDOM_STATE)
    return Pipeline([("prep", pre), ("model", model)])


CANDIDATES = {
    "Last week (same weekday)": lambda: SeasonalBaseline("lag_7"),
    "4-week average": lambda: SeasonalBaseline("avg_4wk"),
    "Poisson regression": _linear,
    "Random forest": _forest,
    "Gradient boosting": _boosting,
}


def _scores(y, p) -> dict:
    y = np.asarray(y, float)
    p = np.asarray(p, float)
    return {"mae": round(mean_absolute_error(y, p), 2),
            "rmse": round(float(np.sqrt(mean_squared_error(y, p))), 2),
            "wape": round(wape(y, p), 4),
            "r2": round(r2_score(y, p), 4),
            "bias": round(float((p - y).sum() / y.sum()), 4)}


def cross_validate(train: pd.DataFrame) -> tuple[dict, dict]:
    """Forward-chaining CV. Returns scores per candidate and out-of-fold predictions."""
    dates = np.sort(train.date.unique())
    splitter = TimeSeriesSplit(n_splits=CV_SPLITS)
    results, oof = {}, {}
    for name, make in CANDIDATES.items():
        fold_wape, preds = [], pd.Series(np.nan, index=train.index)
        for tr_idx, va_idx in splitter.split(dates):
            tr = train[train.date.isin(dates[tr_idx])]
            va = train[train.date.isin(dates[va_idx])]
            model = make().fit(tr[FEATURES], tr[TARGET])
            p = model.predict(va[FEATURES])
            preds.loc[va.index] = p
            fold_wape.append(wape(va[TARGET], p))
        results[name] = {"cv_wape": round(float(np.mean(fold_wape)), 4),
                         "cv_wape_std": round(float(np.std(fold_wape)), 4),
                         "folds": [round(f, 4) for f in fold_wape]}
        oof[name] = preds
    return results, oof


def ratio_quantiles(frame: pd.DataFrame, pred: pd.Series) -> dict:
    """Quantiles of actual / predicted, overall and for each meal slot."""
    ok = pred.notna() & (pred > 0)
    ratio = frame.loc[ok, TARGET] / pred[ok]
    out = {"All": [round(float(v), 4) for v in np.quantile(ratio, LEVELS)]}
    for slot in settings.SLOTS:
        r = ratio[frame.loc[ok, "slot"] == slot]
        out[slot] = [round(float(v), 4) for v in np.quantile(r, LEVELS)]
    return out


def backtest(test: pd.DataFrame, pred: np.ndarray, quantiles: dict) -> dict:
    """Replay the test period: old kitchen rule vs the agent's planning rule."""
    dishes = menu()
    demand = test[TARGET].to_numpy()
    cost = test.item.map(lambda i: dishes[i].cost + settings.DISPOSAL_COST).to_numpy()
    lost = test.item.map(lambda i: dishes[i].margin + settings.GOODWILL_COST).to_numpy()

    def summarise(qty) -> dict:
        qty = np.asarray(qty, float)
        left = np.clip(qty - demand, 0, None)
        short = np.clip(demand - qty, 0, None)
        return {"cooked": int(qty.sum()), "leftover": int(left.sum()), "short": int(short.sum()),
                "waste_pct": round(float(left.sum() / qty.sum()), 4),
                "sold_out_days_pct": round(float((short > 0).mean()), 4),
                "served_pct": round(float(1 - short.sum() / demand.sum()), 4),
                "waste_cost_inr": int((left * cost).sum()), "shortage_cost_inr": int((short * lost).sum()),
                "total_cost_inr": int((left * cost).sum() + (short * lost).sum()),
                "waste_kg": round(float(left.sum() * settings.PLATE_WEIGHT_KG), 1)}

    out = {"Old kitchen rule": summarise(test.plates_prepared.to_numpy())}
    for label, shift in settings.PRIORITIES.items():
        qty = [plan_quantity(p, LEVELS, quantiles[slot], dishes[item].critical_ratio(shift), settings.MIN_PLATES)
               for p, slot, item in zip(pred, test.slot, test.item)]
        out[f"Agent: {label}"] = summarise(qty)
    old, new = out["Old kitchen rule"], out["Agent: Balanced"]
    out["_headline"] = {
        "leftover_cut_pct": round(1 - new["leftover"] / old["leftover"], 4),
        "plates_saved": old["leftover"] - new["leftover"],
        "kg_saved": round(old["waste_kg"] - new["waste_kg"], 1),
        "co2e_saved_kg": round((old["waste_kg"] - new["waste_kg"]) * settings.CO2E_PER_KG, 1),
        "money_saved_inr": old["total_cost_inr"] - new["total_cost_inr"],
        "days": int(test.date.nunique()),
    }
    return out


def main() -> dict:
    t0 = time.time()
    raw = load_history()
    df = prepare(raw)
    train = df[df.date < TEST_START].reset_index(drop=True)
    test = df[df.date >= TEST_START].reset_index(drop=True)
    print(f"train {len(train):,} rows ({train.date.min()} .. {train.date.max()}), "
          f"test {len(test):,} rows ({test.date.min()} .. {test.date.max()})")

    cv, oof = cross_validate(train)
    learned = [n for n in CANDIDATES if not n.startswith(("Last", "4-week"))]
    best = min(learned, key=lambda n: cv[n]["cv_wape"])
    for name, r in cv.items():
        print(f"  {name:26s} CV WAPE {r['cv_wape']:.3f} +- {r['cv_wape_std']:.3f}")
    print(f"selected: {best}")

    test_scores, test_pred = {}, {}
    for name, make in CANDIDATES.items():
        model = make().fit(train[FEATURES], train[TARGET])
        test_pred[name] = model.predict(test[FEATURES])
        test_scores[name] = _scores(test[TARGET], test_pred[name])
    model = CANDIDATES[best]().fit(train[FEATURES], train[TARGET])
    pred = model.predict(test[FEATURES])

    quantiles = ratio_quantiles(train, oof[best])
    by_slot = {s: _scores(test.loc[test.slot == s, TARGET], pred[test.slot == s]) for s in settings.SLOTS}
    by_day_type = {d: _scores(test.loc[test.day_type == d, TARGET], pred[test.day_type == d])
                   for d in settings.DAY_TYPES if (test.day_type == d).sum() >= 10}
    by_item = {i: _scores(test.loc[test.item == i, TARGET], pred[test.item == i]) for i in sorted(test.item.unique())}

    # interval coverage of the P10-P90 band on the untouched test period
    ratio = test[TARGET].to_numpy() / pred
    lo = np.array([np.interp(0.1, LEVELS, quantiles[s]) for s in test.slot])
    hi = np.array([np.interp(0.9, LEVELS, quantiles[s]) for s in test.slot])
    coverage = float(((ratio >= lo) & (ratio <= hi)).mean())

    imp = permutation_importance(model, test[FEATURES], test[TARGET], n_repeats=5,
                                 random_state=RANDOM_STATE, scoring="neg_mean_absolute_error")
    importance = sorted(({"feature": f, "mae_increase": round(float(m), 2)}
                         for f, m in zip(FEATURES, imp.importances_mean)), key=lambda r: -r["mae_increase"])

    daily = (test.assign(pred=pred).groupby("date")[[TARGET, "pred", "plates_prepared"]].sum().round(0).reset_index())
    sample = test.assign(pred=np.round(pred, 1)).sample(12, random_state=3)[
        ["date", "item", "day_type", "event", "weather", TARGET, "pred"]].to_dict("records")

    bt = backtest(test, pred, quantiles)
    print(f"test WAPE {test_scores[best]['wape']:.3f}, R2 {test_scores[best]['r2']:.3f}, "
          f"P10-P90 coverage {coverage:.1%}")
    print(f"back-test: leftovers cut by {bt['_headline']['leftover_cut_pct']:.1%} "
          f"({bt['_headline']['plates_saved']:,} plates) vs the old rule")

    final = CANDIDATES[best]().fit(df[FEATURES], df[TARGET])
    bundle = {"model": final, "name": best, "features": FEATURES, "levels": LEVELS.tolist(),
              "ratio_quantiles": quantiles, "trained_rows": len(df), "data_until": df.date.max(),
              "created": datetime.now().isoformat(timespec="seconds")}
    settings.ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, settings.MODEL_FILE, compress=3)

    metrics = {
        "created": bundle["created"], "selected_model": best, "train_seconds": round(time.time() - t0, 1),
        "data": {"rows": int(len(raw)), "rows_used": int(len(df)), "items": int(df.item.nunique()),
                 "days": int(raw.date.nunique()), "first_day": raw.date.min(), "last_day": raw.date.max(),
                 "train_rows": int(len(train)), "test_rows": int(len(test)), "test_start": TEST_START,
                 "old_rule_waste_pct_all": round(float(raw.plates_left.sum() / raw.plates_prepared.sum()), 4)},
        "cv": cv, "test": test_scores, "by_slot": by_slot, "by_day_type": by_day_type, "by_item": by_item,
        "interval": {"p10_p90_coverage": round(coverage, 4), "quantiles": quantiles, "levels": LEVELS.tolist()},
        "importance": importance, "backtest": bt, "daily": daily.to_dict("list"), "sample": sample,
    }
    settings.METRICS_FILE.write_text(json.dumps(metrics, indent=2))
    print(f"saved {settings.MODEL_FILE.name} and {settings.METRICS_FILE.name} in {time.time() - t0:.0f}s")
    return metrics


if __name__ == "__main__":
    main()
