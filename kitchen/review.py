"""REVIEW: the agent grades its own plans once the real numbers are logged.

For every logged dish it compares the forecast with the tokens actually asked
for, the cooked quantity with what was sold, and the result with what the
old rule of thumb would have produced on the same day.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import settings
from kitchen.knowledge import dish


def outcomes(joined: pd.DataFrame) -> pd.DataFrame:
    """Rows of plans that have actuals, with error and saving columns added."""
    df = joined.dropna(subset=["demanded"]).copy()
    if df.empty:
        return df
    for col in ("prepared", "sold", "demanded", "leftover"):
        df[col] = df[col].astype(int)
    df["error"] = df["forecast"] - df["demanded"]
    df["abs_pct_error"] = (df["error"].abs() / df["demanded"].clip(lower=1)).round(3)
    df["in_band"] = (df["demanded"] >= df["low"]) & (df["demanded"] <= df["high"])
    df["short"] = (df["demanded"] - df["sold"]).clip(lower=0)
    df["old_left"] = (df["old_rule_qty"] - df["demanded"]).clip(lower=0)
    df["old_short"] = (df["demanded"] - df["old_rule_qty"]).clip(lower=0)
    df["plates_saved"] = df["old_left"] - df["leftover"]
    df["waste_cost"] = df.apply(lambda r: r.leftover * (dish(r["item"]).cost + settings.DISPOSAL_COST), axis=1)
    df["old_waste_cost"] = df.apply(lambda r: r.old_left * (dish(r["item"]).cost + settings.DISPOSAL_COST), axis=1)
    df["followed"] = (df["prepared"] - df["recommended"]).abs() <= np.maximum(5, 0.1 * df["recommended"])
    return df


def summary(joined: pd.DataFrame) -> dict:
    df = outcomes(joined)
    if df.empty:
        return {"days": 0}
    demand = df["demanded"].sum()
    kg_saved = df["plates_saved"].sum() * settings.PLATE_WEIGHT_KG
    return {
        "days": int(df["plan_date"].nunique()),
        "rows": int(len(df)),
        "wape": round(float(df["error"].abs().sum() / max(demand, 1)), 4),
        "bias": round(float(df["error"].sum() / max(demand, 1)), 4),
        "in_band": round(float(df["in_band"].mean()), 4),
        "waste_pct": round(float(df["leftover"].sum() / max(df["prepared"].sum(), 1)), 4),
        "old_waste_pct": round(float(df["old_left"].sum() / max(df["old_rule_qty"].sum(), 1)), 4),
        "served_pct": round(float(df["sold"].sum() / max(demand, 1)), 4),
        "leftover": int(df["leftover"].sum()),
        "old_leftover": int(df["old_left"].sum()),
        "plates_saved": int(df["plates_saved"].sum()),
        "kg_saved": round(float(kg_saved), 1),
        "co2e_saved": round(float(kg_saved * settings.CO2E_PER_KG), 1),
        "money_saved": int(df["old_waste_cost"].sum() - df["waste_cost"].sum()),
        "followed_pct": round(float(df["followed"].mean()), 4),
    }


def reflect(day_rows: pd.DataFrame) -> list[str]:
    """Short self-assessment of one logged day."""
    df = outcomes(day_rows)
    if df.empty:
        return ["No actual numbers logged for this day yet."]
    notes = []
    total_err = df["error"].sum() / max(df["demanded"].sum(), 1)
    wape = df["error"].abs().sum() / max(df["demanded"].sum(), 1)
    grade = "good" if wape <= 0.12 else "fair" if wape <= 0.25 else "poor"
    notes.append(f"Overall forecast error {wape:.0%} ({grade}); the agent was "
                 f"{'over' if total_err > 0 else 'under'} by {abs(total_err):.0%} in total.")
    worst = df.loc[df["abs_pct_error"].idxmax()]
    if worst["abs_pct_error"] > 0.2:
        notes.append(f"Biggest miss: {worst['item']} (forecast {worst['forecast']:.0f}, demand "
                     f"{worst['demanded']}). Memory will correct this dish if it repeats.")
    short = df[df["short"] > 0]
    if len(short):
        notes.append("Sold out: " + ", ".join(f"{r.item} ({r.short} short)" for r in short.itertuples()) + ".")
    not_followed = df[~df["followed"]]
    if len(not_followed):
        notes.append("Kitchen cooked a different amount than planned for: " + ", ".join(not_followed["item"]) + ".")
    saved = int(df["plates_saved"].sum())
    notes.append(f"Compared with the old rule of thumb: {saved:+d} plates of leftovers avoided.")
    return notes
