"""Writes docs/evaluation_report.md and EDA charts. Usage: python -m ml.evaluation.report datasets/data_set.csv"""
import json, sys
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import (accuracy_score as acc, average_precision_score as ap, confusion_matrix, f1_score,
                             precision_recall_curve, precision_score, recall_score, roc_auc_score)
from sklearn.model_selection import StratifiedKFold, train_test_split
from xgboost import XGBClassifier
from ml.preprocessing.features import load_wide, build_features
from ml.training.risk import normalise_anomaly

def models(y):
    return (CalibratedClassifierCV(XGBClassifier(n_estimators=300, max_depth=4, learning_rate=0.05, subsample=0.8,
                colsample_bytree=0.8, scale_pos_weight=(y == 0).sum() / (y == 1).sum(), n_jobs=-1, random_state=42),
                method="isotonic", cv=3),
            IsolationForest(n_estimators=200, random_state=42))

def fit_score(Xtr, ytr, Xte):
    imp = SimpleImputer(strategy="median").fit(Xtr)
    xgb, iso = models(ytr)
    xgb.fit(Xtr, ytr); iso.fit(imp.transform(Xtr))
    raw = -iso.score_samples(imp.transform(Xtr))
    a = normalise_anomaly(-iso.score_samples(imp.transform(Xte)), raw.min(), raw.max())
    return xgb.predict_proba(Xte)[:, 1], a

def best_cut(y, s):
    p, r, t = precision_recall_curve(y, s)
    return t[np.argmax(2 * p[:-1] * r[:-1] / (p[:-1] + r[:-1] + 1e-12))]

def row(name, y, s, cut):
    d = s >= cut
    tn, fp, fn, tp = confusion_matrix(y, d).ravel()
    return (f"| {name} | {acc(y, d):.3f} | {precision_score(y, d):.3f} | {recall_score(y, d):.3f} | {f1_score(y, d):.3f} "
            f"| {roc_auc_score(y, s):.3f} | {ap(y, s):.3f} | {tn} / {fp} / {fn} / {tp} |")

def main(path):
    _, daily, y = load_wide(path)
    X = build_features(daily)
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, stratify=y, random_state=42)
    oof, anomaly, rf_oof = np.zeros(len(ytr)), np.zeros(len(ytr)), np.zeros(len(ytr))
    rf = RandomForestClassifier(n_estimators=200, min_samples_leaf=5, class_weight="balanced", n_jobs=-1, random_state=42)
    imp = SimpleImputer(strategy="median").fit(Xtr)
    for a, b in StratifiedKFold(5, shuffle=True, random_state=42).split(Xtr, ytr):
        oof[b], anomaly[b] = fit_score(Xtr.iloc[a], ytr.iloc[a], Xtr.iloc[b])
        fold_imp = SimpleImputer(strategy="median").fit(Xtr.iloc[a])
        rf_oof[b] = rf.fit(fold_imp.transform(Xtr.iloc[a]), ytr.iloc[a]).predict_proba(fold_imp.transform(Xtr.iloc[b]))[:, 1]
    weights = {w: ap(ytr, w * oof + (1 - w) * anomaly) for w in (1.0, 0.9, 0.8, 0.7, 0.6, 0.5)}
    p, a = fit_score(Xtr, ytr, Xte)
    rf_p = rf.fit(imp.transform(Xtr), ytr).predict_proba(imp.transform(Xte))[:, 1]
    docs = Path("docs"); docs.mkdir(exist_ok=True)
    for col in ("mean_daily_kwh", "missing_share", "zero_share"):
        plt.figure(figsize=(6, 3.5))
        hi = X[col].quantile(0.99)
        for label, name in ((0, "Normal"), (1, "Theft label")):
            plt.hist(X[col][y == label].clip(upper=hi), bins=40, density=True, alpha=0.6, label=name)
        plt.title(col.replace("_", " ")); plt.legend(); plt.tight_layout(); plt.savefig(docs / f"eda_{col}.png", dpi=120); plt.close()
    head = "| Model | Accuracy | Precision | Recall | F1 | ROC-AUC | PR-AUC | TN/FP/FN/TP |\n|---|---|---|---|---|---|---|---|"
    lines = ["# Evaluation report", "", "A suspicious prediction calls for investigation. It does not prove theft.", "",
        "## 1. SGCC (primary)", f"{len(y)} consumers, {daily.shape[1]} days, {y.mean():.1%} theft labels, "
        f"{daily.isna().mean().mean():.1%} missing cells. One row per consumer, stratified 80/20 split. Thresholds come from training folds only.", "",
        f"Always predicting Normal would score {1 - yte.mean():.3f} accuracy, so read recall, precision and PR-AUC first.", "", head,
        row("Random Forest (baseline)", yte, rf_p, best_cut(ytr, rf_oof)), row("XGBoost", yte, p, best_cut(ytr, oof)),
        row("Hybrid 0.7/0.3", yte, 0.7 * p + 0.3 * a, best_cut(ytr, 0.7 * oof + 0.3 * anomaly)), "",
        "### Risk weight validation (PR-AUC on training folds)", "| XGBoost weight | PR-AUC |", "|---|---|",
        *[f"| {w} | {v:.3f} |" for w, v in weights.items()], "", f"Best weight on training folds: {max(weights, key=weights.get)}.",
        "", "Note: an earlier feature set was also evaluated on this test split, so it is not perfectly untouched. Features were chosen by cross-validation on training data.",
        "", "![Mean use](eda_mean_daily_kwh.png)", "![Missing](eda_missing_share.png)", "![Zero days](eda_zero_share.png)",
        "", "## 2. TDD2022 (secondary, synthetic theft)",
        "Hourly building meter readings (10 meter columns, building type, label Normal or Theft1 to Theft6). SGCC has one daily total per consumer and a binary label, "
        "so the features and labels cannot be mapped reliably. A separate model was trained; no cross-dataset claim is made.",
        "Scenarios as listed by the base paper: daytime reduction, blackout, random reduction, random fraction of average, mean report, reverse order (Theft6).", "",
        "| Test | Model | Accuracy | Macro F1 |", "|---|---|---|---|"]
    for f in sorted(Path("ml/evaluation").glob("theft_types_*.json")):
        for key, m in json.loads(f.read_text()).items():
            if "/" in key:
                split, name = key.split("/")
                lines.append(f"| {split.replace('_', ' ')} | {name} | {m['accuracy']:.3f} | {m['macro_f1']:.3f} |")
    lines += ["", "## 3. Comparison", "The two sets of numbers answer different questions (binary real-world labels versus seven synthetic classes) and must not be ranked against each other."]
    (docs / "evaluation_report.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))

if __name__ == "__main__":
    main(sys.argv[1])
