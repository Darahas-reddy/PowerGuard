import pandas as pd

def monthly_changes(readings, threshold=0.5):
    """Months whose average daily use moved by at least the threshold against the month before."""
    if not readings:
        return []
    s = pd.Series({pd.Timestamp(r["d"]): float(r["kwh"]) for r in readings}).sort_index()
    m = s.resample("MS").agg(["mean", "count"])
    usable = m["mean"].where(m["count"] >= 15)  # too few readings give a misleading average
    before = usable.shift(1)
    change = (usable - before) / before.where(before > 0)
    return [dict(month=i.strftime("%b %Y"), before=before[i], after=usable[i], percent=100 * v)
            for i, v in change.items() if pd.notna(v) and abs(v) >= threshold][::-1][:12]
