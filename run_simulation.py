from pathlib import Path
import shutil
import subprocess

import geopandas as gpd
import numpy as np
import pandas as pd
import xarray as xr

from hydromt_sfincs import SfincsModel


# ============================================================
# SETTINGS
# ============================================================

ROOT = Path("runs").resolve()
ROOT.mkdir(parents=True, exist_ok=True)

CELL_SIZE = 60
FLOOD_THRESHOLD = 0.15
INITIAL_WATER_LEVEL = -10.0

DOCKER_IMAGE = "deltares/sfincs-cpu"

DATASET_FILE = ROOT / "hourly_results.csv"
SUMMARY_FILE = ROOT / "simulation_summary.csv"
FAILURE_FILE = ROOT / "simulation_failures.csv"


# ============================================================
# LOAD DATA
# ============================================================

print("\nLoading data...")

regions = gpd.read_file(
    "data/metro_manila_lgus.geojson"
).to_crs(32651)

rain = pd.read_csv(
    "data/metro_manila_rainfall_scenarios.csv"
)

rain["datetime"] = (
    pd.to_datetime(rain["datetime"], utc=True)
    .dt.tz_convert("Asia/Manila")
    .dt.tz_localize(None)
)

rain = rain.sort_values(
    ["scenario_id", "city", "datetime"]
).reset_index(drop=True)

cities = sorted(regions["name"].unique())


# ============================================================
# GENERATE SCENARIO ORDER
# ============================================================

scenario_rainfall = (
    rain.groupby("scenario_id")["rain_mm"]
    .sum()
    .sort_values(ascending=False)
)

sorted_scenarios = scenario_rainfall.index.tolist()

scenarios = []

left = 0
right = len(sorted_scenarios) - 1

while left <= right:

    scenarios.append(sorted_scenarios[left])
    left += 1

    if left <= right:
        scenarios.append(sorted_scenarios[right])
        right -= 1

pd.DataFrame({
    "order": range(1, len(scenarios) + 1),
    "scenario_id": scenarios,
    "total_rain_mm": [
        scenario_rainfall[s]
        for s in scenarios
    ]
}).to_csv(
    ROOT / "scenario_order.csv",
    index=False
)


# ============================================================
# DISPLAY SIMULATION INFORMATION
# ============================================================

total_simulations = len(scenarios) * len(cities)

print("\n============================================")
print("METRO MANILA SFINCS SIMULATION BATCH")
print("============================================")

print("Number of scenarios:", len(scenarios))
print("Number of cities:", len(cities))
print("Total simulations:", total_simulations)

print("\nCities:")

for city in cities:
    print("-", city)


# ============================================================
# CHECK DOCKER
# ============================================================

print("\nChecking Docker...")

subprocess.run(
    ["docker", "info"],
    check=True,
    stdout=subprocess.DEVNULL
)

print("Docker is ready.")


# ============================================================
# LOAD COMPLETED SIMULATIONS
# ============================================================

completed = set()

if DATASET_FILE.exists():

    existing = pd.read_csv(DATASET_FILE)

    if "simulation_id" in existing.columns:
        completed.update(
            existing["simulation_id"].dropna().unique()
        )

print("\nPreviously completed simulations:", len(completed))


# ============================================================
# SAVE RESULTS INCREMENTALLY
# ============================================================

def save_hourly(hourly):

    simulation_id = hourly["simulation_id"].iloc[0]

    hourly.to_csv(
        DATASET_FILE,
        mode="a",
        header=not DATASET_FILE.exists(),
        index=False
    )

    completed.add(simulation_id)


def save_summary(summary):

    simulation_id = summary["simulation_id"]

    if SUMMARY_FILE.exists():

        existing = pd.read_csv(SUMMARY_FILE)

        existing = existing[
            existing["simulation_id"] != simulation_id
        ]

        existing.to_csv(
            SUMMARY_FILE,
            index=False
        )

    pd.DataFrame([summary]).to_csv(
        SUMMARY_FILE,
        mode="a",
        header=not SUMMARY_FILE.exists(),
        index=False
    )


def save_failure(city, scenario_id, error):

    failure = pd.DataFrame([{
        "scenario_id": scenario_id,
        "city": city,
        "error": str(error)
    }])

    failure.to_csv(
        FAILURE_FILE,
        mode="a",
        header=not FAILURE_FILE.exists(),
        index=False
    )


# ============================================================
# PREPARE RAINFALL WINDOW
# ============================================================

