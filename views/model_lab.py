"""Model Lab: how the forecasting model was chosen and how well it works on unseen months."""
from __future__ import annotations

import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import settings
from look import charts, style
from look.state import reset_model_cache

style.heading("System", "Model lab",
              "The demand model is tested on the last six months of history, which it never saw during "
              "training. All numbers below come from modelling/artifacts/metrics.json.")

if not settings.METRICS_FILE.exists():
    style.empty("No metrics yet. Train the model with: python -m modelling.train")
    st.stop()

m = json.loads(settings.METRICS_FILE.read_text())
best = m["selected_model"]
tb = m["test"][best]
bt = m["backtest"]
head = bt["_headline"]

style.kpi_row([
    style.kpi("Selected model", best, f"lowest cross-validated WAPE of {len(m['cv'])} candidates"),
    style.kpi("Test WAPE", f"{tb['wape']:.1%}", f"MAE {tb['mae']:.1f} plates per dish-day", "alt"),
    style.kpi("R²", f"{tb['r2']:.3f}", f"on {m['data']['test_rows']:,} unseen dish-days", "alt"),
    style.kpi("P10-P90 coverage", f"{m['interval']['p10_p90_coverage']:.0%}", "target 80%", "gold"),
])

tab_cmp, tab_fit, tab_bt, tab_data = st.tabs(["Model comparison", "Forecast quality", "Back-test of the plan",
                                              "Data and training"])
with tab_cmp:
    names = list(m["cv"])
    fig = go.Figure()
    fig.add_trace(go.Bar(x=names, y=[m["cv"][n]["cv_wape"] * 100 for n in names], name="Cross-validation",
                         marker_color="#D9C3A8",
                         error_y=dict(type="data", array=[m["cv"][n]["cv_wape_std"] * 100 for n in names])))
    fig.add_trace(go.Bar(x=names, y=[m["test"][n]["wape"] * 100 for n in names], name="Test (Jun-Nov 2026)",
                         marker_color=settings.COLORS["paprika"]))
    fig.update_yaxes(title="WAPE (%) - lower is better", ticksuffix="%")
    st.plotly_chart(charts.tidy(fig, 360, title="Forecast error of every candidate"), width="stretch")
    table = pd.DataFrame([{"Model": n, "CV WAPE": m["cv"][n]["cv_wape"], "Test WAPE": m["test"][n]["wape"],
                           "MAE": m["test"][n]["mae"], "RMSE": m["test"][n]["rmse"], "R²": m["test"][n]["r2"],
                           "Bias": m["test"][n]["bias"]} for n in names])
    st.dataframe(table, hide_index=True, width="stretch", column_config={
        c: st.column_config.NumberColumn(format="percent") for c in ("CV WAPE", "Test WAPE", "Bias")})
    st.caption("The two baselines are not learned: they repeat last week's demand or the four-week average. "
               "The model is chosen on cross-validation only; the test months are used once, for reporting.")

with tab_fit:
    daily = pd.DataFrame(m["daily"])
    daily["date"] = pd.to_datetime(daily["date"])
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=daily["date"], y=daily["plates_prepared"], name="Cooked (old rule)",
                             line=dict(color="#C9B193", width=1.5)))
    fig.add_trace(go.Scatter(x=daily["date"], y=daily["plates_demanded"], name="Asked for",
                             line=dict(color=settings.COLORS["slate"], width=2.2)))
    fig.add_trace(go.Scatter(x=daily["date"], y=daily["pred"], name="Forecast",
                             line=dict(color=settings.COLORS["paprika"], width=2, dash="dot")))
    st.plotly_chart(charts.tidy(fig, 380, title="Daily total plates on the test months"), width="stretch")
    a, b = st.columns(2)
    with a:
        imp = pd.DataFrame(m["importance"]).sort_values("mae_increase")
        fig = go.Figure(go.Bar(x=imp["mae_increase"], y=imp["feature"], orientation="h",
                               marker_color=settings.COLORS["slate"]))
        fig.update_xaxes(title="MAE increase when shuffled (plates)")
        st.plotly_chart(charts.tidy(fig, 380, False, "Permutation importance"), width="stretch")
    with b:
        rows = [{"Group": k, "WAPE": v["wape"], "MAE": v["mae"], "Bias": v["bias"]} for k, v in m["by_slot"].items()]
        rows += [{"Group": k, "WAPE": v["wape"], "MAE": v["mae"], "Bias": v["bias"]} for k, v in m["by_day_type"].items()]
        st.markdown("**Error by meal and by day type**")
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", column_config={
            c: st.column_config.NumberColumn(format="percent") for c in ("WAPE", "Bias")})

with tab_bt:
    st.markdown(f"Over **{head['days']} test days**, the agent's plan (Balanced) would have left "
                f"**{head['plates_saved']:,} fewer plates** than the old rule ({head['leftover_cut_pct']:.0%} less), "
                f"about **{head['kg_saved']:,.0f} kg** of food, while serving more of the students who asked.")
    rows = []
    for k, v in bt.items():
        if k.startswith("_"):
            continue
        rows.append({"Policy": k, "Cooked": v["cooked"], "Leftover": v["leftover"], "Leftover %": v["waste_pct"],
                     "Short": v["short"], "Served %": v["served_pct"], "Total cost (Rs)": v["total_cost_inr"]})
    bt_df = pd.DataFrame(rows)
    st.dataframe(bt_df, hide_index=True, width="stretch", column_config={
        c: st.column_config.NumberColumn(format="percent") for c in ("Leftover %", "Served %")})
    fig = go.Figure()
    fig.add_trace(go.Bar(x=bt_df["Policy"], y=bt_df["Leftover"], name="Leftover plates",
                         marker_color=settings.COLORS["paprika"]))
    fig.add_trace(go.Bar(x=bt_df["Policy"], y=bt_df["Short"], name="Plates short", marker_color=settings.COLORS["slate"]))
    st.plotly_chart(charts.tidy(fig, 340, title="Waste and shortage for each policy"), width="stretch")

with tab_data:
    d = m["data"]
    st.markdown(
        f"- **History file:** {d['rows']:,} dish-days, {d['items']} dishes, {d['days']} days "
        f"({d['first_day']} to {d['last_day']}).\n"
        f"- **Training:** {d['train_rows']:,} rows before {d['test_start']}; **test:** {d['test_rows']:,} rows after.\n"
        f"- **Cross-validation:** forward-chaining, 4 folds; each fold trains only on earlier dates.\n"
        f"- **Uncertainty:** quantiles of actual / forecast from the out-of-fold errors, per meal.\n"
        f"- **Trained:** {m['created']} in {m['train_seconds']} s.")
    st.dataframe(pd.DataFrame(m["sample"]), hide_index=True, width="stretch")
    if st.button("Retrain the model now", icon=":material/model_training:", key="lab_retrain"):
        with st.spinner("Training and evaluating (about 20 seconds)..."):
            from modelling import train
            train.main()
            reset_model_cache()
        st.toast("Model retrained.")
        st.rerun()
