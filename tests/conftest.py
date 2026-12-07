"""Shared fixtures. Every test gets its own empty SQLite ledger; the model is loaded once."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kitchen.agent import KitchenAgent  # noqa: E402
from kitchen.forecast import DemandForecaster  # noqa: E402
from kitchen.ledger import Ledger  # noqa: E402


@pytest.fixture(scope="session")
def forecaster():
    return DemandForecaster()


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "ledger.db"
    monkeypatch.setenv("FOODWASTE_DB", str(path))
    return path


@pytest.fixture
def ledger(db_path):
    return Ledger(db_path)


@pytest.fixture
def kitchen_agent(ledger, forecaster):
    return KitchenAgent(ledger, forecaster)
