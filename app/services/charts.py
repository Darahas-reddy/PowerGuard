import json
from database.db_connection import query

def dashboard_charts():
    trend = query("SELECT DATE_FORMAT(reading_date, %s) m, AVG(kwh) v FROM consumption_records GROUP BY m ORDER BY m", ("%Y-%m",))
    latest = query("SELECT risk_level, shap_values FROM predictions WHERE id IN (SELECT MAX(id) FROM predictions GROUP BY consumer_id)")
    flags = [json.loads(r["shap_values"])["flagged"] for r in latest if r["shap_values"]]
    charts = [("trend", "line", "Average daily kWh per reading, by month", [r["m"] for r in trend], [float(r["v"]) for r in trend])]
    charts.append(("flags", "bar", "Model flag, latest analysis per consumer", ["Flagged", "Not flagged"] if flags else [],
                   [sum(flags), len(flags) - sum(flags)] if flags else []))
    levels = ["Low", "Medium", "High", "Critical"]
    charts.append(("risk", "bar", "Risk level, latest analysis per consumer", levels if latest else [],
                   [sum(r["risk_level"] == x for r in latest) for x in levels] if latest else []))
    return charts
