"""FoodWaste AI - start the app with:  streamlit run app.py"""
from __future__ import annotations

import streamlit as st

import settings
from look import style
from look.state import agent, forecaster

st.set_page_config(page_title=settings.APP_NAME, page_icon=str(settings.BRAND_DIR / "favicon.png"),
                   layout="wide", initial_sidebar_state="expanded")
style.inject()
st.logo(str(settings.BRAND_DIR / "logo_dark.svg"), size="large", icon_image=str(settings.BRAND_DIR / "mark.svg"))

forecaster()  # load (or on the very first launch, train) the model once

nav = st.navigation({
    "Kitchen": [
        st.Page("views/plan.py", title="Plan a Day", icon=":material/skillet:", default=True),
        st.Page("views/log_actuals.py", url_path="log-actuals", title="Log Actuals", icon=":material/edit_note:"),
    ],
    "Reports": [
        st.Page("views/dashboard.py", url_path="waste-dashboard", title="Waste Dashboard", icon=":material/insights:"),
        st.Page("views/insights.py", url_path="kitchen-insights", title="Kitchen Insights", icon=":material/query_stats:"),
        st.Page("views/history.py", url_path="plan-history", title="Plan History", icon=":material/menu_book:"),
    ],
    "System": [
        st.Page("views/model_lab.py", url_path="model-lab", title="Model Lab", icon=":material/science:"),
        st.Page("views/about.py", url_path="about", title="About", icon=":material/info:"),
    ],
})

with st.sidebar:
    c = agent().ledger.counts()
    st.html(f'<div class="fw-side">Ledger: {c["plan_days"]} planned days, {c["actual_rows"]} logged dish-days.<br>'
            f'{settings.TAGLINE}.</div>')

nav.run()
