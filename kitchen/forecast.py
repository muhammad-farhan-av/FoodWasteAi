"""FORECAST: the learned part of the agent.

Wraps the trained gradient-boosting model. Besides the median forecast it
returns an uncertainty band (from the model's own past errors) and a
"what changed it" explanation: the forecast is recomputed with one context
factor at a time set back to an ordinary day, and the difference is that
factor's effect.
"""
from __future__ import annotations

import threading

import joblib
import numpy as np
import pandas as pd

import settings
from kitchen.newsvendor import demand_quantile
from modelling.features import FEATURES

_lock = threading.Lock()

# The "ordinary day" each factor is compared against in explanations.
NEUTRAL = {"weather": "Cloudy", "event": "None", "day_type": "Regular"}
FACTOR_LABEL = {"weather": "Weather", "event": "Event", "day_type": "Day type", "temp_c": "Temperature",
                "weekday": "Weekday"}


def load_bundle(retrain_if_missing: bool = True) -> dict:
    with _lock:
        if not settings.MODEL_FILE.exists():
            if not retrain_if_missing:
                raise FileNotFoundError(settings.MODEL_FILE)
            from modelling import train
            train.main()
        return joblib.load(settings.MODEL_FILE)


class DemandForecaster:
    def __init__(self, bundle: dict | None = None):
        self.bundle = bundle or load_bundle()
        self.model = self.bundle["model"]
        self.levels = np.asarray(self.bundle["levels"])
        self.quantiles = self.bundle["ratio_quantiles"]

    @property
    def name(self) -> str:
        return self.bundle["name"]

    def predict(self, rows: list[dict]) -> np.ndarray:
        frame = pd.DataFrame(rows)[FEATURES]
        return np.clip(self.model.predict(frame), 0, None)

    def factors(self, slot: str) -> list[float]:
        return self.quantiles.get(slot, self.quantiles["All"])

    def band(self, p50: float, slot: str, low: float = 0.1, high: float = 0.9) -> tuple[float, float]:
        f = self.factors(slot)
        return demand_quantile(p50, self.levels, f, low), demand_quantile(p50, self.levels, f, high)

    def explain(self, row: dict, p50: float) -> list[tuple[str, str, float]]:
        """Effect of each non-ordinary context factor, as (factor, value, % change)."""
        variants, labels = [], []
        for key, neutral in NEUTRAL.items():
            if row[key] != neutral:
                variants.append({**row, key: neutral})
                labels.append((FACTOR_LABEL[key], str(row[key])))
        if row["temp_c"] >= 32.5 or row["temp_c"] <= 22:
            variants.append({**row, "temp_c": 29.0})
            labels.append(("Temperature", f"{row['temp_c']:.0f} °C"))
        if not variants:
            return []
        base = self.predict(variants)
        out = []
        for (factor, value), b in zip(labels, base):
            if b > 0:
                change = p50 / b - 1
                if abs(change) >= 0.03:
                    out.append((factor, value, round(float(change), 3)))
        return sorted(out, key=lambda t: -abs(t[2]))
