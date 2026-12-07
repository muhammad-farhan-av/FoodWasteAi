"""MEMORY: the agent's kitchen ledger, stored in SQLite.

Two tables:
    plans    one row per (date, dish): the context, the forecast and the decision
    actuals  one row per (date, dish): what was really cooked, sold and asked for

The agent reads the ledger to (a) find recent sales for the "past sales"
inputs and (b) measure its own recent forecast bias for each dish, which it
then corrects (learning from experience).
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS plans (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_date     TEXT NOT NULL,
    item          TEXT NOT NULL,
    slot          TEXT NOT NULL,
    weekday       TEXT NOT NULL,
    day_type      TEXT NOT NULL,
    event         TEXT NOT NULL,
    weather       TEXT NOT NULL,
    temp_c        REAL NOT NULL,
    priority      TEXT NOT NULL,
    forecast      REAL NOT NULL,
    low           REAL NOT NULL,
    high          REAL NOT NULL,
    memory_factor REAL NOT NULL DEFAULT 1.0,
    recommended   INTEGER NOT NULL,
    first_batch   INTEGER NOT NULL,
    old_rule_qty  INTEGER NOT NULL,
    confidence    TEXT NOT NULL,
    flags         TEXT NOT NULL DEFAULT '[]',
    trace         TEXT NOT NULL DEFAULT '[]',
    source        TEXT NOT NULL DEFAULT 'planner',
    created_at    TEXT NOT NULL,
    UNIQUE (plan_date, item)
);
CREATE TABLE IF NOT EXISTS actuals (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_date  TEXT NOT NULL,
    item       TEXT NOT NULL,
    prepared   INTEGER NOT NULL,
    sold       INTEGER NOT NULL,
    demanded   INTEGER NOT NULL,
    leftover   INTEGER NOT NULL,
    note       TEXT NOT NULL DEFAULT '',
    logged_at  TEXT NOT NULL,
    UNIQUE (plan_date, item)
);
CREATE INDEX IF NOT EXISTS ix_plans_date ON plans(plan_date);
CREATE INDEX IF NOT EXISTS ix_actuals_item ON actuals(item, plan_date);
"""


