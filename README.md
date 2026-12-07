<p align="center">
  <img src="assets/brand/logo.svg" alt="FoodWaste AI" width="340">
</p>

<h3 align="center">An Intelligent Agent for Canteen Demand Forecasting and Food Waste Reduction</h3>

<p align="center">Python · scikit-learn · Streamlit · Plotly · SQLite</p>

---

## What it does

A college canteen cooks in the morning for students who turn up later. Nobody knows exactly how many will
come, so kitchens cook extra "to be safe", and the extra ends up in the bin. **FoodWaste AI** is an agent that
plans how many plates of each dish to cook, and learns from what really happened.

For a chosen day the manager gives the **weather forecast** (and, if they like, the day type, a campus event,
the dishes and a planning priority). The agent then:

| Step | What happens |
|---|---|
| **SENSE** | Works out the weekday, reads the college calendar (exams, holidays, vacations, fests) and the weekly menu card |
| **RECALL** | Finds recent same-weekday sales of each dish, preferring the manager's own logged numbers |
| **FORECAST** | A gradient-boosting model predicts demand per dish; its past errors give a likely range (P10 to P90) |
| **DECIDE** | Chooses the quantity with the lowest expected cost (newsvendor rule) and splits quick dishes into a first batch and a top-up |
| **GUARD** | Rules flag odd inputs, cap or question big jumps, and attach food-safety handling for leftovers |
| **ADVISE** | Picks waste-cutting tips that fit the day (rain, exams, events, uncertainty...) |
| **RECORD** | Saves the plan and its full reasoning in a SQLite ledger |
| **REVIEW / LEARN** | After service the manager logs what was cooked, sold and asked for; the agent grades itself and corrects its own bias per dish |

Every step is shown in an **activity log**, and every number comes with its reasons, for example "Day type
'End-semester exams' moves the forecast -24 % against an ordinary day".

## Results (test period June to November 2026, never seen in training)

| | Old rule of thumb | FoodWaste AI (Balanced) |
|---|---|---|
| Share of cooked plates left over | 22.1 % | **8.5 %** |
| Leftover plates over 183 days | 53,659 | **17,875** (67 % less) |
| Students served (of plates asked for) | 94.9 % | **97.0 %** |
| Waste + shortage cost | Rs 18.9 lakh | **Rs 7.3 lakh** |

The demand model reaches a **WAPE of 10.9 %** and **R² of 0.951** on the test months (two naive baselines:
26.4 % and 24.2 %). Its P10-P90 band contains 83 % of real outcomes. Details: `docs/EVALUATION.md`.

> The history file is synthetic (see *Dataset*), so these figures show that the method works, not what a
> particular canteen will save.

## Screens

| Plan a Day | Waste Dashboard |
|---|---|
| ![plan](docs/screenshots/plan_result.png) | ![dashboard](docs/screenshots/dashboard.png) |

Other pages: **Log Actuals**, **Kitchen Insights** (patterns in the history), **Plan History** (search, export,
delete, reasoning of any day), **Model Lab** (model comparison, error analysis, back-test, retrain button) and
**About**.

## Run it

```bash
python -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
streamlit run app.py
```

The first launch trains the model (about 20 seconds) and stores it in `modelling/artifacts/`. To see the
dashboards straight away, open **Waste Dashboard** and press **Load 3 weeks of sample data**.

Useful commands:

```bash
python -m modelling.make_dataset   # rebuild data/canteen_history.csv
python -m modelling.train          # compare models, back-test, save model + metrics.json
python -m pytest -q                # 87 automated tests
```

## Project layout

```
foodwaste-ai/
├── app.py                    # Streamlit entry point and navigation
├── settings.py               # paths, costs, thresholds, colours
├── kitchen/                  # the agent
│   ├── agent.py              #   KitchenAgent: runs the cycle and writes the activity log
│   ├── sense.py              #   SENSE + RECALL (perception)
│   ├── forecast.py           #   FORECAST: model wrapper, likely range, what-if explanations
│   ├── newsvendor.py         #   cost-based quantity decision
│   ├── planner.py            #   DECIDE: memory correction, batches, confidence, reasons
│   ├── guard.py              #   GUARD: context checks, quantity limits, food safety
│   ├── advisor.py            #   ADVISE: context-aware waste tips
│   ├── ledger.py             #   MEMORY: SQLite plans + actuals
│   ├── review.py             #   REVIEW: self-evaluation against reality and the old rule
│   └── knowledge.py          #   menu card and college calendar
├── kb/                       # editable knowledge: menu.csv, academic_calendar.json, food_safety.json, waste_tips.json
├── modelling/                # make_dataset.py, features.py, train.py, artifacts/metrics.json
├── data/canteen_history.csv  # two years of synthetic token-counter records
├── views/                    # one file per page
├── look/                     # CSS, chart defaults, cached state
├── tests/                    # pytest suite (unit, integration and UI tests)
├── docs/                     # evaluation, demo script, screenshots
└── .github/workflows/ci.yml  # runs the tests on every push
```

## Dataset

`modelling/make_dataset.py` simulates **729 days** (Dec 2024 to Nov 2026) of a canteen serving about 1,200
students: **11 dishes** across breakfast, lunch and snacks, **5,374 dish-days**. Demand depends on the weekday,
the academic calendar (classes, mid-terms, end-semester exams, holidays, vacations), campus events (cultural
fest, sports meet, placement drives, seminars), weather and temperature, a slow growth in enrolment, and
random day-to-day variation. Each row also stores what the kitchen cooked under its old rule
("four-week average + 20 % + 10") and what was left over, which gives a fair baseline for comparison.
Demand is the number of **tokens asked for** at the counter, so it is counted even after a dish sells out.

## Tuning for a real canteen

- `kb/menu.csv`: dishes, prices, food cost, normal quantity, serving days, spoilage risk, batch-cookable.
- `kb/academic_calendar.json`: the college's own holidays, exam weeks and events.
- `settings.py`: the cost of turning a student away (`GOODWILL_COST`), memory window, confirmation limits.
- Log real numbers every day for a few weeks, then retrain on them from the Model Lab.

## Deploy

Streamlit Community Cloud: push the repository to GitHub, open https://share.streamlit.io, choose
**Create app**, pick the repository, branch `main`, main file `app.py`. The SQLite ledger on the free cloud is
temporary (it is reset when the app restarts); the model retrains itself on first start.
