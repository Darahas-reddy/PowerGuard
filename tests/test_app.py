"""Needs an empty test database loaded with database/schema.sql (see README)."""
import pytest
from werkzeug.security import generate_password_hash
from app import create_app
from database.db_connection import query, db

@pytest.fixture
def app():
    a = create_app({"TESTING": True, "SECRET_KEY": "t", "SESSION_COOKIE_SECURE": False})
    assert a.config["DB"]["database"].endswith("_test"), "Refusing to wipe a non-test database"
    with a.app_context():
        for t in ("audit_logs", "consumers", "admin"):
            query(f"DELETE FROM {t}")
        query("INSERT INTO admin(username,password_hash,role) VALUES('a',%s,'admin')", (generate_password_hash("correct-horse"),))
        db().commit()
    return a

def post(c, url, **data):
    with c.session_transaction() as s:
        s["csrf"] = "x"
    return c.post(url, data={"csrf": "x", **data})

def test_protection(app):
    c = app.test_client()
    assert c.get("/").status_code == 302
    assert c.post("/login", data={}).status_code == 400
    assert b"incorrect" in post(c, "/login", username="a", password="no").data

def test_lockout_and_public_pages(app):
    c = app.test_client()
    for _ in range(5):
        post(c, "/login", username="a", password="no")
    assert post(c, "/login", username="a", password="correct-horse").status_code == 429
    assert c.get("/privacy").status_code == 200 and c.get("/terms").status_code == 200
    assert c.get("/analysis").status_code == 302

def test_consumer_lifecycle(app):
    c = app.test_client()
    post(c, "/login", username="a", password="correct-horse")
    assert b"No consumers" in c.get("/").data
    assert c.get("/analysis").status_code == 200
    d = dict(consumer_no="C1", name="Test", meter_id="M1", location="L", category="Domestic", registered_on="2026-01-01")
    assert post(c, "/consumers/new", **d).status_code == 302
    assert b"already exists" in post(c, "/consumers/new", **d).data
    assert b"C1" in c.get("/consumers?q=Test").data
    with app.app_context():
        cid = query("SELECT id FROM consumers")[0]["id"]
    assert c.get(f"/consumers/{cid}").status_code == 200
    post(c, f"/consumers/{cid}/delete")
    assert b"C1" not in c.get("/consumers").data
