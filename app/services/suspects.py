import json
from datetime import datetime
from database.db_connection import query
from app.services.changes import monthly_changes

PLAIN = {"mean_daily_kwh": "average daily use", "median_daily_kwh": "typical daily use", "std_daily_kwh": "day-to-day spread",
    "max_daily_kwh": "highest daily use", "variation_ratio": "how uneven usage is", "missing_share": "missing readings",
    "zero_share": "zero-usage days", "second_to_first_half": "later usage compared with earlier",
    "lowest_month_to_mean": "lowest month", "largest_monthly_drop": "biggest monthly drop", "monthly_std": "month-to-month spread",
    "weekend_to_weekday": "weekend versus weekday use", "longest_gap_days": "longest gap in readings",
    "low_days_to_mean": "very low usage days", "high_days_to_mean": "very high usage days", "last_90_to_mean": "last 90 days",
    "low_months": "months below half the average", "month_to_month_jump": "size of monthly swings",
    "day_to_day_change": "daily fluctuation", "weekly_variation": "weekly fluctuation"}

def suspects(everyone=False, anomaly_cut=0.5, limit=500, observe=True):
    rows = query("SELECT c.id, c.consumer_no, c.status, p.risk_score, p.risk_level, p.probability, p.anomaly_score, p.shap_values "
                 "FROM predictions p JOIN consumers c ON c.id=p.consumer_id "
                 "WHERE p.id IN (SELECT MAX(id) FROM predictions GROUP BY consumer_id) ORDER BY p.risk_score DESC")
    out = []
    for r in rows:
        x = json.loads(r["shap_values"]) if r["shap_values"] else None
        r["flagged"] = bool(x and x["flagged"])
        if not (everyone or r["flagged"]):
            continue
        up = [PLAIN.get(n, n) for n, v in (x["factors"] if x else []) if v > 0][:2]
        r["reason"] = " and ".join(up).capitalize() or "No explanation stored"
        r["unusual"] = r["anomaly_score"] >= anomaly_cut
        out.append(r)
    out = out[:limit]
    if observe:
        add_observed(out)
    return out

def add_observed(out):
    history = {}
    if out:  # one query for every row shown, not one per consumer
        marks = ",".join(["%s"] * len(out))
        for x in query(f"SELECT consumer_id, reading_date d, kwh FROM consumption_records WHERE consumer_id IN ({marks})",
                       [r["id"] for r in out]):
            history.setdefault(x["consumer_id"], []).append(x)
    for r in out:
        drop = next((c for c in monthly_changes(history.get(r["id"], [])) if c["percent"] < 0), None)
        text = f"Fell {-drop['percent']:.0f}% in {drop['month']}" if drop else ""
        days = [x["d"] for x in history.get(r["id"], [])]
        if drop and (max(days).year * 12 + max(days).month) - (int(drop["month"][-4:]) * 12 + datetime.strptime(drop["month"][:3], "%b").month) > 12:
            text += " (old)"
        if days and len(days) < 0.8 * ((max(days) - min(days)).days + 1):
            text += "; data gaps"
        text = text.lstrip("; ")
        r["observed"] = text[:1].upper() + text[1:]
