import json, sys
from ml.preprocessing.features import load_wide, build_features

def main(path):
    ids, daily, y = load_wide(path)
    X = build_features(daily)
    cols = ["mean_daily_kwh", "missing_share", "zero_share"]
    out = dict(consumers=len(ids), days=daily.shape[1], duplicate_ids=int(ids.duplicated().sum()),
               theft_rate=float(y.mean()), missing_cell_share=float(daily.isna().mean().mean()),
               median_by_class=X[cols].groupby(y).median().to_dict("index"))
    print(json.dumps(out, indent=1))

if __name__ == "__main__":
    main(sys.argv[1])
