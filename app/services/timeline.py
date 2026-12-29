import pandas as pd

def anomaly_timeline(by_day):
    """Weekly averages, marking weeks far from that consumer's previous 12 weeks.
    A simple statistical rule, separate from the Isolation Forest score."""
    if not by_day:
        return dict(labels=[], values=[], marks=[], events=[])
    s = pd.Series({pd.Timestamp(d): v for d, v in by_day.items()}).sort_index()
    w = s.resample("W").agg(["mean", "count"])
    week = w["mean"].where(w["count"] >= 4)
    past = week.shift(1).rolling(12, min_periods=8)
    usual = past.median()
    spread = past.quantile(0.75) - past.quantile(0.25)
    gap = week - usual
    odd = (gap.abs() > 2 * spread) & (gap.abs() > 0.5 * usual) & (usual > 0.5)
    events = []
    for day in week.index[odd]:
        kind = "Lower than usual" if gap[day] < 0 else "Higher than usual"
        if events and events[-1]["kind"] == kind and (day - events[-1]["end"]).days == 7:
            events[-1]["end"] = day
            events[-1]["values"].append(week[day])
        else:
            events.append(dict(kind=kind, start=day - pd.Timedelta(days=6), end=day, usual=usual[day], values=[week[day]]))
    return dict(labels=[str(d.date()) for d in week.index],
                values=[None if pd.isna(v) else round(float(v), 3) for v in week],
                marks=[round(float(v), 3) if o else None for v, o in zip(week, odd)],
                events=[dict(kind=e["kind"], start=str(e["start"].date()), end=str(e["end"].date()), usual=float(e["usual"]),
                             actual=float(sum(e["values"]) / len(e["values"]))) for e in events][::-1][:15])
