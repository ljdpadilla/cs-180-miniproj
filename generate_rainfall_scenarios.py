import pandas as pd

# Load hourly rainfall data
df = pd.read_csv("metro_manila_hourly_rain_2025.csv")

df["datetime"] = pd.to_datetime(df["datetime"])

# Scenario generation parameters
RAIN_THRESHOLD = 1.0       # mm/hour
MAX_DRY_GAP = 3            # hours
HOURS_BEFORE = 6           # hours
HOURS_AFTER = 12           # hours

# Find hours when rainfall occurs anywhere in Metro Manila
regional_rain = (
    df.groupby("datetime")["rain_mm"]
    .max()
    .sort_index()
)

rainy_hours = regional_rain[
    regional_rain >= RAIN_THRESHOLD
].index

# Identify independent rainfall events
events = []

if len(rainy_hours) > 0:

    event_start = rainy_hours[0]
    event_end = rainy_hours[0]

    for timestamp in rainy_hours[1:]:

        gap = (timestamp - event_end).total_seconds() / 3600

        if gap <= MAX_DRY_GAP + 1:
            event_end = timestamp

        else:
            events.append((event_start, event_end))

            event_start = timestamp
            event_end = timestamp

    events.append((event_start, event_end))


# Add pre-event and post-event periods
scenarios = []

for start, end in events:

    scenarios.append({
        "start": start - pd.Timedelta(hours=HOURS_BEFORE),
        "end": end + pd.Timedelta(hours=HOURS_AFTER)
    })


# Merge overlapping scenario windows
merged = []

for scenario in scenarios:

    if merged and scenario["start"] <= merged[-1]["end"]:

        merged[-1]["end"] = max(
            merged[-1]["end"],
            scenario["end"]
        )

    else:
        merged.append(scenario)


# Extract hourly records for every city
all_scenarios = []

for i, scenario in enumerate(merged, start=1):

    start = scenario["start"]
    end = scenario["end"]

    scenario_df = df[
        (df["datetime"] >= start) &
        (df["datetime"] <= end)
    ].copy()

    scenario_df["scenario_id"] = f"S{i:03d}"

    scenario_df["hour"] = (
        scenario_df["datetime"] - start
    ).dt.total_seconds() / 3600

    all_scenarios.append(scenario_df)

    print(
        f"S{i:03d}: {start} to {end} "
        f"({len(scenario_df)} records)"
    )


# Combine all scenarios
if all_scenarios:

    final_df = pd.concat(
        all_scenarios,
        ignore_index=True
    )

    final_df = final_df[
        [
            "scenario_id",
            "city",
            "datetime",
            "hour",
            "rain_mm"
        ]
    ]

    final_df.to_csv(
        "metro_manila_rainfall_scenarios.csv",
        index=False
    )

    print("\nTotal scenarios:", len(all_scenarios))
    print("Total records:", len(final_df))

else:
    print("No rainfall events found.")