# Evaluation of FoodWaste AI

All numbers come from `python -m modelling.train` and are stored in `modelling/artifacts/metrics.json`.

## Protocol
- **Data:** 5,374 dish-days (11 dishes, 2 Dec 2024 to 30 Nov 2026). 5,308 rows remain after dropping the first
  weeks that have no sales history.
- **Hold-out:** everything from 1 June 2026 (1,271 rows, 183 days) is the test period. It is used once, for reporting.
- **Model selection:** forward-chaining time-series cross-validation (4 folds) on the 4,037 training rows.
  Every fold trains on earlier dates and validates on later dates, as in real use.
- **Main metric:** WAPE = total absolute error / total demand. It weighs a 10-plate miss the same for every dish
  and is easy to read as "% of plates mispredicted".

## Model comparison

| Model | CV WAPE | Test WAPE | MAE | RMSE | R² |
|---|---|---|---|---|---|
| Last week, same weekday (baseline) | 27.5 % | 26.5 % | 41.5 | 64.1 | 0.657 |
| 4-week average (baseline) | 25.1 % | 24.2 % | 38.0 | 58.0 | 0.719 |
| Poisson regression | 13.7 % | 13.9 % | 21.8 | 30.8 | 0.921 |
| Random forest | 18.8 % | 14.5 % | 22.7 | 34.3 | 0.902 |
| **Gradient boosting (selected)** | **12.4 %** | **10.9 %** | **17.1** | **24.3** | **0.951** |

Gradient boosting (histogram-based, Poisson loss, native categorical splits) has the lowest cross-validated
error and was selected before the test period was scored. Its settings were also chosen by cross-validation.

**Error by meal:** breakfast 11.2 %, lunch 10.5 %, snacks 11.2 %.
**Error by day type:** regular 10.4 %, mid-term exams 14.2 %, end-semester exams 10.5 %, holiday 13.7 %,
vacation 13.9 %. Rare day types have fewer examples and small absolute numbers, so the relative error is higher.

**Most important inputs** (permutation importance, MAE increase in plates): dish 41.6, day type 40.5,
four-week average 20.8, weekday 15.1, weather 7.8, event 2.8.

## Uncertainty
Quantiles of actual / forecast from the out-of-fold predictions give a likely range per meal. On the test
months the P10-P90 band contained **83.4 %** of outcomes (target 80 %).

## Back-test of the complete planning rule
Each test day was replayed: the agent planned every dish from the model trained only on earlier data, and the
plan was compared with the recorded demand. The old rule is what the kitchen actually cooked.

| Policy | Cooked | Leftover | Leftover % | Short | Served % | Waste + shortage cost |
|---|---|---|---|---|---|---|
| Old kitchen rule | 242,962 | 53,659 | 22.1 % | 10,146 | 94.9 % | Rs 18,87,615 |
| Agent: Balanced | 211,383 | 17,875 | 8.5 % | 5,941 | 97.0 % | Rs 7,32,951 |
| Agent: Cut waste first | 198,030 | 9,972 | 5.0 % | 11,391 | 94.3 % | Rs 8,33,968 |
| Agent: Never run out | 227,102 | 30,092 | 13.3 % | 2,439 | 98.8 % | Rs 8,28,273 |

With the Balanced priority the agent leaves **67 % fewer plates** (35,784 plates, about 10.7 tonnes of food)
while serving **more** students than the old rule. The other priorities move along the expected trade-off.

## Limits
- The data are synthetic. The method, not the exact percentages, is what carries over to a real canteen.
- Money uses the menu card's costs plus an assumed Rs 25 goodwill cost per student turned away.
- CO2e uses an assumed 2.5 kg CO2e per kg of food and 0.30 kg per plate.