class Ledger:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else settings.ledger_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as con:
            con.executescript(SCHEMA)

    @contextmanager
    def _conn(self):
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        try:
            yield con
            con.commit()
        finally:
            con.close()

    # ------------------------------------------------------------------ writing
    def save_plan(self, rows: list[dict]) -> int:
        """Insert or replace plan rows (one per dish). Returns the number saved."""
        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as con:
            for r in rows:
                con.execute(
                    """INSERT INTO plans (plan_date, item, slot, weekday, day_type, event, weather, temp_c,
                           priority, forecast, low, high, memory_factor, recommended, first_batch, old_rule_qty,
                           confidence, flags, trace, source, created_at)
                       VALUES (:plan_date, :item, :slot, :weekday, :day_type, :event, :weather, :temp_c,
                           :priority, :forecast, :low, :high, :memory_factor, :recommended, :first_batch,
                           :old_rule_qty, :confidence, :flags, :trace, :source, :created_at)
                       ON CONFLICT(plan_date, item) DO UPDATE SET
                           slot=excluded.slot, weekday=excluded.weekday, day_type=excluded.day_type,
                           event=excluded.event, weather=excluded.weather, temp_c=excluded.temp_c,
                           priority=excluded.priority, forecast=excluded.forecast, low=excluded.low,
                           high=excluded.high, memory_factor=excluded.memory_factor,
                           recommended=excluded.recommended, first_batch=excluded.first_batch,
                           old_rule_qty=excluded.old_rule_qty, confidence=excluded.confidence,
                           flags=excluded.flags, trace=excluded.trace, source=excluded.source,
                           created_at=excluded.created_at""",
                    {**r, "flags": json.dumps(r.get("flags", [])), "trace": json.dumps(r.get("trace", [])),
                     "source": r.get("source", "planner"), "created_at": now})
        return len(rows)

    def log_actual(self, plan_date: str, item: str, prepared: int, sold: int, demanded: int | None = None,
                   note: str = "") -> dict:
        """Record what really happened. Validates the numbers before storing them."""
        prepared, sold = int(prepared), int(sold)
        demanded = sold if demanded is None else int(demanded)
        if min(prepared, sold, demanded) < 0:
            raise ValueError("Plate counts cannot be negative.")
        if sold > prepared:
            raise ValueError(f"{item}: sold ({sold}) cannot be more than prepared ({prepared}).")
        if demanded < sold:
            raise ValueError(f"{item}: tokens asked for ({demanded}) cannot be fewer than plates sold ({sold}).")
        row = {"plan_date": plan_date, "item": item, "prepared": prepared, "sold": sold, "demanded": demanded,
               "leftover": prepared - sold, "note": note.strip(), "logged_at": datetime.now().isoformat(timespec="seconds")}
        with self._conn() as con:
            con.execute(
                """INSERT INTO actuals (plan_date, item, prepared, sold, demanded, leftover, note, logged_at)
                   VALUES (:plan_date, :item, :prepared, :sold, :demanded, :leftover, :note, :logged_at)
                   ON CONFLICT(plan_date, item) DO UPDATE SET prepared=excluded.prepared, sold=excluded.sold,
                       demanded=excluded.demanded, leftover=excluded.leftover, note=excluded.note,
                       logged_at=excluded.logged_at""", row)
        return row

    def delete_days(self, days: list[str]) -> int:
        if not days:
            return 0
        marks = ",".join("?" * len(days))
        with self._conn() as con:
            n = con.execute(f"DELETE FROM plans WHERE plan_date IN ({marks})", days).rowcount
            con.execute(f"DELETE FROM actuals WHERE plan_date IN ({marks})", days)
        return n

    def clear(self) -> None:
        with self._conn() as con:
            con.execute("DELETE FROM plans")
            con.execute("DELETE FROM actuals")

    # ------------------------------------------------------------------ reading
    def plans(self, plan_date: str | None = None) -> pd.DataFrame:
        q, args = "SELECT * FROM plans", ()
        if plan_date:
            q, args = q + " WHERE plan_date = ?", (plan_date,)
        with self._conn() as con:
            df = pd.read_sql_query(q + " ORDER BY plan_date DESC, slot, item", con, params=args)
        return df

    def actuals(self) -> pd.DataFrame:
        with self._conn() as con:
            return pd.read_sql_query("SELECT * FROM actuals ORDER BY plan_date DESC, item", con)

    def joined(self) -> pd.DataFrame:
        """Plans with their actual outcome (if logged)."""
        with self._conn() as con:
            return pd.read_sql_query(
                """SELECT p.*, a.prepared, a.sold, a.demanded, a.leftover, a.note
                   FROM plans p LEFT JOIN actuals a ON a.plan_date = p.plan_date AND a.item = p.item
                   ORDER BY p.plan_date DESC, p.slot, p.item""", con)

    def plan_days(self) -> list[str]:
        with self._conn() as con:
            return [r[0] for r in con.execute("SELECT DISTINCT plan_date FROM plans ORDER BY plan_date DESC")]

    def counts(self) -> dict:
        with self._conn() as con:
            plans = con.execute("SELECT COUNT(*), COUNT(DISTINCT plan_date) FROM plans").fetchone()
            acts = con.execute("SELECT COUNT(*) FROM actuals").fetchone()[0]
        return {"plan_rows": plans[0], "plan_days": plans[1], "actual_rows": acts}

    def recent_demand(self, item: str, before: date, weeks: int = 8) -> list[tuple[str, int]]:
        """(date, demanded) for this dish logged in the weeks before a date."""
        since = (before - timedelta(weeks=weeks)).isoformat()
        with self._conn() as con:
            rows = con.execute("""SELECT plan_date, demanded FROM actuals WHERE item = ? AND plan_date < ?
                                  AND plan_date >= ? ORDER BY plan_date""", (item, before.isoformat(), since))
            return [(r[0], r[1]) for r in rows]

    def forecast_errors(self, item: str, before: date, window_days: int = settings.MEMORY_WINDOW_DAYS) -> list[float]:
        """Ratios actual demand / model forecast for recent logged days of a dish."""
        since = (before - timedelta(days=window_days)).isoformat()
        with self._conn() as con:
            rows = con.execute(
                """SELECT a.demanded, p.forecast, p.memory_factor FROM actuals a
                   JOIN plans p ON p.plan_date = a.plan_date AND p.item = a.item
                   WHERE a.item = ? AND a.plan_date < ? AND a.plan_date >= ? AND p.forecast > 0""",
                (item, before.isoformat(), since))
            # compare with the raw model forecast (before any earlier memory correction)
            return [r[0] / (r[1] / r[2]) for r in rows if r[2]]
