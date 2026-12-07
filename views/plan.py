"""Plan a Day: the main screen where the manager asks the agent for tomorrow's quantities."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import settings
from kitchen.knowledge import calendar_day, menu
from look import charts, style
from look.state import agent

style.heading("Kitchen", "Plan a day",
              "Tell the agent about the day. It forecasts demand for every dish, decides how much to cook, "
              "checks the plan for safety and suggests ways to cut waste.")

FROM_CAL = "From calendar"

c1, c2, c3 = st.columns([1.1, 1.1, 1.2])
with c1:
    day = st.date_input("Date to plan", value=date.today() + timedelta(days=1), key="plan_date", format="DD/MM/YYYY")
    cal_type, cal_event, cal_note = calendar_day(day)
    st.caption(f"Calendar: **{cal_type}**" + (f", {cal_event}" if cal_event != "None" else "")
               + (f" ({cal_note})" if cal_note else ""))
    weather = st.selectbox("Weather forecast", settings.WEATHER, key="plan_weather")
with c2:
    temp = st.slider("Expected temperature (°C)", 15, 42, 29, key="plan_temp")
    day_type = st.selectbox("Day type", [FROM_CAL] + settings.DAY_TYPES, key="plan_day_type")
    event = st.selectbox("Campus event", [FROM_CAL] + settings.EVENTS, key="plan_event")
with c3:
    priority = st.radio("Planning priority", list(settings.PRIORITIES), key="plan_priority",
                        help="Balanced weighs a wasted plate against a student turned away. "
                             "The other two lean one way.")
    dishes = st.multiselect("Dishes (leave empty for the usual menu)", list(menu()), key="plan_dishes")

go_btn = st.button("Make cooking plan", type="primary", icon=":material/skillet:")

if go_btn:
    with st.spinner("Sensing the day, forecasting and planning..."):
        st.session_state["day_plan"] = agent().plan_day(
            day, weather, float(temp),
            day_type=None if day_type == FROM_CAL else day_type,
            event=None if event == FROM_CAL else event,
            items=dishes or None, priority=priority)

plan = st.session_state.get("day_plan")
if plan is None:
    st.write("")
    style.empty("No plan yet. Pick a date and the weather, then press Make cooking plan.")
    st.stop()

o, t = plan.obs, plan.totals
st.divider()
st.html(f'<div class="fw-band"><span>Plan for <b>{o.weekday} {o.day:%d %b %Y}</b></span>'
        f'<span>Day type <b>{o.day_type}</b></span><span>Event <b>{o.event}</b></span>'
        f'<span>Weather <b>{o.weather}, {o.temp_c:.0f} °C</b></span><span>Priority <b>{o.priority}</b></span></div>')

if not plan.items:
    style.empty("No dishes to plan for this day.")
    st.stop()

saving = t["old_expected_left"] - t["expected_left"]
style.kpi_row([
    style.kpi("Plates to cook", f"{t['plates']:,}", f"old rule: {t['old_plates']:,}"),
    style.kpi("Expected leftover", f"~{t['expected_left']:,}",
              f"<b class='up'>{saving:,} fewer</b> than the old rule" if saving >= 0 else
              f"<b class='down'>{-saving:,} more</b> than the old rule", "gold"),
    style.kpi("Expected shortfall", f"~{t['expected_short']:,}", "plates students may miss", "alt"),
    style.kpi("Food cost of plan", style.rupees(t["food_cost"]), "ingredients and fuel", "plum"),
])

findings = plan.all_findings
if findings:
    st.write("")
    st.html("".join(style.finding(f) for f in findings))

tab_plan, tab_why, tab_tips, tab_log = st.tabs(["Cooking plan", "Why these numbers", "Tips and food safety",
                                                "Activity log"])
with tab_plan:
    for slot in settings.SLOTS:
        group = [p for p in plan.items if p.slot == slot]
        if not group:
            continue
        st.subheader(slot)
        cols = st.columns(3)
        for i, p in enumerate(group):
            cols[i % 3].html(style.ticket(p))
    fig = go.Figure()
    names = [p.item for p in plan.items]
    fig.add_trace(go.Bar(x=names, y=[p.old_rule_qty for p in plan.items], name="Old rule", marker_color="#D9C3A8"))
    fig.add_trace(go.Bar(x=names, y=[p.recommended for p in plan.items], name="Agent plan",
                         marker_color=settings.COLORS["paprika"]))
    fig.add_trace(go.Scatter(x=names, y=[p.forecast for p in plan.items], mode="markers", name="Forecast (P50)",
                             marker=dict(color=settings.COLORS["espresso"], size=9, symbol="diamond"),
                             error_y=dict(type="data", symmetric=False,
                                          array=[p.high - p.forecast for p in plan.items],
                                          arrayminus=[p.forecast - p.low for p in plan.items], color="#7A6A5D")))
    fig.update_layout(barmode="group")
    st.plotly_chart(charts.tidy(fig, 360, title="Plan vs old rule, with the likely demand range"), width="stretch")
    st.dataframe(plan.table(), hide_index=True, width="stretch")

with tab_why:
    for p in plan.items:
        with st.expander(f"{p.item}: cook {p.recommended}", expanded=p is plan.items[0]):
            for r in p.reasons:
                st.markdown(f"- {r}")
            if p.drivers:
                df = pd.DataFrame(p.drivers, columns=["Factor", "Value", "Effect"])
                fig = go.Figure(go.Bar(
                    x=df["Effect"] * 100, y=df["Factor"] + ": " + df["Value"], orientation="h",
                    marker_color=[settings.COLORS["good"] if v > 0 else settings.COLORS["paprika"] for v in df["Effect"]],
                    text=[f"{v:+.0%}" for v in df["Effect"]], textposition="inside", insidetextanchor="end",
                    textfont=dict(color="#FFFFFF")))
                fig.update_xaxes(title="% change against an ordinary day", ticksuffix="%")
                st.plotly_chart(charts.tidy(fig, 60 + 46 * len(df), legend=False), width="stretch",
                                key=f"drv_{p.item}")
            for f in p.findings:
                st.html(style.finding(f))

with tab_tips:
    a, b = st.columns([1.15, 1])
    with a:
        st.subheader("Ways to cut waste today")
        st.html("".join(style.tip(x) for x in plan.tips))
    with b:
        st.subheader("Food safety for leftovers")
        from kitchen.guard import general_rules
        for rule in general_rules():
            st.markdown(f"- {rule}")
        for p in plan.items:
            with st.expander(p.item):
                for note in p.safety:
                    st.markdown(f"- {note}")

with tab_log:
    st.html(style.trace(plan.trace))

st.divider()
if plan.saved:
    st.success("This plan is saved. After service, record the real numbers on the Log Actuals page.",
               icon=":material/task_alt:")
else:
    confirmed = True
    if plan.needs_confirmation:
        confirmed = st.checkbox("I have checked the items marked 'Please confirm'", key="plan_confirm")
    if st.button("Save plan to the ledger", icon=":material/save:", disabled=not confirmed, key="plan_save"):
        n = agent().save(plan)
        st.toast(f"Saved {n} dishes for {o.day:%d %b}.")
        st.rerun()
