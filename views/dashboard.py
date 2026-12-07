"""Waste Dashboard: how much food the agent's plans have saved, from the logged days."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import settings
from kitchen import review
from look import charts, style
from look.state import agent

style.heading("Reports", "Waste dashboard",
              "Results of the days that have a plan and logged actuals, compared with the canteen's old "
              "rule of thumb on the same days.")

ag = agent()
joined = ag.ledger.joined()
out = review.outcomes(joined)

if out.empty:
    style.empty("Nothing to show yet: no day has both a plan and logged actuals.")
    st.write("")
    c = st.columns([1, 1.4, 1])[1]
    if c.button("Load 3 weeks of sample data", icon=":material/restaurant:", width="stretch", key="dash_sample"):
        with st.spinner("Replaying 21 days of canteen history through the agent..."):
            n = ag.load_sample_days(21)
        st.toast(f"Loaded {n} sample days.")
        st.rerun()
    st.caption("The sample replays the last three weeks of the history file: the agent plans each day, "
               "and the recorded token counts are logged as the actuals.")
    st.stop()

s = review.summary(joined)
style.kpi_row([
    style.kpi("Leftover share", f"{s['waste_pct']:.1%}", f"old rule: <b class='down'>{s['old_waste_pct']:.1%}</b>"),
    style.kpi("Plates saved", f"{s['plates_saved']:,}", f"about {s['kg_saved']:,.0f} kg of food", "gold"),
    style.kpi("Money saved", style.rupees(s["money_saved"]), "food cost of avoided leftovers", "plum"),
    style.kpi("Students served", f"{s['served_pct']:.1%}", "of plates asked for", "alt"),
])
st.write("")
style.kpi_row([
    style.kpi("Days logged", f"{s['days']}", f"{s['rows']} dish-days", "alt"),
    style.kpi("Forecast error", f"{s['wape']:.1%}", "WAPE, lower is better", "alt"),
    style.kpi("Inside likely range", f"{s['in_band']:.0%}", "of days fell in the P10-P90 band", "alt"),
    style.kpi("CO2e avoided", f"{s['co2e_saved']:,.0f} kg", f"assumes {settings.CO2E_PER_KG} kg per kg of food", "gold"),
])

st.write("")
daily = out.groupby("plan_date").agg(cooked=("prepared", "sum"), sold=("sold", "sum"), left=("leftover", "sum"),
                                     old_left=("old_left", "sum"), asked=("demanded", "sum")).reset_index()
daily["plan_date"] = pd.to_datetime(daily["plan_date"])

a, b = st.columns([1.5, 1])
with a:
    fig = go.Figure()
    fig.add_trace(go.Bar(x=daily["plan_date"], y=daily["sold"], name="Sold", marker_color=settings.COLORS["slate"]))
    fig.add_trace(go.Bar(x=daily["plan_date"], y=daily["left"], name="Leftover", marker_color=settings.COLORS["paprika"]))
    fig.add_trace(go.Scatter(x=daily["plan_date"], y=daily["asked"], name="Asked for", mode="lines+markers",
                             line=dict(color=settings.COLORS["espresso"], width=2)))
    fig.update_layout(barmode="stack")
    st.plotly_chart(charts.tidy(fig, 360, title="Plates per day"), width="stretch")
with b:
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=daily["plan_date"], y=daily["old_left"], name="Old rule", fill="tozeroy",
                             line=dict(color="#C9B193"), fillcolor="rgba(217,195,168,.45)"))
    fig.add_trace(go.Scatter(x=daily["plan_date"], y=daily["left"], name="Agent", fill="tozeroy",
                             line=dict(color=settings.COLORS["paprika"]), fillcolor="rgba(200,70,27,.30)"))
    st.plotly_chart(charts.tidy(fig, 360, title="Leftover plates: agent vs old rule"), width="stretch")

c, d = st.columns(2)
with c:
    by_item = out.groupby("item").agg(agent=("leftover", "sum"), old=("old_left", "sum")).reset_index()
    by_item = by_item.sort_values("old")
    fig = go.Figure()
    fig.add_trace(go.Bar(y=by_item["item"], x=by_item["old"], name="Old rule", orientation="h", marker_color="#D9C3A8"))
    fig.add_trace(go.Bar(y=by_item["item"], x=by_item["agent"], name="Agent", orientation="h",
                         marker_color=settings.COLORS["paprika"]))
    st.plotly_chart(charts.tidy(fig, 380, title="Leftover plates by dish"), width="stretch")
with d:
    err = out.assign(pct=(out["forecast"] / out["demanded"].clip(lower=1) - 1) * 100)
    fig = go.Figure(go.Box(x=err["slot"], y=err["pct"], marker_color=settings.COLORS["slate"], boxpoints="outliers"))
    fig.add_hline(y=0, line_dash="dot", line_color=settings.COLORS["muted"])
    fig.update_yaxes(title="forecast vs asked (%)", ticksuffix="%")
    st.plotly_chart(charts.tidy(fig, 380, legend=False, title="Forecast error by meal"), width="stretch")

st.subheader("Recent days")
recent = daily.sort_values("plan_date", ascending=False).head(10)
recent["Leftover %"] = (recent["left"] / recent["cooked"]).map("{:.1%}".format)
recent["Old rule leftover"] = recent["old_left"]
st.dataframe(recent.rename(columns={"plan_date": "Date", "cooked": "Cooked", "sold": "Sold", "left": "Leftover",
                                    "asked": "Asked for"})[["Date", "Cooked", "Sold", "Asked for", "Leftover",
                                                            "Leftover %", "Old rule leftover"]],
             hide_index=True, width="stretch", column_config={"Date": st.column_config.DateColumn(format="ddd DD MMM")})
