from flask import Blueprint, Response, abort, session
from database.db_connection import query, db
from app.routes.auth import login_required, audit
from app.services.report import chart, build, to_csv, to_pdf, to_xlsx

bp = Blueprint("reports", __name__)

@bp.get("/reports/<int:cid>.<any(csv, pdf, xlsx):kind>")
@login_required()
def consumer_report(cid, kind):
    found = query("SELECT * FROM consumers WHERE id=%s", (cid,))
    if not found:
        abort(404)
    by = query("SELECT username FROM admin WHERE id=%s", (session["uid"],))[0]["username"]
    sections = build(found[0], by)
    if kind == "xlsx":
        daily = query("SELECT reading_date d, kwh FROM consumption_records WHERE consumer_id=%s ORDER BY d", (cid,))
        body = to_xlsx([("Report", ["Section", "Field", "Value"], [(t, k, v) for t, rows in sections for k, v in rows]),
                        ("Readings", ["Date", "kWh"], [(r["d"], float(r["kwh"])) for r in daily])])
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        body, mime = (to_csv(sections), "text/csv") if kind == "csv" else (to_pdf(sections, chart(cid)), "application/pdf")
    audit(f"Exported {kind} report for consumer {cid}")
    db().commit()
    return Response(body, mimetype=mime, headers={"Content-Disposition": f"attachment; filename=consumer_{cid}.{kind}"})
