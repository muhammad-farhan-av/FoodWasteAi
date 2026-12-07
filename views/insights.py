"""Kitchen Insights: what two years of canteen records say about demand and waste."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import settings
from look import charts, style
from modelling.features import load_history


@st.cache_data
def history() -> pd.DataFrame:
    df = load_history(parse_dates=["date"])
    return df


style.heading("Reports", "Kitchen insights",
              "Patterns in the canteen's history file: when students eat more or less, and where the old "
              "rule of thumb wasted the most food.")

df = history()
c1, c2 = st.columns([2, 1])
with c1:
    span = st.slider("Period", min_value=df["date"].min().date(), max_value=df["date"].max().date(),
                     value=(df["date"].min().date(), df["date"].max().date()), format="MMM YYYY", key="ins_span")
with c2:
    slots = st.multiselect("Meals", settings.SLOTS, default=settings.SLOTS, key="ins_slots")
view = df[(df["date"].dt.date >= span[0]) & (df["date"].dt.date <= span[1]) & df["slot"].isin(slots)]
if view.empty:
    style.empty("No records for this selection.")
    st.stop()

style.kpi_row([
    style.kpi("Days", f"{view['date'].nunique():,}", f"{len(view):,} dish-days"),
    style.kpi("Plates asked for", f"{view['plates_demanded'].sum():,}", "token-counter demand", "alt"),
    style.kpi("Cooked but not sold", f"{view['plates_left'].sum() / view['plates_prepared'].sum():.1%}",
              f"{view['plates_left'].sum():,} plates under the old rule", "gold"),
    style.kpi("Sold-out dish-days", f"{view['sold_out'].mean():.1%}", "students turned away", "plum"),
])
st.write("")


def waste_by(col: str, order: list[str] | None = None) -> pd.DataFrame:
    g = view.groupby(col).agg(left=("plates_left", "sum"), cooked=("plates_prepared", "sum"),
                              short=("sold_out", "mean"), n=("item", "size")).reset_index()
    g["waste"] = g["left"] / g["cooked"] * 100
    if order:
        g[col] = pd.Categorical(g[col], order, ordered=True)
        g = g.sort_values(col)
    return g


a, b = st.columns(2)
with a:
    g = waste_by("day_type", settings.DAY_TYPES)
    fig = go.Figure(go.Bar(x=g["day_type"], y=g["waste"], marker_color=settings.COLORS["paprika"],
                           text=g["waste"].map("{:.0f}%".format), textposition="outside"))
    fig.update_yaxes(ticksuffix="%", title="share of cooked plates left over")
    st.plotly_chart(charts.tidy(fig, 330, False, "Waste under the old rule, by day type"), width="stretch")
with b:
    g = waste_by("weather", settings.WEATHER)
    fig = go.Figure(go.Bar(x=g["weather"], y=g["waste"], marker_color=settings.COLORS["slate"],
                           text=g["waste"].map("{:.0f}%".format), textposition="outside"))
    fig.update_yaxes(ticksuffix="%", title="share of cooked plates left over")
    st.plotly_chart(charts.tidy(fig, 330, False, "Waste under the old rule, by weather"), width="stretch")

reg = view[view["day_type"] == "Regular"]
pivot = reg.pivot_table(index="item", columns="weekday", values="plates_demanded", aggfunc="mean")
pivot = pivot.reindex(columns=[d for d in settings.WEEKDAYS if d in pivot.columns])
labels = pivot.round(0).map(lambda v: "" if pd.isna(v) else f"{v:.0f}").values
fig = go.Figure(go.Heatmap(z=pivot.values, x=pivot.columns, y=pivot.index, colorscale=[
    [0, "#FFF8EF"], [0.5, "#E9A23B"], [1, "#C8461B"]], text=labels, texttemplate="%{text}",
    hovertemplate="%{y} on %{x}: %{z:.0f} plates<extra></extra>", colorbar=dict(title="plates")))
st.plotly_chart(charts.tidy(fig, 420, False, "Average plates asked for on regular class days"), width="stretch")

c, d = st.columns(2)
with c:
    base = reg.groupby("item")["plates_demanded"].mean()
    rows = []
    for w in ["Rainy", "Heavy rain"]:
        r = reg[reg["weather"] == w].groupby("item")["plates_demanded"].mean() / base - 1
        rows.append(pd.DataFrame({"item": r.index, "change": r.values * 100, "weather": w}))
    rr = pd.concat(rows)
    fig = go.Figure()
    for w, col in [("Rainy", settings.COLORS["slate"]), ("Heavy rain", settings.COLORS["plum"])]:
        part = rr[rr["weather"] == w]
        fig.add_trace(go.Bar(x=part["item"], y=part["change"], name=w, marker_color=col))
    fig.update_yaxes(ticksuffix="%")
    fig.update_xaxes(tickangle=-35)
    charts.tidy(fig, 380, True, "Rain effect on demand (regular days)")
    fig.update_layout(legend=dict(y=1.02, yanchor="bottom", x=1, xanchor="right"), margin=dict(b=8))
    st.plotly_chart(fig, width="stretch")
with d:
    ev = view[view["day_type"] == "Regular"].groupby(["event", "slot"])["plates_demanded"].mean().reset_index()
    fig = go.Figure()
    for slot in [s for s in settings.SLOTS if s in slots]:
        part = ev[ev["slot"] == slot]
        fig.add_trace(go.Bar(x=part["event"], y=part["plates_demanded"], name=slot,
                             marker_color=settings.SLOT_COLORS[slot]))
    fig.update_yaxes(title="plates per dish")
    st.plotly_chart(charts.tidy(fig, 360, True, "Demand per dish on event days"), width="stretch")

monthly = view.set_index("date").resample("MS")[["plates_demanded", "plates_prepared", "plates_left"]].sum().reset_index()
fig = go.Figure()
fig.add_trace(go.Scatter(x=monthly["date"], y=monthly["plates_prepared"], name="Cooked",
                         line=dict(color="#C9B193", width=2)))
fig.add_trace(go.Scatter(x=monthly["date"], y=monthly["plates_demanded"], name="Asked for",
                         line=dict(color=settings.COLORS["slate"], width=2.5)))
fig.add_trace(go.Bar(x=monthly["date"], y=monthly["plates_left"], name="Left over",
                     marker_color="rgba(200,70,27,.55)"))
st.plotly_chart(charts.tidy(fig, 340, True, "Month by month"), width="stretch")
