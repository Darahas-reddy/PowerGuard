import csv
import io
import json
from datetime import date
from app.services.analysis import SAVED
from app.services.analytics import analytics
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, current_app, Response
from app.services.suspects import suspects, add_observed
from app.services.report import cell, to_xlsx
from pymysql.err import IntegrityError
from database.db_connection import query, db
from app.routes.auth import login_required, audit

from app.services.cases import STATUSES

bp = Blueprint("main", __name__)
FIELDS = ("consumer_no", "name", "meter_id", "location", "category", "contact", "registered_on")
CATEGORIES = ("Domestic", "Commercial", "Industrial", "Agricultural")

def validate(form):
    data = {f: form.get(f, "").strip() for f in FIELDS}
    limits = dict(consumer_no=32, name=120, meter_id=32, location=160, contact=40)
    errors = [f"{f.replace('_', ' ')} is required" for f in FIELDS if f != "contact" and not data[f]]
    errors += [f"{f.replace('_', ' ')} is too long" for f, n in limits.items() if len(data[f]) > n]
    if data["category"] not in CATEGORIES:
        errors.append("choose a valid category")
    try:
        date.fromisoformat(data["registered_on"])
    except ValueError:
        errors.append("enter a valid registration date")
    return data, errors

@bp.get("/")
@login_required()
def dashboard():
    count = lambda sql: query(sql)[0]["n"]
    latest = "FROM predictions WHERE id IN (SELECT MAX(id) FROM predictions GROUP BY consumer_id)"
    stats = {
        "Registered consumers": count("SELECT COUNT(*) n FROM consumers"),
        "Consumption records": count("SELECT COUNT(*) n FROM consumption_records"),
        "Flagged for review": count("SELECT COUNT(*) n FROM consumers WHERE status IN ('Pending Review','Under Investigation')"),
        "High or critical risk": count(f"SELECT COUNT(*) n {latest} AND risk_level IN ('High','Critical')"),
    }
    from app.services.cases import case_list
    from app.services.charts import dashboard_charts
    from app.services.dash import dashboard_data
    return render_template("dashboard.html", d=dashboard_data())

