# Evaluation report

A suspicious prediction calls for investigation. It does not prove theft.

## 1. SGCC (primary)
42372 consumers, 1034 days, 8.5% theft labels, 25.6% missing cells. One row per consumer, stratified 80/20 split. Thresholds come from training folds only.

Always predicting Normal would score 0.915 accuracy, so read recall, precision and PR-AUC first.

| Model | Accuracy | Precision | Recall | F1 | ROC-AUC | PR-AUC | TN/FP/FN/TP |
|---|---|---|---|---|---|---|---|
| Random Forest (baseline) | 0.895 | 0.384 | 0.376 | 0.380 | 0.793 | 0.343 | 7315 / 437 / 451 / 272 |
| XGBoost | 0.896 | 0.395 | 0.404 | 0.399 | 0.810 | 0.396 | 7305 / 447 / 431 / 292 |
| Hybrid 0.7/0.3 | 0.904 | 0.424 | 0.361 | 0.390 | 0.775 | 0.354 | 7397 / 355 / 462 / 261 |

### Risk weight validation (PR-AUC on training folds)
| XGBoost weight | PR-AUC |
|---|---|
| 1.0 | 0.404 |
| 0.9 | 0.400 |
| 0.8 | 0.390 |
| 0.7 | 0.371 |
| 0.6 | 0.343 |
| 0.5 | 0.306 |

Best weight on training folds: 1.0.

Note: an earlier feature set was also evaluated on this test split, so it is not perfectly untouched. Features were chosen by cross-validation on training data.

![Mean use](eda_mean_daily_kwh.png)
![Missing](eda_missing_share.png)
![Zero days](eda_zero_share.png)

## 2. TDD2022 (secondary, synthetic theft)
Hourly building meter readings (10 meter columns, building type, label Normal or Theft1 to Theft6). SGCC has one daily total per consumer and a binary label, so the features and labels cannot be mapped reliably. A separate model was trained; no cross-dataset claim is made.
Scenarios as listed by the base paper: daytime reduction, blackout, random reduction, random fraction of average, mean report, reverse order (Theft6).

| Test | Model | Accuracy | Macro F1 |
|---|---|---|---|
| random rows | random_forest | 0.809 | 0.717 |
| random rows | xgboost | 0.852 | 0.685 |
| unseen buildings | random_forest | 0.293 | 0.304 |
| unseen buildings | xgboost | 0.321 | 0.316 |

## 3. Comparison
The two sets of numbers answer different questions (binary real-world labels versus seven synthetic classes) and must not be ranked against each other.
