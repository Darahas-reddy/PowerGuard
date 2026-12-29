from database.db_connection import query

LATEST = "predictions p WHERE p.id IN (SELECT MAX(id) FROM predictions GROUP BY consumer_id)"

def overview():
    queue = query("SELECT c.id, c.consumer_no, c.status, p.risk_score, p.risk_level, p.probability "
                  "FROM predictions p JOIN consumers c ON c.id=p.consumer_id "
                  "WHERE p.id IN (SELECT MAX(id) FROM predictions GROUP BY consumer_id) ORDER BY p.risk_score DESC LIMIT 8")
    counts = {r["risk_level"]: r["n"] for r in query(f"SELECT p.risk_level, COUNT(*) n FROM {LATEST} GROUP BY p.risk_level")}
    span = query("SELECT MIN(reading_date) a, MAX(reading_date) b FROM consumption_records")[0]
    return dict(queue=queue, levels=[(x, counts.get(x, 0)) for x in ("Critical", "High", "Medium", "Low")],
                analysed=sum(counts.values()), span=span)
