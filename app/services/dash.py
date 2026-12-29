from database.db_connection import query
import json
from app.services.suspects import suspects, add_observed, PLAIN

_cache = {}

def monthly_series(ids):
    """Average kWh per reading by month for the two groups; recalculated only when data changes."""
    stamp = query("SELECT (SELECT MAX(id) FROM consumption_records) r, (SELECT COUNT(*) FROM consumers) c, "
                  "(SELECT MAX(id) FROM predictions) p")[0]
    key = (stamp["r"], stamp["c"], stamp["p"])
    if _cache.get("key") != key:
        ids = ids or [0]
        marks = ",".join(["%s"] * len(ids))
        rows = query(f"SELECT DATE_FORMAT(reading_date, %s) m, consumer_id IN ({marks}) s, AVG(kwh) v FROM consumption_records "
                     "WHERE consumer_id IN (SELECT consumer_id FROM predictions) GROUP BY m, s", ["%Y-%m", *ids])
        months = sorted({r["m"] for r in rows})
        values = {(r["m"], r["s"]): round(float(r["v"]), 2) for r in rows}
        _cache.update(key=key, series=dict(labels=months, normal=[values.get((m, 0)) for m in months],
                                           suspicious=[values.get((m, 1)) for m in months]))
    return _cache["series"]

def dashboard_data():
    ranked = suspects(False, limit=100000, observe=False)
    flagged = {r["id"]: r for r in ranked}
    analysed = query("SELECT COUNT(DISTINCT consumer_id) n FROM predictions")[0]["n"]
    total = query("SELECT COUNT(*) n FROM consumers")[0]["n"]
    today = query("SELECT COUNT(*) n FROM investigations WHERE status<>'Closed'")[0]["n"]
    series = monthly_series(sorted(flagged))
    queue = [r for r in ranked if r["status"] == "No case"][:5]
    add_observed(queue)
    alerts = query("SELECT a.id, a.created_at, c.consumer_no, p.risk_level, p.shap_values FROM alerts a "
                   "JOIN predictions p ON p.id=a.prediction_id JOIN consumers c ON c.id=p.consumer_id ORDER BY a.id DESC LIMIT 4")
    for a in alerts:
        x = json.loads(a["shap_values"]) if a["shap_values"] else {"factors": []}
        a["reason"] = " and ".join(PLAIN.get(n, n) for n, v in x["factors"] if v > 0).split(" and ")[0].capitalize() or "Not recorded"
    factors = []
    if ranked:
        row = query("SELECT shap_values v FROM predictions WHERE consumer_id=%s ORDER BY id DESC LIMIT 1", (ranked[0]["id"],))[0]
        factors = [(PLAIN.get(n, n).capitalize(), v) for n, v in json.loads(row["v"])["factors"][:4]]
    counts = {r["risk_level"]: r["n"] for r in query("SELECT risk_level, COUNT(*) n FROM predictions WHERE id IN (SELECT MAX(id) FROM predictions GROUP BY consumer_id) GROUP BY risk_level")}
    return dict(queue=queue, levels=[(x, counts.get(x, 0)) for x in ("Critical", "High", "Medium", "Low")], factors=factors, total=total, analysed=analysed, suspicious=len(ranked), normal=analysed - len(ranked), today=today,
                series=series, alerts=alerts, top=ranked[0] if ranked else None,
                last=query("SELECT MAX(created_at) t FROM predictions")[0]["t"])
