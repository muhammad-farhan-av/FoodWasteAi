# Demo script (about 8 minutes)

1. **Start** - `streamlit run app.py`. Point out the sidebar groups: Kitchen, Reports, System.
2. **Plan a Day** - leave tomorrow's date. Read the calendar hint under the date (for example
   "End-semester exams"). Choose **Rainy**, press **Make cooking plan**.
   - KPI row: plates to cook vs the old rule, expected leftover, expected shortfall, food cost.
   - *Cooking plan* tab: one ticket per dish with forecast, likely range, first batch and top-up.
   - *Why these numbers*: the reasons and the what-if bars (exam day -24 %, rain -8 %).
   - *Tips and food safety*: tips chosen for rain and exams; leftover rules per dish.
   - *Activity log*: SENSE, RECALL, FORECAST, DECIDE, GUARD, ADVISE.
   - Press **Save plan to the ledger**: a RECORD step is added.
3. **Safety check** - change the date to 15/08/2026 (Independence Day) and the event to **Sports meet**.
   The guard asks for confirmation and the Save button stays locked until the box is ticked.
4. **Priority** - switch between Balanced, Cut waste first and Never run out and compare the totals.
5. **Waste Dashboard** - press **Load 3 weeks of sample data**. Leftover share vs the old rule, plates and money
   saved, students served, forecast error, CO2e (labelled as an assumption).
6. **Log Actuals** - pick a day, change a few numbers, press **Save actuals and review**. Read the agent's
   self-review (error, biggest miss, sell-outs, saving against the old rule).
7. **Plan History** - filter, open a day's stored reasoning, export CSV, delete.
8. **Model Lab** - five candidates compared, test results, importance, back-test of the policies.
9. **Tests** - `python -m pytest -q` shows 87 passing tests; the same suite runs on GitHub Actions.

Questions to expect: why a newsvendor rule (cost of waste vs cost of a hungry student), why rules for safety
(must never depend on a guess), how memory works (median of recent actual/forecast ratios, shrunk and capped
at 15 %), why the data are synthetic (no public canteen data with these inputs).
