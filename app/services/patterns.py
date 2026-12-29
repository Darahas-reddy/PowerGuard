import pandas as pd
import joblib
from app.services.analysis import SAVED

MAX_ROWS = 5000

def classify(stream):
    path = SAVED / "theft_types.joblib"
    if not path.exists():
        raise ValueError("Train this model first: python -m ml.training.theft_types datasets/df.csv save")
    b = joblib.load(path)
    try:
        d = pd.read_csv(stream)
    except Exception:
        raise ValueError("The file is not a readable CSV.")
    missing = [c for c in b["source_columns"] if c not in d]
    if missing:
        raise ValueError(f"Missing columns: {missing[:3]}")
    if not 0 < len(d) <= MAX_ROWS:
        raise ValueError(f"A file must hold 1 to {MAX_ROWS} rows.")
    X = d[b["source_columns"]].apply(pd.to_numeric, errors="coerce")
    if X.isna().any().any():
        raise ValueError("Every meter value must be a number.")
    X["0"] = X["0"] % 24
    X.columns = b["features"]
    p = b["model"].predict_proba(X)
    names = [b["labels"][i] for i in p.argmax(axis=1)]
    return dict(total=len(d), counts=pd.Series(names).value_counts().to_dict(),
                rows=[(i + 1, n, float(q)) for i, (n, q) in enumerate(zip(names[:50], p.max(axis=1)[:50]))])
