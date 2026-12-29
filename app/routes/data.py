import json
import secrets
from pathlib import Path
import pandas as pd
from flask import Blueprint, render_template, request, redirect, url_for, flash, session, current_app, Response
from database.db_connection import query, db
from app.routes.auth import login_required, audit
from app.services.readings import parse
from app.services.analysis import analyse, SAVED
from app.services.patterns import classify

bp = Blueprint("data", __name__)

def staged(token):
    folder = Path(current_app.instance_path)
    folder.mkdir(exist_ok=True)
    return folder / f"{token}.csv"

@bp.route("/import", methods=["GET", "POST"])
@login_required("admin")
def upload():
    preview = None
    if request.method == "POST":
        f = request.files.get("file")
        try:
            if not f or not f.filename.lower().endswith(".csv"):
                raise ValueError("Choose a .csv file.")
            long, notes = parse(f.stream)
            session["staged"] = token = secrets.token_hex(16)
            long.to_csv(staged(token), index=False)
            ids = long.CONS_NO.unique().tolist()
            marks = ",".join(["%s"] * len(ids)) or "''"
            known = {r["consumer_no"] for r in query(f"SELECT consumer_no FROM consumers WHERE consumer_no IN ({marks})", ids)}
            preview = dict(notes, unknown=len(set(ids) - known), rows=[dict(no=no, first=g.date.min(), last=g.date.max(), mean=g.kwh.mean(),
                          missing=(notes["readings"] + notes["missing"]) // notes["consumers"] - len(g))
                     for no, g in list(long.groupby("CONS_NO", sort=False))[:10]])
        except ValueError as e:
            flash(str(e))
    return render_template("upload.html", preview=preview)

@bp.post("/import/confirm")
@login_required("admin")
def confirm():
    token = session.pop("staged", None)
    if not token or not staged(token).exists():
        flash("Upload the file again.")
        return redirect(url_for("data.upload"))
    long = pd.read_csv(staged(token), dtype={"CONS_NO": str}, keep_default_na=False)
    ids, added, duplicates, unregistered = [], 0, 0, 0
    created = []
    before_r = query("SELECT COALESCE(MAX(id),0) n FROM consumption_records")[0]["n"]
    before_p = query("SELECT COALESCE(MAX(id),0) n FROM predictions")[0]["n"]
    with db().cursor() as c:
        for no, group in long.groupby("CONS_NO"):
            found = query("SELECT id FROM consumers WHERE consumer_no=%s", (no,))
            if not found:
                if not request.form.get("register"):
                    unregistered += 1
                    continue
                c.execute("INSERT INTO consumers(consumer_no,name,location,category,registered_on) VALUES(%s,'Not provided','Not provided','Domestic',CURDATE())", (no,))
                found = [{"id": c.lastrowid}]
                created.append(c.lastrowid)
            cid = found[0]["id"]
            ids.append(cid)
            # INSERT IGNORE: a reading already stored for that date is kept, and counted as a duplicate
            n = c.executemany("INSERT IGNORE INTO consumption_records(consumer_id,reading_date,kwh) VALUES(%s,%s,%s)",
                              [(cid, d, k) for d, k in zip(group.date, group.kwh)])
            added += n
            duplicates += len(group) - n
    audit(f"Imported {added} readings")
    db().commit()
    staged(token).unlink()
    note, scored = "", 0
    try:
        scored, _ = analyse(ids)
        db().commit()
    except ValueError as e:
        note = str(e)
    after = lambda table: query(f"SELECT COALESCE(MAX(id),0) n FROM {table}")[0]["n"]
    manifest().write_text(json.dumps(dict(ids=ids, created=created, r=[before_r, after("consumption_records")],
        p=[before_p, after("predictions")], added=added, duplicates=duplicates, unregistered=unregistered, scored=scored, note=note)))
    return redirect(url_for("data.result"))

def manifest():
    return staged(f"last_import_{session['uid']}").with_suffix(".json")

def marks(items):
    return ",".join(["%s"] * len(items))

@bp.get("/import/result")
@login_required("admin")
def result():
    if not manifest().exists():
        return redirect(url_for("data.upload"))
    m = json.loads(manifest().read_text())
    ids = m["ids"] or [0]
    short = query(f"SELECT c.id, c.consumer_no, COUNT(r.id) days FROM consumers c LEFT JOIN consumption_records r ON r.consumer_id=c.id "
                  f"WHERE c.id IN ({marks(ids)}) GROUP BY c.id, c.consumer_no HAVING COUNT(r.id) < 365", ids)
    return render_template("result.html", m=m, short=short)

@bp.post("/import/undo")
@login_required("admin")
def undo():
    if not manifest().exists():
        flash("There is no import to undo.")
        return redirect(url_for("data.upload"))
    m = json.loads(manifest().read_text())
    ids = m["ids"] or [0]
    scope = f"p.id > %s AND p.id <= %s AND p.consumer_id IN ({marks(ids)})"
    worked = query(f"SELECT COUNT(*) n FROM predictions p JOIN alerts a ON a.prediction_id=p.id JOIN investigations i ON i.alert_id=a.id "
                   f"WHERE {scope} AND (i.status<>'Pending Review' OR i.assigned_to IS NOT NULL)", m["p"] + ids)[0]["n"]
    if worked:
        flash("This import cannot be undone because work has started on one of its cases.")
        return redirect(url_for("data.result"))
    query(f"DELETE p FROM predictions p WHERE {scope}", m["p"] + ids)
    query(f"DELETE FROM consumption_records WHERE id > %s AND id <= %s AND consumer_id IN ({marks(ids)})", m["r"] + ids)
    if m["created"]:
        query(f"DELETE FROM consumers WHERE id IN ({marks(m['created'])})", m["created"])
    query(f"UPDATE consumers c SET status='No case' WHERE c.id IN ({marks(ids)}) AND NOT EXISTS (SELECT 1 FROM predictions p "
          f"JOIN alerts a ON a.prediction_id=p.id WHERE p.consumer_id=c.id)", ids)
    audit(f"Undid an import of {m['added']} readings")
    db().commit()
    manifest().unlink()
    flash("The last import was undone.", "success")
    return redirect(url_for("data.upload"))

@bp.route("/patterns", methods=["GET", "POST"])
@login_required()
def patterns():
    result = None
    if request.method == "POST":
        f = request.files.get("file")
        try:
            if not f or not f.filename.lower().endswith(".csv"):
                raise ValueError("Choose a .csv file.")
            result = classify(f.stream)
        except ValueError as e:
            flash(str(e))
    scores = {}
    for split in ("random_rows", "unseen_buildings"):
        path = SAVED.parent / "evaluation" / f"theft_types_{split}.json"
        if path.exists():
            scores[split] = json.loads(path.read_text()).get(f"{split}/xgboost")
    return render_template("patterns.html", result=result, scores=scores)

@bp.get("/import/template.csv")
@login_required()
def template():
    head = ",".join(pd.date_range("2025-01-01", periods=365).strftime("%m/%d/%Y"))
    return Response(f"CONS_NO,{head}\n", mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=readings_template.csv"})