@bp.get("/consumers")
@login_required()
def consumers():
    q, cat = request.args.get("q", "").strip(), request.args.get("category", "")
    status = request.args.get("status", "")
    sql, args = "SELECT * FROM consumers WHERE 1=1", []
    if status in ("No case",) + STATUSES:
        sql += " AND status=%s"
        args.append(status)
    if q:
        sql += " AND (consumer_no LIKE %s OR name LIKE %s OR meter_id LIKE %s OR location LIKE %s)"
        args += [f"%{q}%"] * 4
    if cat in CATEGORIES:
        sql += " AND category=%s"
        args.append(cat)
    total = query(sql.replace("SELECT *", "SELECT COUNT(*) n", 1), args)[0]["n"]
    pages = max(1, (total + 49) // 50)
    page = min(max(request.args.get("page", 1, type=int), 1), pages)
    rows = query(sql + " ORDER BY consumer_no LIMIT 50 OFFSET %s", args + [(page - 1) * 50])
    shown = [(k, label) for k, label in (("name", "Name"), ("meter_id", "Meter ID"), ("location", "Location"))
             if any(r[k] not in (None, "Not provided") for r in rows)]
    return render_template("consumers.html", rows=rows, q=q, cat=cat, status=status, statuses=("No case",) + STATUSES,
                           categories=CATEGORIES, page=page, pages=pages, total=total, extra=shown)

@bp.route("/consumers/new", methods=["GET", "POST"], defaults={"cid": None})
@bp.route("/consumers/<int:cid>", methods=["GET", "POST"])
@login_required()
def consumer(cid):
    row = {}
    if cid:
        found = query("SELECT * FROM consumers WHERE id=%s", (cid,))
        row = found[0] if found else abort(404)
    if request.method == "POST":
        if not _is_admin():
            abort(403)
        row, errors = validate(request.form)
        if not errors:
            values = [row[f] or None for f in FIELDS]
            try:
                if cid:
                    query(f"UPDATE consumers SET {','.join(f + '=%s' for f in FIELDS)} WHERE id=%s", values + [cid])
                else:
                    query(f"INSERT INTO consumers({','.join(FIELDS)}) VALUES({','.join(['%s'] * 7)})", values)
                audit(f"{'Updated' if cid else 'Added'} consumer {row['consumer_no']}")
                db().commit()
                flash("Consumer saved.", "success")
                return redirect(url_for("main.consumers"))
            except IntegrityError:
                errors = ["that consumer ID or meter ID already exists"]
        for e in errors:
            flash(e.capitalize() + ".")
    from app.services.analysis import history
    return render_template("consumer.html", h=history(cid) if cid else None, row=row, cid=cid, categories=CATEGORIES, admin=_is_admin())

def _is_admin():
    from flask import session
    return session.get("role") == "admin"

@bp.post("/consumers/<int:cid>/delete")
@login_required("admin")
def delete(cid):
    query("DELETE FROM consumers WHERE id=%s", (cid,))
    audit(f"Deleted consumer record {cid}")
    db().commit()
    flash("Consumer deleted.", "success")
    return redirect(url_for("main.consumers"))

@bp.get("/analysis")
@login_required()
def analysis():
    path = SAVED / "metrics.json"
    rows = query("SELECT c.id, c.consumer_no, p.anomaly_score, p.probability, "
                 "(SELECT AVG(kwh) FROM consumption_records r WHERE r.consumer_id=c.id) mean_kwh "
                 "FROM predictions p JOIN consumers c ON c.id=p.consumer_id "
                 "WHERE p.id IN (SELECT MAX(id) FROM predictions GROUP BY consumer_id) ORDER BY p.anomaly_score DESC LIMIT 200")
    points = query("SELECT probability p, anomaly_score a, risk_level l FROM predictions "
                   "WHERE id IN (SELECT MAX(id) FROM predictions GROUP BY consumer_id)")
    levels = [sum(x["l"] == name for x in points) for name in ("Low", "Medium", "High", "Critical")]
    return render_template("analysis.html", rows=rows, levels=levels, dots=[[x["a"], x["p"]] for x in points], cut=current_app.config["ANOMALY_THRESHOLD"],
                           metrics=json.loads(path.read_text()) if path.exists() else None)

@bp.get("/<any(privacy, terms):page>")
def legal(page):
    return render_template(f"{page}.html")

@bp.get("/suspects")
@login_required()
def suspect_list():
    unusual = request.args.get("show") == "unusual"
    everyone = unusual or request.args.get("show") == "all"
    level = request.args.get("level", "")
    rows = suspects(everyone, current_app.config["ANOMALY_THRESHOLD"], 100000, observe=False)
    q = request.args.get("q", "").strip().lower()
    ids = [r["id"] for r in rows if (not level or r["risk_level"] == level) and (not unusual or r["unusual"]) and q in r["consumer_no"].lower()]
    ids, page, pages = paged(ids)
    shown = [r for r in suspects(everyone, current_app.config["ANOMALY_THRESHOLD"], 100000, observe=False) if r["id"] in ids]
    add_observed(shown)
    return render_template("suspects.html", unusual=unusual, everyone=everyone, level=level, q=q, rows=shown, page=page, pages=pages)

@bp.get("/reports")
@login_required()
def report_list():
    q = request.args.get("q", "").strip().lower()
    level, status = request.args.get("level", ""), request.args.get("status", "")
    rows = [r for r in suspects(True, limit=100000, observe=False) if q in r["consumer_no"].lower()
            and (not level or r["risk_level"] == level) and (not status or r["status"] == status)]
    return render_template("reports.html", rows=paged(rows)[0], page=paged(rows)[1], pages=paged(rows)[2], total=len(rows), q=q, level=level, status=status,
                           statuses=("No case",) + STATUSES, flagged=len(suspects(False, limit=100000, observe=False)))

@bp.get("/reports/suspects.csv")
@login_required()
def suspects_csv():
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["consumer_no", "risk_score", "risk_level", "probability", "status", "main_factors", "observed_change"])
    for r in suspects(False):
        w.writerow([cell(r[k]) for k in ("consumer_no", "risk_score", "risk_level", "probability", "status", "reason", "observed")])
    return Response(buf.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=suspects.csv"})

@bp.get("/reports/suspects.xlsx")
@login_required()
def suspects_xlsx():
    keys = ("consumer_no", "risk_score", "risk_level", "probability", "status", "reason", "observed")
    body = to_xlsx([("Suspects", ["Consumer ID", "Risk score", "Risk level", "Probability", "Status", "Main factors", "Observed change"],
                     [[r[k] for k in keys] for r in suspects(False)])])
    return Response(body, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": "attachment; filename=suspects.xlsx"})

@bp.get("/analytics")
@login_required()
def analytics_page():
    picked = {}
    for key, default in (("start", "1900-01-01"), ("end", "2999-12-31")):
        try:
            picked[key] = date.fromisoformat(request.args.get(key, "")).isoformat()
        except ValueError:
            picked[key] = default
    return render_template("analytics.html", d=analytics(picked["start"], picked["end"]),
                           start=request.args.get("start", ""), end=request.args.get("end", ""))

def paged(items, size=20):
    pages = max(1, (len(items) + size - 1) // size)
    page = min(max(request.args.get("page", 1, type=int), 1), pages)
    return items[(page - 1) * size:page * size], page, pages

@bp.get("/help")
@login_required()
def help_page():
    return render_template("help.html", threshold=current_app.config["ALERT_THRESHOLD"])
