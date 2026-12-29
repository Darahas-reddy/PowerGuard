import os
import numpy as np
BANDS = ((75, "Critical"), (50, "High"), (25, "Medium"), (0, "Low"))  # provisional, not legal categories

def normalise_anomaly(raw, low, high):
    return np.clip((np.asarray(raw) - low) / (high - low), 0, 1)

def risk_score(p, a, wp=None):
    """wp is the XGBoost weight (experimental). Set RISK_XGB_WEIGHT in .env to change it."""
    wp = float(os.getenv("RISK_XGB_WEIGHT", "0.7")) if wp is None else wp
    return 100 * (wp * np.asarray(p) + (1 - wp) * np.asarray(a))

def risk_level(r):
    return next(name for limit, name in BANDS if r >= limit)
