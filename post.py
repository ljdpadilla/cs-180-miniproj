import xarray as xr

ds = xr.open_dataset("model/sfincs_map.nc")

depth = (ds["zsmax"].max("timemax") - ds["zb"]).fillna(0)

flooded = depth > 0.15

print(
    "Flooded area (km2):",
    int(flooded.sum()) * 30 * 30 / 1e6
)

depth.name = "max_depth_m"
depth.to_netcdf("max_depth.nc")