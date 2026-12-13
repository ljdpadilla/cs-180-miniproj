import random, subprocess
from pathlib import Path
import geopandas as gpd
import pandas as pd
import rasterio
import shapely
import xarray as xr
from rasterio.features import geometry_mask
from hydromt_sfincs import SfincsModel

projects = gpd.read_file("data/projects.geojson").to_crs(32651)
rain = pd.read_csv("data/rain_mm.csv", parse_dates=["time"])
STORMS = [0.5, 0.75, 1.0, 1.25, 1.5]
SIZES = [1, 2]          # pond depth or levee height, in meters
ROOT = Path("runs").resolve()

def make_scenarios():
    random.seed(1)      # same list every time
    ids = list(projects["id"])
    scen = [{}]                                              # baseline
    scen += [{i: s} for i in ids for s in SIZES]             # one project
    while len(scen) < 30:                                    # random combos
        pick = random.sample(ids, random.randint(2, len(ids)))
        combo = {i: random.choice(SIZES) for i in pick}
        if combo not in scen:
            scen.append(combo)
    return scen

def run(run_id, storm, combo):
    folder = ROOT / run_id
    folder.mkdir(parents=True, exist_ok=True)

    # 1. Edit a copy of the ground
    with rasterio.open("data/dem.tif") as src:
        dem = src.read(1).astype("float32")
        profile = src.profile
        valid = src.read_masks(1) > 0
        for _, p in projects.iterrows():
            if p["id"] in combo:
                inside = geometry_mask([p.geometry], dem.shape, src.transform,
                                       invert=True)
                sign = -1 if p["type"] == "pond" else 1
                dem[inside & valid] += sign * combo[p["id"]]
    profile.update(dtype="float32")
    with rasterio.open(folder / "dem.tif", "w", **profile) as dst:
        dst.write(dem, 1)

    # 2. Scale the rain
    r = rain.assign(precip=rain["precip"] * storm)
    r.to_csv(folder / "rain.csv", index=False)

    # 3. Build the model (same settings as build.py)
    sf = SfincsModel(root=str(folder / "model"), mode="w+")
    sf.grid.create_from_region(region={"geom": "data/region.geojson"},
                               res=30, crs=32651, rotated=False)
    sf.elevation.create(elevation_list=[{"elevation": str(folder / "dem.tif")}])
    sf.mask.create_active(zmin=-5, reset_mask=True)
    start = r["time"].min().to_pydatetime()
    stop = r["time"].max().to_pydatetime()
    sf.config.update({
        "tref": start,
        "tstart": start,
        "tstop": stop,
        "dtmapout": 3600,
        "dtmaxout": 999999
    })
    sf.precipitation.create_uniform(timeseries=str(folder / "rain.csv"))
    sf.write()

    # 4. Run SFINCS
    subprocess.run(["docker", "run", "--rm", f"-v{folder / 'model'}:/data",
                    "deltares/sfincs-cpu"], check=True)

    # 5. Measure flooding, ignoring the project sites themselves
    with xr.open_dataset(folder / "model" / "sfincs_map.nc") as ds:
        depth = (ds["zsmax"].max("timemax") - ds["zb"]).fillna(0).values
        site = shapely.contains_xy(projects.union_all(),
                                   ds["x"].values, ds["y"].values)
    depth = depth[~site]
    area = (depth > 0.15).sum() * 30 * 30 / 1e6
    return area, depth.max(), r["precip"].sum()

rows = []
for storm in STORMS:          # for a pilot, use [1.0]
    baseline = None
    for n, combo in enumerate(make_scenarios()):
        run_id = f"storm{storm}_s{n:02d}"
        area, deepest, total = run(run_id, storm, combo)
        if not combo:
            baseline = area
        row = {"run_id": run_id, "storm_multiplier": storm, "total_rain_mm": total}
        row.update({i: combo.get(i, 0) for i in projects["id"]})
        row.update({"flooded_area_km2": area, "max_depth_m": deepest,
                    "reduction_km2": baseline - area})
        rows.append(row)
        pd.DataFrame(rows).to_csv("results.csv", index=False)