def prepare_rainfall(city_name, scenario_id):

    rain_subset = rain[
        (rain["city"] == city_name)
        &
        (rain["scenario_id"] == scenario_id)
    ].copy()

    if rain_subset.empty:
        raise ValueError("No rainfall records found.")

    rain_subset = rain_subset.sort_values(
        "datetime"
    ).reset_index(drop=True)

    if rain_subset["datetime"].duplicated().any():
        raise ValueError("Duplicate rainfall timestamps.")

    # Find the wettest consecutive 24-hour period.
    # If fewer than 24 records exist, pad with zero rainfall.

    if len(rain_subset) < 24:

        missing_hours = 24 - len(rain_subset)

        last_time = rain_subset["datetime"].iloc[-1]

        padding = pd.DataFrame({
            "datetime": pd.date_range(
                start=last_time + pd.Timedelta(hours=1),
                periods=missing_hours,
                freq="h"
            ),
            "rain_mm": [0.0] * missing_hours
        })

        rain_subset = pd.concat(
            [rain_subset[["datetime", "rain_mm"]], padding],
            ignore_index=True
        )

    time_differences = rain_subset["datetime"].diff().dropna()

    if not (time_differences == pd.Timedelta(hours=1)).all():
        raise ValueError("Rainfall timestamps are not continuous.")

    rolling_rain = rain_subset["rain_mm"].rolling(24).sum()

    end_idx = rolling_rain.idxmax()
    start_idx = end_idx - 23

    rain_subset = rain_subset.iloc[
        start_idx:end_idx + 1
    ].copy().reset_index(drop=True)

    return rain_subset


# ============================================================
# EXTRACT SFINCS OUTPUT
# ============================================================

def extract_results(
    city_name,
    scenario_id,
    simulation_id,
    model_folder,
    rain_subset
):

    map_file = model_folder / "sfincs_map.nc"

    if not map_file.exists():
        raise FileNotFoundError(
            f"SFINCS output not found: {map_file}"
        )

    start = rain_subset["datetime"].iloc[0]

    with xr.open_dataset(map_file) as ds:

        if "h" not in ds or "msk" not in ds:
            raise ValueError("Missing h or msk in SFINCS output.")

        time_coord = next(
            (
                coord for coord in ds.coords
                if np.issubdtype(
                    ds[coord].dtype,
                    np.datetime64
                )
            ),
            None
        )

        if time_coord is None:
            raise ValueError("No datetime coordinate found.")

        time_dim = ds[time_coord].dims[0]

        active_mask = ds["msk"] == 1

        if int(active_mask.sum().values) == 0:
            raise ValueError("No active computational cells.")

        # SFINCS stores NaN for dry cells.
        # Convert dry cells to zero depth.
        depth = (
            ds["h"]
            .fillna(0.0)
            .where(active_mask, 0.0)
            .clip(min=0)
        )

        if not np.isfinite(depth.values).all():
            raise ValueError("Invalid water-depth values.")

        spatial_dims = [
            dim for dim in depth.dims
            if dim != time_dim
        ]

        flooded_area = (
            (depth > FLOOD_THRESHOLD)
            .sum(dim=spatial_dims)
            * CELL_SIZE**2
            / 1e6
        )

        max_depth = depth.max(
            dim=spatial_dims
        )

        output_times = pd.to_datetime(
            ds[time_coord].values
        )

        hourly = pd.DataFrame({
            "datetime": output_times,
            "hour": (
                (output_times - pd.Timestamp(start))
                .total_seconds() / 3600
            ),
            "flooded_area_km2": flooded_area.values,
            "max_depth_m": max_depth.values
        })

    # Match rainfall with simulation timestamps.
    rain_lookup = rain_subset.set_index(
        "datetime"
    )["rain_mm"]

    hourly["rain_mm"] = hourly["datetime"].map(
        rain_lookup
    ).fillna(0)

    hourly.insert(0, "city", city_name)
    hourly.insert(0, "scenario_id", scenario_id)
    hourly.insert(0, "simulation_id", simulation_id)

    return hourly


# ============================================================
# RUN ONE SIMULATION
# ============================================================

