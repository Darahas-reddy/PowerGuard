import numpy as np, pandas as pd
from ml.preprocessing.features import build_features
from ml.training.risk import normalise_anomaly, risk_score, risk_level

def test_risk():
    assert risk_score(1, 1) == 100 and abs(risk_score(0.5, 0) - 35) < 1e-9
    assert list(normalise_anomaly([0, 5, 20], 0, 10)) == [0, 0.5, 1]
    assert [risk_level(x) for x in (0, 25, 50, 75)] == ["Low", "Medium", "High", "Critical"]

def test_features_handle_gaps():
    d = pd.DataFrame([[1, np.nan] * 30, [0] * 60], columns=pd.date_range("2014-01-01", periods=60))
    f = build_features(d)
    assert f.loc[0, "missing_share"] == 0.5 and f.loc[1, "zero_share"] == 1
