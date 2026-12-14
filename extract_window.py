import pandas as pd

hours = 48
months = ["2025-01", "2025-04", "2025-08", "2025-12"]
input = "metro_manila_hourly_rain_2025_selected_months.csv"
output = "data/metro_manila_window.csv"

# 1. Clean: remove bad rows, never fill them in
rain = pd.read_csv(input)
rain["datetime"] = pd.to_datetime(rain["datetime"], errors="coerce").dt.tz_localize(None)
rain["rain_mm"] = pd.to_numeric(rain["rain_mm"], errors="coerce")
rain = rain.dropna(subset=["city", "datetime", "rain_mm"])
rain = rain[rain["rain_mm"] >= 0]
rain = rain.drop_duplicates(["city", "datetime"]).sort_values(["city", "datetime"])
rain["month"] = rain["datetime"].dt.strftime("%Y-%m")
rain = rain[rain["month"].isin(months)].reset_index(drop=True)

# 2. Pick one real window per city and month, from light to heavy
cities = sorted(rain["city"].unique())
events = []
for m, month in enumerate(months):
    for i, city in enumerate(cities):
        g = rain[(rain["city"] == city) & (rain["month"] == month)].reset_index(drop=True)
        total = g["rain_mm"].rolling(hours).sum()
        span = g["datetime"] - g["datetime"].shift(hours - 1)
        total = total[span == pd.Timedelta(hours=hours - 1)]   # no time gaps
        if total.empty:
            print(f"SKIPPED {city} {month}: no complete {hours}-hour window")
            continue

        # 0 = lightest, 1 = wettest; each city gets a different level each month
        level = ((i + 4 * m) % len(cities)) / max(len(cities) - 1, 1)
        target = total.min() + level * (total.max() - total.min())
        end = (total - target).abs().idxmin()                  # closest real window
        events.append(g.iloc[end - hours + 1 : end + 1].assign(level=level))

# 3. Save and check
peak = pd.concat(events, ignore_index=True)
peak.to_csv(output, index=False)

summary = peak.groupby(["city", "month"])["rain_mm"].agg(["size", "sum", "max"])
print(summary.to_string())
print(summary[["sum", "max"]].describe())
print(f"Saved {len(summary)} events, {len(peak):,} rows to {output}")