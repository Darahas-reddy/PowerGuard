"""TDD2022: classify Normal vs six synthetic theft types. Usage: python -m ml.training.theft_types datasets/df.csv [random_rows|unseen_buildings]"""
import json, sys
import numpy as np, pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score, classification_report
from sklearn.model_selection import StratifiedKFold, GroupKFold
from xgboost import XGBClassifier

def main(path, only=None):
    d = pd.read_csv(path, low_memory=False)
    d = d[d.theft.astype(str).str.match(r"Normal|Theft[1-6]")].reset_index(drop=True)
    meters = [c for c in d.columns if "[kW]" in c]
    X = d[meters].apply(pd.to_numeric).astype("float32")
    X.columns = [c.split(" [")[0] for c in meters]
    X["hour_of_day"] = pd.to_numeric(d["0"], errors="coerce") % 24
    labels = sorted(d.theft.unique())
    y = d.theft.map({n: i for i, n in enumerate(labels)}).to_numpy()
    models = {
        "random_forest": lambda: RandomForestClassifier(n_estimators=40, max_depth=18, min_samples_leaf=3,
                                                        class_weight="balanced", n_jobs=-1, random_state=42),
        "xgboost": lambda: XGBClassifier(n_estimators=120, max_depth=8, learning_rate=0.15, tree_method="hist",
                                         n_jobs=-1, random_state=42),
    }
    splits = {"random_rows": list(StratifiedKFold(3, shuffle=True, random_state=42).split(X, y)),
              "unseen_buildings": list(GroupKFold(3).split(X, y, d.Class))}
    if only == "save":
        import joblib
        from pathlib import Path
        Path("ml/saved_models").mkdir(parents=True, exist_ok=True)
        joblib.dump(dict(model=models["xgboost"]().fit(X, y), labels=labels, features=list(X.columns),
                         source_columns=meters + ["0"]), "ml/saved_models/theft_types.joblib")
        print("Saved ml/saved_models/theft_types.joblib")
        return
    report = {"rows": len(d), "classes": labels}
    for split, folds in ((k, v) for k, v in splits.items() if only in (None, k)):
        for name, make in models.items():
            pred = np.empty(len(y), dtype=int)
            for train, test in folds:
                pred[test] = make().fit(X.iloc[train], y[train]).predict(X.iloc[test])
            per = classification_report(y, pred, target_names=labels, output_dict=True)
            report[f"{split}/{name}"] = dict(accuracy=accuracy_score(y, pred), macro_f1=f1_score(y, pred, average="macro"),
                                             f1_per_class={k: round(per[k]["f1-score"], 2) for k in labels})
            print(split, name, json.dumps(report[f"{split}/{name}"]), flush=True)
    out = f"ml/evaluation/theft_types{'_' + only if only else ''}.json"
    with open(out, "w") as f:
        json.dump(report, f, indent=2)

if __name__ == "__main__":
    main(*sys.argv[1:])
