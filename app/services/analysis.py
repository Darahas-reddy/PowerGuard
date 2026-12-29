import json
from pathlib import Path
import joblib
import pandas as pd
from flask import current_app
from database.db_connection import query, db

SAVED = Path(__file__).resolve().parents[2] / "ml" / "saved_models"
MIN_DAYS = 365  # models were trained on about 1,034 days; very short histories are not comparable

def model_run():
    path = str(SAVED / "bundle.joblib")
    metrics = (SAVED / "metrics.json").read_text()
    rows = query("SELECT id, metrics FROM model_runs ORDER BY id DESC LIMIT 1")
    if rows and json.loads(rows[0]["metrics"]) == json.loads(metrics):
        return rows[0]["id"]
    query("INSERT INTO model_runs(algorithm,dataset,artifact_path,metrics) VALUES('XGBoost + Isolation Forest','SGCC format',%s,%s)", (path, metrics))
    return query("SELECT LAST_INSERT_ID() id")[0]["id"]

def analyse(ids):
    """Score consumers with enough history. Returns (scored, skipped); caller commits."""
    if not (SAVED / "bundle.joblib").exists():
        raise ValueError("No trained model found. Run: python -m ml.training.train <data.csv>")
    from ml.explainability.explain import score_frame
    bundle, run, done = joblib.load(SAVED / "bundle.joblib"), model_run(), 0
    for cid in ids:
        rows = query("SELECT reading_date d, kwh FROM consumption_records WHERE consumer_id=%s ORDER BY d", (cid,))
        if len(rows) < MIN_DAYS:
            continue
        s = pd.Series({pd.Timestamp(r["d"]): float(r["kwh"]) for r in rows})
        daily = s.reindex(pd.date_range(s.index.min(), s.index.max())).to_frame().T
        r = score_frame([cid], daily, bundle).iloc[0]
        query("INSERT INTO predictions(consumer_id,model_run_id,probability,anomaly_score,risk_score,risk_level,shap_values) VALUES(%s,%s,%s,%s,%s,%s,%s)",
              (cid, run, float(r.probability), float(r.anomaly_score), float(r.risk_score), r.risk_level,
               json.dumps(dict(flagged=bool(r.flagged), factors=r.factors))))
        pid = query("SELECT LAST_INSERT_ID() id")[0]["id"]
        raise_alert(cid, pid, float(r.risk_score))
        done += 1
    return done, len(ids) - done

def raise_alert(cid, prediction_id, score, manual=False):
    """One open case per consumer. An alert asks for review; it confirms nothing."""
    if not manual and score < current_app.config["ALERT_THRESHOLD"]:
        return
    if query("SELECT 1 FROM investigations i JOIN alerts a ON a.id=i.alert_id JOIN predictions p ON p.id=a.prediction_id "
             "WHERE p.consumer_id=%s AND i.status<>'Closed' FOR UPDATE", (cid,)):
        return
    query("INSERT INTO alerts(prediction_id,message) VALUES(%s,%s)", (prediction_id, f"{'Opened by an inspector' if manual else 'Raised automatically'}, risk score {int(score)}"))
    query("INSERT INTO investigations(alert_id) VALUES(LAST_INSERT_ID())")
    query("UPDATE consumers SET status='Pending Review' WHERE id=%s", (cid,))

def history(cid):
    readings = query("SELECT reading_date d, kwh FROM consumption_records WHERE consumer_id=%s ORDER BY d", (cid,))
    preds = query("SELECT * FROM predictions WHERE consumer_id=%s ORDER BY id DESC LIMIT 10", (cid,))
    latest = json.loads(preds[0]["shap_values"]) if preds and preds[0]["shap_values"] else None
    from app.services.cases import case_list
    by_day = {r["d"]: float(r["kwh"]) for r in readings}
    days = [d.date() for d in pd.date_range(min(by_day), max(by_day))] if by_day else []
    from app.services.changes import monthly_changes
    v = pd.Series([float(r["kwh"]) for r in readings], dtype=float)
    usage = dict(Average=v.mean(), Maximum=v.max(), Minimum=v.min(), Variation=v.std() / v.mean() if v.mean() else 0) if len(v) > 1 else {}
    from app.services.timeline import anomaly_timeline
    from app.services.suspects import PLAIN
    if latest:
        latest["factors"] = [[PLAIN.get(n, n), v] for n, v in latest["factors"]]
    filled = sum(d in by_day for d in days)
    run = longest = 0
    for d in days:
        run = 0 if d in by_day else run + 1
        longest = max(longest, run)
    gap = dict(share=100 * (1 - filled / len(days)) if days else 0, longest=longest)
    return dict(gap=gap, timeline=anomaly_timeline(by_day), usage=usage, changes=monthly_changes(readings), cases=case_list(consumer_id=cid), labels=[str(d) for d in days], kwh=[by_day.get(d) for d in days],
                recent=readings[-10:][::-1], preds=preds, latest=latest)
