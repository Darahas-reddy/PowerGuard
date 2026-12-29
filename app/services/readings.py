import re
import pandas as pd

MAX_CONSUMERS = 1000

def parse(stream):
    """Return (long-format readings, notes). Raises ValueError; nothing is silently corrected."""
    try:
        df = pd.read_csv(stream, dtype=str)
    except Exception:
        raise ValueError("The file is not a readable CSV.")
    if "CONS_NO" not in df:
        raise ValueError("Missing required column CONS_NO.")
    dates = [c for c in df.columns if c not in ("CONS_NO", "FLAG")]
    fmt = "%Y/%m/%d" if dates and re.match(r"\d{4}/", dates[0]) else "%m/%d/%Y"
    bad = [c for c in dates if not re.fullmatch(r"\d{1,4}/\d{1,2}/\d{1,4}", c)
           or pd.isna(pd.to_datetime(c, format=fmt, errors="coerce"))]
    if bad or not dates:
        raise ValueError(f"Columns must be dates (year/month/day or month/day/year). Invalid: {bad[:3]}")
    if df.empty or len(df) > MAX_CONSUMERS:
        raise ValueError(f"A file must hold 1 to {MAX_CONSUMERS} consumers.")
    df["CONS_NO"] = df.CONS_NO.str.strip()
    if df.CONS_NO.isna().any() or not df.CONS_NO.str.fullmatch(r"[A-Za-z0-9_-]{1,32}").all():
        raise ValueError("Every CONS_NO must be 1-32 letters, digits, - or _.")
    if df.CONS_NO.duplicated().any():
        raise ValueError("Duplicate CONS_NO rows in the file.")
    long = df.melt("CONS_NO", dates, "date", "raw")
    long["kwh"] = pd.to_numeric(long.raw, errors="coerce")
    invalid = long.raw.notna() & (long.kwh.isna() | ~long.kwh.between(0, 1e8))
    if invalid.any():
        r = long[invalid].iloc[0]
        raise ValueError(f"{int(invalid.sum())} invalid values, first: {r.CONS_NO} on {r.date}: {r.raw!r}")
    long["date"] = pd.to_datetime(long.date, format=fmt).dt.strftime("%Y-%m-%d")
    if long.duplicated(["CONS_NO", "date"]).any():
        raise ValueError("The same date appears in two columns.")
    notes = dict(consumers=len(df), readings=int(long.kwh.notna().sum()), missing=int(long.kwh.isna().sum()))
    return long.dropna(subset=["kwh"])[["CONS_NO", "date", "kwh"]], notes
