import json, sys
from pathlib import Path
import joblib, numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import (average_precision_score, confusion_matrix, f1_score, precision_recall_curve,
                             precision_score, recall_score, roc_auc_score)
from sklearn.model_selection import StratifiedKFold, cross_val_predict, train_test_split
from sklearn.pipeline import make_pipeline
from xgboost import XGBClassifier
from ml.preprocessing.features import load_wide, build_features
from ml.training.risk import normalise_anomaly, risk_score

def main(path):
    Path("ml/saved_models").mkdir(parents=True, exist_ok=True)
    _, daily, y = load_wide(path)
    X = build_features(daily)
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, stratify=y, random_state=42)
    xgb = XGBClassifier(n_estimators=300, max_depth=4, learning_rate=0.05, subsample=0.8, colsample_bytree=0.8,
                        scale_pos_weight=(ytr == 0).sum() / (ytr == 1).sum(), eval_metric="aucpr", random_state=42, n_jobs=-1)
    models = {
        "random_forest": make_pipeline(SimpleImputer(strategy="median"), RandomForestClassifier(
            n_estimators=200, min_samples_leaf=5, class_weight="balanced", random_state=42, n_jobs=-1)),
        "xgboost_calibrated": CalibratedClassifierCV(xgb, method="isotonic", cv=3),
    }
    folds = StratifiedKFold(5, shuffle=True, random_state=42)
    report, fitted, probs = {}, {}, {}
    for name, model in models.items():
        oof = cross_val_predict(model, Xtr, ytr, cv=folds, method="predict_proba")[:, 1]
        prec, rec, thr = precision_recall_curve(ytr, oof)
        cut = float(thr[np.argmax(2 * prec[:-1] * rec[:-1] / (prec[:-1] + rec[:-1] + 1e-12))])
        fitted[name] = model.fit(Xtr, ytr)
        p = probs[name] = model.predict_proba(Xte)[:, 1]
        pred = p >= cut
        report[name] = dict(threshold=cut, cv_pr_auc=average_precision_score(ytr, oof),
            precision=precision_score(yte, pred), recall=recall_score(yte, pred), f1=f1_score(yte, pred),
            roc_auc=roc_auc_score(yte, p), pr_auc=average_precision_score(yte, p),
            confusion_matrix=confusion_matrix(yte, pred).tolist())
    imputer = SimpleImputer(strategy="median").fit(Xtr)
    iso = IsolationForest(n_estimators=200, random_state=42).fit(imputer.transform(Xtr))
    raw = -iso.score_samples(imputer.transform(Xtr))
    low, high = float(raw.min()), float(raw.max())
    a = normalise_anomaly(-iso.score_samples(imputer.transform(Xte)), low, high)
    r = risk_score(probs["xgboost_calibrated"], a)
    report["comparison"] = dict(theft_rate_in_test=float(yte.mean()), test_size=len(yte),
        anomaly_only_pr_auc=average_precision_score(yte, a), hybrid_pr_auc=average_precision_score(yte, r))
    joblib.dump(dict(rf=fitted["random_forest"], xgb=fitted["xgboost_calibrated"], explainer_model=xgb.fit(Xtr, ytr),
        imputer=imputer, iso=iso, low=low, high=high, features=list(X.columns),
        threshold=report["xgboost_calibrated"]["threshold"]), "ml/saved_models/bundle.joblib")
    json.dump(report, open("ml/saved_models/metrics.json", "w"), indent=2)
    print(json.dumps(report, indent=1))

if __name__ == "__main__":
    main(sys.argv[1])
