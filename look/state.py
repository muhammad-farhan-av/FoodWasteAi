"""Shared Streamlit state: one forecaster per process, one agent per ledger file."""
from __future__ import annotations

import streamlit as st

import settings
from kitchen.agent import KitchenAgent
from kitchen.forecast import DemandForecaster, load_bundle
from kitchen.ledger import Ledger


@st.cache_resource(show_spinner="Loading the demand model (first launch trains it, about 20 seconds)...")
def forecaster() -> DemandForecaster:
    return DemandForecaster(load_bundle())


def agent() -> KitchenAgent:
    # The ledger path can change between test runs (FOODWASTE_DB), so it is not cached.
    return KitchenAgent(Ledger(settings.ledger_path()), forecaster())


def reset_model_cache() -> None:
    forecaster.clear()
