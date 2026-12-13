import xarray as xr

ds = xr.open_dataset("max_depth.nc")

print(ds)

print("\nMaximum depth:")
print(ds["max_depth_m"].max().item())

print("\nMinimum depth:")
print(ds["max_depth_m"].min().item())