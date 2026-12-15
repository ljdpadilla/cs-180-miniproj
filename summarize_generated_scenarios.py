import pandas as pd

df = pd.read_csv("metro_manila_rainfall_scenarios.csv")

summary = df.groupby("scenario_id").agg(
    start=("datetime", "min"),
    end=("datetime", "max"),
    duration_hours=("hour", "max"),
    total_rain_mm=("rain_mm", "sum"),
    max_hourly_rain_mm=("rain_mm", "max"),
    rainy_hours=("rain_mm", lambda x: (x >= 1.0).sum())
).reset_index()

print(summary.to_string(index=False))

print("\nNumber of scenarios:", df["scenario_id"].nunique())
