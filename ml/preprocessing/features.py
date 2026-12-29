"""One row per consumer. Uses only that consumer's own readings, so nothing leaks across the split."""
import numpy as np
import pandas as pd

def load_wide(path):
    df = pd.read_csv(path)
    ids = df.pop("CONS_NO")
    y = df.pop("FLAG").astype(int) if "FLAG" in df else None
    # the authors' file uses year/month/day; some re-uploads use month/day/year
    df.columns = pd.to_datetime(df.columns, format="%Y/%m/%d" if len(df.columns[0].split("/")[0]) == 4 else "%m/%d/%Y")
    df = df[sorted(df.columns)].apply(pd.to_numeric, errors="coerce")
    return ids, df.mask(df < 0), y

def build_features(d):
    month = d.T.groupby(d.columns.to_period("M")).mean().T
    change = month.diff(axis=1)
    n = d.shape[1]
    first, last = d.iloc[:, : n // 2].mean(axis=1), d.iloc[:, n // 2 :].mean(axis=1)
    mean = d.mean(axis=1)
    base = pd.DataFrame({
        "mean_daily_kwh": mean, "median_daily_kwh": d.median(axis=1), "std_daily_kwh": d.std(axis=1),
        "max_daily_kwh": d.max(axis=1),
        "variation_ratio": d.std(axis=1) / mean.replace(0, np.nan),
        "missing_share": d.isna().mean(axis=1),
        "zero_share": d.eq(0).sum(axis=1) / d.notna().sum(axis=1).replace(0, np.nan),
        "second_to_first_half": last / first.replace(0, np.nan),
        "lowest_month_to_mean": month.min(axis=1) / mean.replace(0, np.nan),
        "largest_monthly_drop": -change.min(axis=1),
        "monthly_std": month.std(axis=1),
        "weekend_to_weekday": d.loc[:, d.columns.dayofweek >= 5].mean(axis=1)
            / d.loc[:, d.columns.dayofweek < 5].mean(axis=1).replace(0, np.nan),
    })
    return pd.concat([base, extra(d)], axis=1)

def extra(d):
    mean = d.mean(axis=1).replace(0, np.nan)
    month = d.T.groupby(d.columns.to_period("M")).mean().T.div(mean, axis=0)
    miss = d.isna().to_numpy(); run = np.zeros(len(d)); best = np.zeros(len(d))
    for j in range(miss.shape[1]):
        run = (run + 1) * miss[:, j]; best = np.maximum(best, run)
    week = d.T.groupby(d.columns.to_period("W")).mean().T
    return pd.DataFrame({"longest_gap_days": best, "low_days_to_mean": d.quantile(0.1, axis=1) / mean,
        "high_days_to_mean": d.quantile(0.9, axis=1) / mean, "last_90_to_mean": d.iloc[:, -90:].mean(axis=1) / mean,
        "low_months": month.lt(0.5).sum(axis=1).astype(float), "month_to_month_jump": month.diff(axis=1).abs().mean(axis=1),
        "day_to_day_change": d.diff(axis=1).abs().mean(axis=1) / mean, "weekly_variation": week.std(axis=1) / mean}, index=d.index)
