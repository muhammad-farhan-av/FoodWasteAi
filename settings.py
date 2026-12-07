"""Central settings for FoodWaste AI.

Everything that a canteen manager might want to tune (paths, costs, thresholds,
colours) lives here so the rest of the code never hard-codes it.
"""
from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "FoodWaste AI"
TAGLINE = "Cook what will be eaten"
FULL_TITLE = "FoodWaste AI: An Intelligent Agent for Canteen Demand Forecasting and Food Waste Reduction"

ROOT = Path(__file__).resolve().parent
KB_DIR = ROOT / "kb"
DATA_CSV = ROOT / "data" / "canteen_history.csv"
ARTIFACT_DIR = ROOT / "modelling" / "artifacts"
MODEL_FILE = ARTIFACT_DIR / "demand_model.joblib"
METRICS_FILE = ARTIFACT_DIR / "metrics.json"
BRAND_DIR = ROOT / "assets" / "brand"


def ledger_path() -> Path:
    """SQLite file for the agent's memory. Tests point it elsewhere with FOODWASTE_DB."""
    return Path(os.environ.get("FOODWASTE_DB", ROOT / "instance" / "ledger.db"))


# ---------------------------------------------------------------- domain vocabulary
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
SLOTS = ["Breakfast", "Lunch", "Snacks"]
WEATHER = ["Sunny", "Cloudy", "Rainy", "Heavy rain"]
DAY_TYPES = ["Regular", "Mid-term exams", "End-semester exams", "Holiday", "Vacation"]
EVENTS = ["None", "Cultural fest", "Sports meet", "Placement drive", "Seminar"]

# ---------------------------------------------------------------- planning economics
# Extra cost of turning a student away, on top of the lost margin
# (goodwill, students walking to an outside shop). Rupees per plate.
GOODWILL_COST = 25.0
# Disposal and handling cost of one wasted plate, on top of its food cost.
DISPOSAL_COST = 2.0
# Assumed average weight of one plate of food, used only for kg estimates.
PLATE_WEIGHT_KG = 0.30
# Assumption for the CO2e figure: kg CO2-equivalent per kg of food wasted.
CO2E_PER_KG = 2.5

# Planning priorities shown to the user -> how the critical ratio is shifted.
PRIORITIES = {
    "Balanced": 0.0,
    "Cut waste first": -0.15,
    "Never run out": +0.15,
}

# ---------------------------------------------------------------- agent thresholds
MIN_PLATES = 5               # never plan below this for an item that is on the menu
MEMORY_WINDOW_DAYS = 28      # how far back the agent looks for its own past errors
MEMORY_MIN_SAMPLES = 3       # logged days needed before memory adjusts a forecast
MEMORY_MAX_SHIFT = 0.15      # memory may move a forecast by at most +-15 %
JUMP_LIMIT = 0.60            # plan more than 60 % away from recent sales -> needs confirmation
HORIZON_DAYS = 14            # planning further ahead than this lowers confidence
WIDE_INTERVAL = 0.55         # (P90 - P10) / P50 above this -> "low" confidence

# ---------------------------------------------------------------- look and feel
COLORS = {
    "paprika": "#C8461B",
    "saffron": "#E9A23B",
    "espresso": "#2B1D14",
    "cream": "#FFF8EF",
    "oat": "#F4E9DA",
    "plum": "#7A2E52",
    "slate": "#3E5C76",
    "olive": "#6E7B2F",
    "muted": "#7A6A5D",
    "good": "#2E7D5B",
    "warn": "#C98A10",
    "bad": "#B3261E",
}
CHART_SEQUENCE = ["#C8461B", "#3E5C76", "#E9A23B", "#7A2E52", "#6E7B2F", "#8C6D5A"]
SLOT_COLORS = {"Breakfast": "#E9A23B", "Lunch": "#C8461B", "Snacks": "#3E5C76"}
