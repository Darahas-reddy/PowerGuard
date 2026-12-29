"""Reproduces the base paper's KNN (k=7, z-score, label-encoded building type) on TDD2022.
Oversampling and scaling are fitted on training rows only.
Usage: python -m ml.training.paper_knn datasets/df.csv random|unseen none|smote [index]
Add "index" to also use the unnamed first column (column "0")."""
import json, sys
import pandas as pd
from imblearn.over_sampling import SMOTE
from sklearn.metrics import accuracy_score, f1_score, recall_score
from sklearn.model_selection import train_test_split, GroupKFold
from sklearn.neighbors import KNeighborsClassifier
from sklearn.preprocessing import StandardScaler

def main(path, split, sampling, extra=""):
    d = pd.read_csv(path, low_memory=False)
    d = d[d.theft.astype(str).str.match(r"Normal|Theft[1-6]")].reset_index(drop=True)
    X = d[[c for c in d.columns if "[kW]" in c]].apply(pd.to_numeric)
    X["building_type"] = d.Class.astype("category").cat.codes
    if extra == "index":
        X["row_index"] = pd.to_numeric(d["0"])
    y = d.theft.to_numpy()
    if split == "random":
        folds = [train_test_split(range(len(y)), test_size=0.2, stratify=y, random_state=42)]
    else:
        folds = list(GroupKFold(3).split(X, y, d.Class))
    truth, pred = [], []
    for train, test in folds:
        scaler = StandardScaler().fit(X.iloc[train])
        a, b = scaler.transform(X.iloc[train]), y[train]
        if sampling == "smote":
            a, b = SMOTE(random_state=42).fit_resample(a, b)
        pred += list(KNeighborsClassifier(7).fit(a, b).predict(scaler.transform(X.iloc[test])))
        truth += list(y[test])
    labels = sorted(set(y))
    result = dict(accuracy=accuracy_score(truth, pred), weighted_f1=f1_score(truth, pred, average="weighted"),
                  macro_f1=f1_score(truth, pred, average="macro"),
                  recall={k: round(float(v), 2) for k, v in zip(labels, recall_score(truth, pred, labels=labels, average=None))})
    print(split, sampling, extra, json.dumps(result))
    with open(f"ml/evaluation/knn_{split}_{sampling}{'_' + extra if extra else ''}.json", "w") as f:
        json.dump(result, f, indent=2)

if __name__ == "__main__":
    main(*sys.argv[1:])
