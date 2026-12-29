from database.db_connection import query

STATUSES = ("Pending Review", "Under Investigation", "Confirmed", "Not Confirmed", "Closed")
NEXT = {"Pending Review": ("Under Investigation", "Closed"),
        "Under Investigation": ("Confirmed", "Not Confirmed"),
        "Confirmed": ("Closed",), "Not Confirmed": ("Closed",), "Closed": ()}
BASE = ("SELECT a.id, a.message, a.created_at, i.status, i.assigned_to, i.notes, i.field_result, "
        "p.shap_values, c.id consumer_id, c.consumer_no, p.probability, p.anomaly_score, p.risk_score, p.risk_level, u.username "
        "FROM alerts a JOIN investigations i ON i.alert_id=a.id JOIN predictions p ON p.id=a.prediction_id "
        "JOIN consumers c ON c.id=p.consumer_id LEFT JOIN admin u ON u.id=i.assigned_to WHERE 1=1")

def case_list(status=None, consumer_id=None, alert_id=None, limit=200):
    sql, args = BASE, []
    for column, value in (("i.status", status), ("c.id", consumer_id), ("a.id", alert_id)):
        if value:
            sql += f" AND {column}=%s"
            args.append(value)
    return query(sql + " ORDER BY a.id DESC LIMIT %s", args + [limit])

def check_change(case, new, assignee, field_result, note):
    """Return an error message, or None if the change is allowed."""
    old = case["status"]
    if old == "Closed":
        return "A closed case cannot be changed."
    if new != old and new not in NEXT[old]:
        return f"A case cannot move from {old} to {new}."
    if new == "Under Investigation" and not assignee:
        return "Assign the case before starting the investigation."
    if new in ("Confirmed", "Not Confirmed") and not field_result:
        return "Record the field verification result first."
    if new == "Closed" and old == "Pending Review" and not note:
        return "Add a note explaining why the case is closed without investigation."
    return None
