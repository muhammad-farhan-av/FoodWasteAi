"""Log Actuals: after service, the manager records what really happened; the agent reviews itself."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from kitchen import review
from look import style
from look.state import agent

style.heading("Kitchen", "Log actuals",
              "Enter what was cooked, sold and asked for. The agent compares this with its plan and "
              "uses the difference to correct its next forecasts.")

ag = agent()
days = ag.ledger.plan_days()
if not days:
    style.empty("No saved plans yet. Make and save a plan on the Plan a Day page first.")
    st.stop()

joined = ag.ledger.joined()
logged_days = set(joined.dropna(subset=["demanded"])["plan_date"])
label = {d: f"{pd.Timestamp(d):%a %d %b %Y}" + ("  (logged)" if d in logged_days else "") for d in days}
chosen = st.selectbox("Planned day", days, format_func=label.get, key="log_day")

rows = joined[joined["plan_date"] == chosen]
editor_df = pd.DataFrame({
    "Dish": rows["item"],
    "Planned": rows["recommended"].astype(int),
    "Cooked": rows["prepared"].fillna(rows["recommended"]).astype(int),
    "Sold": rows["sold"].fillna(0).astype(int),
    "Tokens asked": rows["demanded"].fillna(0).astype(int),
    "Note": rows["note"].fillna(""),
}).reset_index(drop=True)

st.caption("Tokens asked = plates students asked for at the counter, including any after the dish sold out. "
           "If you do not count them, enter the number sold.")
edited = st.data_editor(
    editor_df, hide_index=True, width="stretch", key=f"log_editor_{chosen}",
    disabled=["Dish", "Planned"],
    column_config={
        "Cooked": st.column_config.NumberColumn(min_value=0, step=1),
        "Sold": st.column_config.NumberColumn(min_value=0, step=1),
        "Tokens asked": st.column_config.NumberColumn(min_value=0, step=1),
    })

if st.button("Save actuals and review", type="primary", icon=":material/fact_check:", key="log_save"):
    problems = []
    records = edited.to_dict("records")
    for r in records:
        r["Tokens asked"] = int(r["Tokens asked"] or 0) or int(r["Sold"])   # blank -> same as sold
        if r["Sold"] > r["Cooked"]:
            problems.append(f"{r['Dish']}: sold is more than cooked.")
        if r["Tokens asked"] < r["Sold"]:
            problems.append(f"{r['Dish']}: tokens asked cannot be fewer than plates sold.")
    if problems:
        for p in problems:
            st.error(p)
    else:
        notes = ag.record_actuals(chosen, [
            {"item": r["Dish"], "prepared": int(r["Cooked"]), "sold": int(r["Sold"]),
             "demanded": r["Tokens asked"], "note": str(r["Note"] or "")} for r in records])
        st.session_state["log_review"] = (chosen, notes)
        st.rerun()

result = st.session_state.get("log_review")
if result and result[0] == chosen:
    st.subheader("Agent's review of the day")
    for n in result[1]:
        st.markdown(f"- {n}")

day_out = review.outcomes(ag.ledger.joined().query("plan_date == @chosen"))
if not day_out.empty:
    show = day_out[["item", "forecast", "low", "high", "recommended", "prepared", "sold", "demanded", "leftover",
                    "old_rule_qty", "plates_saved"]].rename(columns={
        "item": "Dish", "forecast": "Forecast", "low": "Low", "high": "High", "recommended": "Planned",
        "prepared": "Cooked", "sold": "Sold", "demanded": "Asked", "leftover": "Leftover",
        "old_rule_qty": "Old rule", "plates_saved": "Leftover avoided"})
    st.dataframe(show, hide_index=True, width="stretch")
