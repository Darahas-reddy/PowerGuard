import io
import numpy as np, pandas as pd, pytest
from app.services.readings import parse
from app.services.analysis import SAVED
from database.db_connection import query
from tests.test_app import app, post  # noqa: F401

@pytest.mark.parametrize("text", ["a,b\n1,2", "CONS_NO,1/1/2025\nC1,-4", "CONS_NO,1/1/2025\nC1,abc",
                                  "CONS_NO,1/1/2025\nC1,1\nC1,2", "CONS_NO,13/1/2025\nC1,1"])
def test_rejects(text):
    with pytest.raises(ValueError):
        parse(io.StringIO(text))

@pytest.mark.skipif(not (SAVED / "bundle.joblib").exists(), reason="train the model first")
def test_import_and_analyse(app):
    c = app.test_client()
    post(c, "/login", username="a", password="correct-horse")
    d = pd.date_range("2025-01-01", periods=400).strftime("%m/%d/%Y")
    csv = "CONS_NO," + ",".join(d) + "\nT1," + ",".join(map(str, np.arange(400) % 9 + 1))
    r = post(c, "/import", file=(io.BytesIO(csv.encode()), "r.csv"))
    assert b"400 readings" in r.data
    with c.session_transaction() as s:
        assert s["staged"]
    post(c, "/import/confirm", register="1")
    with app.app_context():
        cid = query("SELECT consumer_id c FROM predictions")[0]["c"]
    assert b"SHAP" in c.get(f"/consumers/{cid}").data
    assert b"Undo this import" in c.get("/import/result").data
    post(c, "/import/undo")
    with app.app_context():
        assert query("SELECT COUNT(*) n FROM consumers")[0]["n"] == 0
