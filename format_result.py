import pandas as pd

rain = pd.read_csv("data/metro_manila_window.csv", parse_dates=["datetime"])
times = (rain.groupby(["city", "month"])["datetime"]
             .agg(start="min", end="max").reset_index())

res = pd.read_csv("results.csv")
out = res.merge(times, on=["city", "month"], how="left", validate="one_to_one")
cols = ["city", "start", "end"]
out = out[cols + [c for c in out.columns if c not in cols + ["month"]]]
out.to_csv("results_start_end.csv", index=False)
print(out.head())
print("Missing dates:", out["start"].isna().sum())