"""Charts about the uploaded readings only. Cached until readings change."""
from database.db_connection import query

_cache = {}
BANDS = [(2, "0-2"), (5, "2-5"), (10, "5-10"), (20, "10-20"), (50, "20-50"), (float("inf"), "50+")]
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

def analytics(start="1900-01-01", end="2999-12-31"):
    where, args = "WHERE reading_date BETWEEN %s AND %s", (start, end)
    stamp = query(f"SELECT MAX(id) i, COUNT(*) n FROM consumption_records {where}", args)[0]
    if _cache.get("key") == (stamp["i"], stamp["n"], start, end):
        return _cache["data"]
    if not stamp["n"]:
        return None
    month = query("SELECT DATE_FORMAT(reading_date, %s) m, SUM(kwh) total, COUNT(*) n, "
                  f"COUNT(DISTINCT reading_date) d FROM consumption_records {where} GROUP BY m ORDER BY m", ("%Y-%m", *args))
    week = query(f"SELECT WEEKDAY(reading_date) d, AVG(kwh) v FROM consumption_records {where} GROUP BY d ORDER BY d", args)
    people = query("SELECT c.id, c.consumer_no name, AVG(r.kwh) mean, SUM(r.kwh) total FROM consumption_records r "
                   f"JOIN consumers c ON c.id=r.consumer_id {where} GROUP BY c.id, c.consumer_no", args)
    span = query(f"SELECT MIN(reading_date) a, MAX(reading_date) b FROM consumption_records {where}", args)[0]
    spread, low = [0] * len(BANDS), 0
    for p in people:
        spread[next(i for i, (limit, _) in enumerate(BANDS) if float(p["mean"]) < limit)] += 1
    top = sorted(people, key=lambda p: p["total"], reverse=True)[:10]
    season = {}
    for r in month:
        t = season.setdefault(int(r["m"][5:]), [0, 0])
        t[0] += float(r["total"]); t[1] += r["n"]
    total = sum(float(r["total"]) for r in month)
    charts = [
        ("monthly", "line", "Total consumption by month (MWh)", [r["m"] for r in month], [round(float(r["total"]) / 1000, 2) for r in month]),
        ("cover", "line", "Readings received each month (% of expected)", [r["m"] for r in month],
         [round(100 * r["n"] / (len(people) * r["d"]), 1) for r in month]),
        ("spread", "doughnut", "Consumers by average daily use (kWh)", [b[1] for b in BANDS], spread),
        ("week", "radar", "Average daily use by weekday (kWh)", [DAYS[r["d"]] for r in week], [round(float(r["v"]), 2) for r in week]),
        ("season", "polarArea", "Average daily use by month of year (kWh)",
         "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), [round(season[i][0] / season[i][1], 2) if i in season else None for i in range(1, 13)]),
        ("top", "bar", "Ten highest users (total kWh)", [p["name"][:8] for p in top], [round(float(p["total"])) for p in top]),
    ]
    data = dict(top_ids=[p["id"] for p in top], charts=charts, tiles=[("Consumers with readings", f"{len(people):,}"), ("Readings", f"{stamp['n']:,}"),
                ("Total use (MWh)", f"{total / 1000:,.0f}"), ("Average per reading (kWh)", f"{total / stamp['n']:.2f}")], span=span)
    _cache.update(key=(stamp["i"], stamp["n"], start, end), data=data)
    return data