def run_simulation(city_name, scenario_id):

    city_region = regions[
        regions["name"] == city_name
    ]

    if city_region.empty:
        raise ValueError(f"City not found: {city_name}")

    simulation_id = (
        f"{scenario_id}_{city_name.replace(' ', '_')}"
    )

    folder = ROOT / simulation_id
    folder.mkdir(parents=True, exist_ok=True)

    model_folder = folder / "model"

    rain_subset = prepare_rainfall(
        city_name,
        scenario_id
    )

    start = rain_subset["datetime"].iloc[0]
    stop = start + pd.Timedelta(hours=24)

    print("\n--------------------------------------------")
    print("Simulation:", simulation_id)
    print("Rainfall start:", start)
    print("Rainfall end:", rain_subset["datetime"].iloc[-1])
    print("Total rainfall:", rain_subset["rain_mm"].sum(), "mm")
    print("--------------------------------------------")

    # Reuse an existing SFINCS output if available.
    map_file = model_folder / "sfincs_map.nc"

    if not map_file.exists():

        if model_folder.exists():
            shutil.rmtree(model_folder)

        # Prepare rainfall forcing
        rain_forcing = rain_subset[
            ["datetime", "rain_mm"]
        ].copy()

        # Add endpoint to cover the complete 24-hour period.
        rain_forcing.loc[len(rain_forcing)] = [
            pd.Timestamp(stop),
            rain_subset["rain_mm"].iloc[-1]
        ]

        rain_csv = folder / "rain.csv"

        pd.DataFrame({
            "time": rain_forcing["datetime"].dt.strftime(
                "%Y-%m-%d %H:%M:%S"
            ),
            "precip": rain_forcing["rain_mm"]
        }).to_csv(
            rain_csv,
            index=False
        )

        # Build SFINCS model
        sf = SfincsModel(
            root=str(model_folder),
            mode="w+"
        )

        sf.grid.create_from_region(
            region={
                "geom": city_region
            },
            res=CELL_SIZE,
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
            zmin=-10,
            reset_mask=True
        )

        sf.config.update({
            "tref": start.to_pydatetime(),
            "tstart": start.to_pydatetime(),
            "tstop": stop.to_pydatetime(),
            "dtmapout": 3600,
            "dtmaxout": 999999,
            "zsini": INITIAL_WATER_LEVEL,
            "storecumprcp": 1
        })

        sf.precipitation.create_uniform(
            timeseries=str(rain_csv)
        )

        sf.write()

        # Run Docker simulation
        subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "-v",
                f"{model_folder.resolve()}:/data",
                DOCKER_IMAGE
            ],
            check=True
        )

    else:

        print("Existing SFINCS output found. Reusing it.")

    # Extract hourly results
    hourly = extract_results(
        city_name,
        scenario_id,
        simulation_id,
        model_folder,
        rain_subset
    )

    # Save individual simulation results
    hourly.to_csv(
        folder / "hourly_results.csv",
        index=False
    )

    # Create summary
    summary = {
        "simulation_id": simulation_id,
        "scenario_id": scenario_id,
        "city": city_name,
        "start": start,
        "end": stop,
        "duration_hours": 24,
        "total_rain_mm": float(
            rain_subset["rain_mm"].sum()
        ),
        "max_hourly_rain_mm": float(
            rain_subset["rain_mm"].max()
        ),
        "max_flooded_area_km2": float(
            hourly["flooded_area_km2"].max()
        ),
        "max_depth_m": float(
            hourly["max_depth_m"].max()
        )
    }

    return hourly, summary


# ============================================================
# RUN ALL SIMULATIONS
# ============================================================

successful = 0
failed = 0
skipped = 0

for scenario_index, scenario_id in enumerate(
    scenarios,
    start=1
):

    print("\n\n============================================")
    print(
        f"SCENARIO {scenario_index}/{len(scenarios)}: "
        f"{scenario_id}"
    )
    print("============================================")

    for city_index, city in enumerate(
        cities,
        start=1
    ):

        simulation_id = (
            f"{scenario_id}_{city.replace(' ', '_')}"
        )

        # Skip completed simulations
        if simulation_id in completed:

            print(
                f"\nSKIPPED ({city_index}/{len(cities)}): "
                f"{simulation_id} already completed."
            )

            skipped += 1
            continue

        try:

            hourly, summary = run_simulation(
                city,
                scenario_id
            )

            # Save immediately after each successful simulation
            save_hourly(hourly)
            save_summary(summary)

            successful += 1

            print("\nSUCCESS:", simulation_id)
            print(
                "Maximum flooded area:",
                f"{summary['max_flooded_area_km2']:.4f} km2"
            )
            print(
                "Maximum depth:",
                f"{summary['max_depth_m']:.4f} m"
            )

        except Exception as e:

            failed += 1

            print("\nFAILED:", simulation_id)
            print(repr(e))

            save_failure(
                city,
                scenario_id,
                e
            )

            continue

        print("\nProgress:")
        print("Successful:", successful)
        print("Failed:", failed)
        print("Skipped:", skipped)
        print("Completed total:", len(completed))
        print("Expected total:", total_simulations)


# ============================================================
# FINAL REPORT
# ============================================================

print("\n\n============================================")
print("ALL SIMULATIONS FINISHED")
print("============================================")

print("Successful this run:", successful)
print("Failed this run:", failed)
print("Skipped previously completed:", skipped)
print("Total completed:", len(completed))
print("Expected simulations:", total_simulations)

print("\nOutput files:")

print("Hourly surrogate dataset:")
print(DATASET_FILE)

print("\nSimulation summaries:")
print(SUMMARY_FILE)

print("\nFailed simulations:")
print(FAILURE_FILE)

print("\nScenario order:")
print(ROOT / "scenario_order.csv")

if DATASET_FILE.exists():

    final_data = pd.read_csv(DATASET_FILE)

    print("\nFinal dataset dimensions:", final_data.shape)

    print(
        "Unique simulations:",
        final_data["simulation_id"].nunique()
    )

    print(
        "Unique cities:",
        final_data["city"].nunique()
    )

    print(
        "Unique scenarios:",
        final_data["scenario_id"].nunique()
    )

print("\nBatch completed.")