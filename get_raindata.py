# pip install openmeteo-requests requests-cache retry-requests pandas

import openmeteo_requests
import requests_cache
from retry_requests import retry
import pandas as pd


metro_manila_lgus = {
    "Manila": (14.5995, 120.9842),
    "Quezon City": (14.6760, 121.0437),
    "Caloocan": (14.6488, 120.9840),
    "Las Pinas": (14.4445, 120.9939),
    "Makati": (14.5547, 121.0244),
    "Malabon": (14.6625, 120.9567),
    "Mandaluyong": (14.5794, 121.0359),
    "Marikina": (14.6507, 121.1029),
    "Muntinlupa": (14.4081, 121.0415),
    "Navotas": (14.6667, 120.9417),
    "Paranaque": (14.4793, 121.0198),
    "Pasay": (14.5378, 121.0014),
    "Pasig": (14.5764, 121.0851),
    "Pateros": (14.5454, 121.0687),
    "San Juan": (14.6019, 121.0355),
    "Taguig": (14.5176, 121.0509),
    "Valenzuela": (14.7011, 120.9830),
}

date_ranges = [
    ("2025-01-01", "2025-01-31"),
    ("2025-04-01", "2025-04-30"),
    ("2025-08-01", "2025-08-31"),
    ("2025-12-01", "2025-12-31"),
]

cache_session = requests_cache.CachedSession(
    ".cache",
    expire_after=-1
)

retry_session = retry(
    cache_session,
    retries=5,
    backoff_factor=0.2
)

openmeteo = openmeteo_requests.Client(
    session=retry_session
)

url = "https://archive-api.open-meteo.com/v1/archive"

cities = list(metro_manila_lgus.keys())
latitudes = [v[0] for v in metro_manila_lgus.values()]
longitudes = [v[1] for v in metro_manila_lgus.values()]

all_records = []

for start_date, end_date in date_ranges:

    print(
        f"Downloading {start_date} to {end_date}"
    )

    params = {
        "latitude": latitudes,
        "longitude": longitudes,
        "start_date": start_date,
        "end_date": end_date,
        "hourly": "rain",
        "timezone": "Asia/Manila"
    }

    responses = openmeteo.weather_api(
        url,
        params=params
    )

    for city, response in zip(cities, responses):

        hourly = response.Hourly()

        rain_values = hourly.Variables(0).ValuesAsNumpy()

        timestamps = pd.date_range(
            start=pd.to_datetime(
                hourly.Time(),
                unit="s",
                utc=True
            ),
            end=pd.to_datetime(
                hourly.TimeEnd(),
                unit="s",
                utc=True
            ),
            freq=pd.Timedelta(
                seconds=hourly.Interval()
            ),
            inclusive="left"
        ).tz_convert("Asia/Manila")

        city_df = pd.DataFrame({
            "city": city,
            "datetime": timestamps,
            "rain_mm": rain_values
        })

        all_records.append(city_df)

        print(
            f"  {city}: {len(city_df)} rows"
        )

final_df = pd.concat(
    all_records,
    ignore_index=True
)

final_df["month"] = (
    final_df["datetime"]
    .dt.strftime("%Y-%m")
)

output_file = (
    "metro_manila_hourly_rain_2025_selected_months.csv"
)

final_df.to_csv(
    output_file,
    index=False
)

print(
    f"\nSaved {len(final_df):,} rows"
)

print(
    f"Output: {output_file}"
)

print(
    final_df.head()
)