import datetime as dt
from app.services.timeline import anomaly_timeline

def test_marks_a_sharp_fall():
    days = {dt.date(2025, 1, 6) + dt.timedelta(i): (10.0 if i < 140 else 1.0) for i in range(161)}
    found = anomaly_timeline(days)["events"]
    assert len(found) == 1 and found[0]["kind"] == "Lower than usual" and found[0]["usual"] == 10
    assert anomaly_timeline({})["events"] == []
