import datetime as dt
from app.services.changes import monthly_changes
from tests.test_app import app, post  # noqa: F401

def test_monthly_drop():
    start = dt.date(2025, 1, 1)
    rows = [dict(d=start + dt.timedelta(i), kwh=10 if i < 31 else 2) for i in range(59)]
    found = monthly_changes(rows)
    assert len(found) == 1 and round(found[0]["percent"]) == -80 and monthly_changes([]) == []

def test_patterns_page(app):
    c = app.test_client()
    assert c.get("/patterns").status_code == 302
    post(c, "/login", username="a", password="correct-horse")
    assert b"Theft patterns" in c.get("/patterns").data
    assert b"Choose a .csv file" in post(c, "/patterns").data
