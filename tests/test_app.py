"""UI tests with Streamlit's AppTest: every page renders, and the main flows work end to end."""
from __future__ import annotations

from datetime import date

import pytest
from streamlit.testing.v1 import AppTest

import settings

PAGES = ["views/plan.py", "views/log_actuals.py", "views/dashboard.py", "views/insights.py",
         "views/history.py", "views/model_lab.py", "views/about.py"]


@pytest.fixture
def app(db_path):
    at = AppTest.from_file(str(settings.ROOT / "app.py"), default_timeout=90)
    at.run()
    assert not at.exception
    return at


def _button(at, label):
    return next(b for b in at.button if b.label == label)


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders_on_empty_ledger(app, page):
    app.switch_page(page).run()
    assert not app.exception, app.exception


def test_plan_save_and_log_flow(app):
    app.date_input(key="plan_date").set_value(date(2026, 9, 8)).run()
    app.selectbox(key="plan_weather").set_value("Rainy")
    _button(app, "Make cooking plan").click().run()
    assert not app.exception
    plan = app.session_state["day_plan"]
    assert plan.obs.weather == "Rainy" and plan.items
    assert len(app.tabs) == 4
    _button(app, "Save plan to the ledger").click().run()
    assert not app.exception and app.session_state["day_plan"].saved

    app.switch_page("views/log_actuals.py").run()
    assert not app.exception
    _button(app, "Save actuals and review").click().run()
    assert not app.exception
    day, notes = app.session_state["log_review"]
    assert day == "2026-09-08" and notes


def test_sample_data_then_every_page(app):
    app.switch_page("views/dashboard.py").run()
    _button(app, "Load 3 weeks of sample data").click().run()
    assert not app.exception
    from kitchen.ledger import Ledger
    assert Ledger().counts()["plan_days"] == 21
    for page in PAGES:
        app.switch_page(page).run()
        assert not app.exception, (page, app.exception)
