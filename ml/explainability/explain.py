"""Score consumers. SHAP values describe the uncalibrated XGBoost model (log-odds), not the calibrated probability."""
import sys
import joblib, pandas as pd, shap
from ml.preprocessing.features import load_wide, build_features
from ml.training.risk import normalise_anomaly, risk_score, risk_level

def score_frame(ids, daily, b):
    X = build_features(daily)[b["features"]]
    p = b["xgb"].predict_proba(X)[:, 1]
    a = normalise_anomaly(-b["iso"].score_samples(b["imputer"].transform(X)), b["low"], b["high"])
    out = pd.DataFrame({"consumer_no": list(ids), "probability": p, "anomaly_score": a, "risk_score": risk_score(p, a)})
    out["risk_level"] = out.risk_score.map(risk_level)
    out["flagged"] = p >= b["threshold"]
    values = shap.TreeExplainer(b["explainer_model"]).shap_values(X)
    out["factors"] = [[[X.columns[j], float(row[j])] for j in abs(row).argsort()[::-1][:6]] for row in values]
    return out

def score(path, bundle_path="ml/saved_models/bundle.joblib"):
    ids, daily, _ = load_wide(path)
    return score_frame(ids, daily, joblib.load(bundle_path))

if __name__ == "__main__":
    score(sys.argv[1]).sort_values("risk_score", ascending=False).to_csv(sys.argv[2], index=False)
