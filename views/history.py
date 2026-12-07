"""Plan History: every saved plan, its outcome and the agent's reasoning, with export and delete."""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st

import settings
from look import style
from look.state import agent

style.heading("Reports", "Plan history", "Search the ledger, open any day's activity log, export or tidy up.")

ag = agent()
df = ag.ledger.joined()
if df.empty:
    style.empty("The ledger is empty. Saved plans will appear here.")
    st.stop()

df["plan_date"] = pd.to_datetime(df["plan_date"])
f1, f2, f3, f4 = st.columns([1.3, 1.2, 1.2, 1])
with f1:
    lo, hi = df["plan_date"].min().date(), df["plan_date"].max().date()
    span = st.date_input("Dates", value=(lo, hi), min_value=lo, max_value=hi, key="hist_span", format="DD/MM/YYYY")
with f2:
    dishes = st.multiselect("Dishes", sorted(df["item"].unique()), key="hist_items")
with f3:
    dtypes = st.multiselect("Day type", settings.DAY_TYPES, key="hist_types")
with f4:
    status = st.selectbox("Status", ["All", "Logged", "Not logged"], key="hist_status")

view = df.copy()
if isinstance(span, tuple) and len(span) == 2:
    view = view[(view["plan_date"].dt.date >= span[0]) & (view["plan_date"].dt.date <= span[1])]
if dishes:
    view = view[view["item"].isin(dishes)]
if dtypes:
    view = view[view["day_type"].isin(dtypes)]
if status == "Logged":
    view = view[view["demanded"].notna()]
elif status == "Not logged":
    view = view[view["demanded"].isna()]

st.caption(f"{len(view):,} rows on {view['plan_date'].nunique()} days")
table = view[["plan_date", "item", "day_type", "event", "weather", "priority", "forecast", "recommended",
              "prepared", "sold", "demanded", "leftover", "confidence", "source"]].rename(columns={
    "plan_date": "Date", "item": "Dish", "day_type": "Day type", "event": "Event", "weather": "Weather",
    "priority": "Priority", "forecast": "Forecast", "recommended": "Planned", "prepared": "Cooked", "sold": "Sold",
    "demanded": "Asked", "leftover": "Leftover", "confidence": "Confidence", "source": "Source"})
st.dataframe(table, hide_index=True, width="stretch", height=360,
             column_config={"Date": st.column_config.DateColumn(format="ddd DD MMM YYYY"),
                            "Forecast": st.column_config.NumberColumn(format="%.0f")})
st.download_button("Export as CSV", table.to_csv(index=False).encode(), "foodwaste_plans.csv", "text/csv",
                   icon=":material/download:", key="hist_csv")

st.subheader("Open a day")
days = sorted(view["plan_date"].dt.strftime("%Y-%m-%d").unique(), reverse=True)
if days:
    pick = st.selectbox("Day", days, format_func=lambda d: f"{pd.Timestamp(d):%a %d %b %Y}", key="hist_day")
    rows = df[df["plan_date"].dt.strftime("%Y-%m-%d") == pick]
    trace = json.loads(rows.iloc[0]["trace"])
    from kitchen.agent import Step
    st.html(style.trace([Step(**s) for s in trace]))
    flags = sorted({f for fl in rows["flags"] for f in json.loads(fl)})
    for f in flags:
        st.markdown(f"- {f}")

st.divider()
with st.expander("Delete records"):
    gone = st.multiselect("Days to delete", days, key="hist_delete_days",
                          format_func=lambda d: f"{pd.Timestamp(d):%a %d %b %Y}")
    if st.button("Delete selected days", disabled=not gone, key="hist_delete"):
        n = ag.ledger.delete_days(gone)
        st.toast(f"Deleted {n} plan rows.")
        st.rerun()
    st.markdown("---")
    sure = st.checkbox("Yes, delete every plan and every logged actual", key="hist_clear_sure")
    if st.button("Clear the whole ledger", type="primary", disabled=not sure, key="hist_clear"):
        ag.ledger.clear()
        st.session_state.pop("day_plan", None)
        st.toast("Ledger cleared.")
        st.rerun()
