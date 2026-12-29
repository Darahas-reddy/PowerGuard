from app.services.analysis import raise_alert
from app.services.cases import case_list
from database.db_connection import query, db
from tests.test_app import app, post  # noqa: F401

def test_alert_and_investigation(app):
    with app.app_context():
        query("INSERT INTO consumers(consumer_no,name,location,category,registered_on) VALUES('C9','n','l','Domestic',CURDATE())")
        cid = query("SELECT id FROM consumers")[0]["id"]
        query("INSERT INTO model_runs(algorithm,dataset,artifact_path,metrics) VALUES('t','t','t','{}')")
        run = query("SELECT LAST_INSERT_ID() i")[0]["i"]
        for score in (20, 80, 90):  # below threshold, alert, duplicate of open case
            query("INSERT INTO predictions(consumer_id,model_run_id,probability,anomaly_score,risk_score,risk_level) VALUES(%s,%s,.8,.8,%s,'High')", (cid, run, score))
            raise_alert(cid, query("SELECT LAST_INSERT_ID() i")[0]["i"], score)
        db().commit()
        assert len(case_list()) == 1
        aid = case_list()[0]["id"]
        uid = query("SELECT id FROM admin")[0]["id"]
    c = app.test_client()
    post(c, "/login", username="a", password="correct-horse")
    url = f"/alerts/{aid}"
    change = lambda status, **k: post(c, url, status=status, assigned_to=uid, **k)
    assert b"cannot move" in change("Confirmed").data
    assert change("Under Investigation").status_code == 302
    assert b"field verification" in change("Confirmed").data
    assert change("Not Confirmed", field_result="Meter seal intact", note="Visited").status_code == 302
    assert change("Closed", field_result="Meter seal intact").status_code == 302
    assert b"closed case" in change("Closed").data
    assert b"Visited" in c.get(url).data and b"C9" in c.get("/alerts?status=Closed").data
    assert b"Recent alerts" in c.get("/").data and b"Inspect next" in c.get("/").data
    assert b"Assign to me" not in c.get("/alerts").data and c.get("/reports?level=High&status=Closed").status_code == 200
    assert c.get("/suspects?show=unusual").status_code == 200 and b"Unusual usage" in c.get("/suspects").data
    assert b"Case history" in c.get(url).data and b"Page 1 of 1" in c.get("/consumers").data
    assert c.get("/analytics?start=2025-01-01&end=bad").status_code == 200
    assert b"incorrect" in post(c, "/account", current="x", new="y" * 12, again="y" * 12).data
    assert post(c, "/account", current="correct-horse", new="y" * 12, again="y" * 12).status_code == 302
    assert b"sort=raised" in c.get("/alerts?q=c9&sort=case&mine=1").data and c.get("/alerts?order=asc").status_code == 200
    assert b"Total consumption by month" in c.get("/analytics").data or b"No readings to show" in c.get("/analytics").data
    assert b"Anomaly score and theft" in c.get("/analysis").data
    assert c.get("/suspects?show=all").status_code == 200 and c.get("/reports").status_code == 200
    assert b"consumer_no" in c.get("/reports/suspects.csv").data
    assert b"Open investigation case" in c.get(f"/consumers/{cid}").data
    assert post(c, f"/consumers/{cid}/case").status_code == 302
    assert b"Open investigation case" not in c.get(f"/consumers/{cid}").data
    out = c.get(f"/reports/{cid}.csv").data
    assert b"C9" in out and b"Meter seal intact" in out and b"not available" in out
    assert c.get(f"/reports/{cid}.pdf").data.startswith(b"%PDF")
    assert c.get(f"/reports/{cid}.xlsx").data.startswith(b"PK") and c.get("/reports/suspects.xlsx").data.startswith(b"PK")
    assert c.get("/reports/999999.csv").status_code == 404
    assert app.test_client().get(f"/reports/{cid}.pdf").status_code == 302
