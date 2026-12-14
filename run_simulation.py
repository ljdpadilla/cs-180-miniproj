from pathlib import Path
import subprocess

import geopandas as gpd
import pandas as pd
import xarray as xr

from hydromt_sfincs import SfincsModel


ROOT = Path("runs").resolve()

regions = gpd.read_file(
    "data/metro_manila_lgus.geojson"
).to_crs(32651)

rain = pd.read_csv(
    "data/metro_manila_window.csv",
    parse_dates=["datetime"]
)

# remove timezone information
rain["datetime"] = pd.to_datetime(
    rain["datetime"]
).dt.tz_localize(None)

months = [
    "2025-01",
    "2025-04",
    "2025-08",
    "2025-12"
]

cities = sorted(
    rain["city"].unique()
)

print(f"{cities=}")


def run(city_name, month):

    city_region = regions[
        regions["name"] == city_name
    ]

    if len(city_region) == 0:
        raise ValueError(
            f"City not found in GeoJSON: {city_name}"
        )

    rain_subset = rain[
        (rain["city"] == city_name)
        &
        (rain["month"] == month)
    ].copy()

    if len(rain_subset) == 0:
        raise ValueError(
            f"No rainfall found for {city_name} {month}"
        )

    city_safe = city_name.replace(
        " ",
        "_"
    )

    run_id = f"{city_safe}_{month}"

    folder = ROOT / run_id

    folder.mkdir(
        parents=True,
        exist_ok=True
    )

    rain_csv = folder / "rain.csv"

    pd.DataFrame({
        "time": rain_subset["datetime"]
            .dt.strftime("%Y-%m-%d %H:%M:%S"),
        "precip": rain_subset["rain_mm"]
    }).to_csv(
        rain_csv,
        index=False
    )

    start = (
        rain_subset["datetime"]
        .min()
        .to_pydatetime()
    )

    stop = (
        rain_subset["datetime"]
        .max()
        .to_pydatetime()
    )

    sf = SfincsModel(
        root=str(folder / "model"),
        mode="w+"
    )

    sf.grid.create_from_region(
        region={
            "geom": city_region
        },
        res=30,
        crs=32651,
        rotated=False
    )

    sf.elevation.create(
        elevation_list=[
            {
                "elevation": "data/dem.tif"
            }
        ]
    )

    sf.mask.create_active(
        zmin=-5,
        reset_mask=True
    )

    sf.config.update({
        "tref": start,
        "tstart": start,
        "tstop": stop,
        "dtmapout": 3600,
        "dtmaxout": 999999
    })

    sf.precipitation.create_uniform(
        timeseries=str(rain_csv)
    )

    sf.write()

    subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "-v",
            f"{(folder/'model').resolve()}:/data",
            "deltares/sfincs-cpu"
        ],
        check=True
    )

    with xr.open_dataset(
        folder / "model" / "sfincs_map.nc"
    ) as ds:

        depth = (
            ds["zsmax"]
            .max("timemax")
            - ds["zb"]
        ).fillna(0)

        flooded_area_km2 = (
            int((depth > 0.15).sum())
            * 30
            * 30
            / 1e6
        )

        max_depth_m = float(
            depth.max()
        )

    return {
        "city": city_name,
        "month": month,
        "total_rain_mm": float(
            rain_subset["rain_mm"].sum()
        ),
        "max_hourly_rain_mm": float(
            rain_subset["rain_mm"].max()
        ),
        "flooded_area_km2": flooded_area_km2,
        "max_depth_m": max_depth_m
    }


rows = []

for city in cities:

    for month in months:

        print(
            f"Running {city} {month}"
        )

        try:

            result = run(
                city,
                month
            )

            rows.append(
                result
            )

            pd.DataFrame(
                rows
            ).to_csv(
                "results.csv",
                index=False
            )

            print("SUCCESS")
            print(result)

        except Exception as e:

            print(
                f"FAILED: {city} {month}"
            )

            print(e)

pd.DataFrame(
    rows
).to_csv(
    "results.csv",
    index=False
)

print("Done.")