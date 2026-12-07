"""Feature definitions shared by training, evaluation and the live agent."""
from __future__ import annotations

import numpy as np
import pandas as pd

CATEGORICAL = ["item", "slot", "weekday", "day_type", "event", "weather"]
NUMERIC = ["month", "price_inr", "temp_c", "lag_7", "avg_4wk"]
FEATURES = CATEGORICAL + NUMERIC
TARGET = "plates_demanded"

# Quantile levels stored with the model so the planner can read any service level.
LEVELS = np.round(np.arange(0.05, 0.951, 0.05), 2)


def load_history(path=None, **kw) -> pd.DataFrame:
    """Read the history file. The event value "None" is a real category, so pandas must not
    turn it into a missing value (its default for the text "None")."""
    import settings
    return pd.read_csv(path or settings.DATA_CSV, keep_default_na=False, na_values={"lag_7": [""], "avg_4wk": [""]}, **kw)


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    """Fill the 'past sales' inputs the same way the live agent does.

    lag_7 (same weekday last week) is missing when the item was not served a
    week ago; the four-week average stands in for it. Rows with no history at
    all (the first weeks of the record) are dropped.
    """
    out = df.copy()
    out["lag_7"] = out["lag_7"].fillna(out["avg_4wk"])
    out = out.dropna(subset=["avg_4wk"]).reset_index(drop=True)
    return out


def wape(y_true, y_pred) -> float:
    """Weighted absolute percentage error: total absolute error / total demand."""
    y_true = np.asarray(y_true, dtype=float)
    return float(np.abs(y_true - np.asarray(y_pred)).sum() / max(y_true.sum(), 1e-9))
