import json
from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, session, abort
from database.db_connection import query, db
from app.routes.auth import login_required, audit
from app.services.analysis import raise_alert, history
from app.services.suspects import PLAIN
from app.services.cases import case_list, check_change, STATUSES, NEXT

bp = Blueprint("alerts", __name__)

@bp.get("/alerts")
@login_required()
def index():
    status = request.args.get("status", "")
    q = request.args.get("q", "").strip().lower()
    mine = request.args.get("mine") == "1"
    sort = request.args.get("sort") if request.args.get("sort") in ("risk", "raised", "case") else "risk"
    order = "asc" if request.args.get("order") == "asc" else "desc"
    cases = [c for c in case_list(status=status if status in STATUSES else None, limit=1000)
             if q in c["consumer_no"].lower() and (not mine or c["assigned_to"] == session["uid"])]
    ids = [c["consumer_id"] for c in cases] or [0]
    spans = query(f"SELECT consumer_id i, COUNT(*) n, DATEDIFF(MAX(reading_date), MIN(reading_date)) + 1 d FROM consumption_records "
                  f"WHERE consumer_id IN ({','.join(['%s'] * len(ids))}) GROUP BY consumer_id", ids)
    gaps = {r["i"] for r in spans if r["n"] < 0.8 * r["d"]}
    for c in cases:
        factors = json.loads(c["shap_values"])["factors"] if c["shap_values"] else []
        c["factor"] = next((PLAIN.get(n, n).capitalize() for n, v in factors if v > 0), "Not recorded")
        c["gap"] = c["consumer_id"] in gaps
        c["age"] = max((datetime.now() - c["created_at"]).days, 0)
    key = {"risk": "risk_score", "raised": "created_at", "case": "id"}[sort]
    cases.sort(key=lambda c: c[key], reverse=order == "desc")
    counts = {r["status"]: r["n"] for r in query("SELECT status, COUNT(*) n FROM investigations GROUP BY status")}
    return render_template("alerts.html", cases=cases[:200], status=status, statuses=STATUSES, counts=counts,
                           q=q, mine=mine, sort=sort, order=order)

@bp.post("/alerts/<int:aid>/assign")
@login_required("admin")
def assign_me(aid):
    name = query("SELECT username FROM admin WHERE id=%s", (session["uid"],))[0]["username"]
    with db().cursor() as cur:
        changed = cur.execute("UPDATE investigations SET assigned_to=%s WHERE alert_id=%s AND status<>'Closed' AND assigned_to IS NULL",
                              (session["uid"], aid))
    if changed:
        audit(f"Alert {aid}: assigned to {name}")
        db().commit()
        flash(f"Case {aid} is assigned to you.", "success")
    else:
        flash("That case is closed or already assigned.")
    return redirect(url_for("alerts.index"))

@bp.post("/consumers/<int:cid>/case")
@login_required("admin")
def open_case(cid):
    p = query("SELECT id, risk_score FROM predictions WHERE consumer_id=%s ORDER BY id DESC LIMIT 1", (cid,))
    if not p:
        abort(404)
    raise_alert(cid, p[0]["id"], p[0]["risk_score"], manual=True)
    case = case_list(consumer_id=cid, limit=1)[0]
    audit(f"Opened case for consumer {cid}")
    db().commit()
    flash("Case is open. Assign it to start the investigation.", "success")
    return redirect(url_for("alerts.detail", aid=case["id"]))

@bp.route("/alerts/<int:aid>", methods=["GET", "POST"])
@login_required()
def detail(aid):
    found = case_list(alert_id=aid)
    case = found[0] if found else abort(404)
    staff = query("SELECT id, username FROM admin WHERE role='admin' ORDER BY username")
    if request.method == "POST":
        if session["role"] != "admin":
            abort(403)
        new = request.form.get("status", "")
        assignee = request.form.get("assigned_to", type=int)
        result = request.form.get("field_result", "").strip()[:2000]
        note = request.form.get("note", "").strip()[:2000]
        if assignee and assignee not in [s["id"] for s in staff]:
            abort(400)
        error = check_change(case, new, assignee, result, note)
        if error:
            flash(error)
        else:
            notes = case["notes"] or ""
            if note:
                who = next(s["username"] for s in staff if s["id"] == session["uid"])
                notes += f"{datetime.now():%Y-%m-%d %H:%M} {who}: {note}\n"
            query("UPDATE investigations SET status=%s, assigned_to=%s, field_result=%s, notes=%s WHERE alert_id=%s AND status=%s",
                  (new, assignee, result or None, notes or None, aid, case["status"]))
            query("UPDATE consumers SET status=%s WHERE id=%s", (new, case["consumer_id"]))
            audit(f"Alert {aid}: {case['status']} to {new}")
            db().commit()
            flash("Case updated.", "success")
            return redirect(url_for("alerts.detail", aid=aid))
    p = query("SELECT p.shap_values v FROM alerts a JOIN predictions p ON p.id=a.prediction_id WHERE a.id=%s", (aid,))[0]["v"]
    factors = [(PLAIN.get(n, n), x) for n, x in json.loads(p)["factors"][:4]] if p else []
    info = history(case["consumer_id"])
    log = query("SELECT l.created_at t, l.action, u.username FROM audit_logs l LEFT JOIN admin u ON u.id=l.admin_id "
                "WHERE l.action LIKE %s OR l.action=%s ORDER BY l.id", (f"Alert {aid}:%", f"Opened case for consumer {case['consumer_id']}"))
    return render_template("alert.html", factors=factors, gap=info["gap"], changes=info["changes"][:3], log=log, c=case, staff=staff, options=(case["status"],) + NEXT[case["status"]])
