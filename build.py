from datetime import datetime
from hydromt_sfincs import SfincsModel

sf = SfincsModel(root="model", mode="w+")

# Grid: chop the area into 30 m squares
sf.grid.create_from_region(region={"geom": "data/region.geojson"},
                           res=30, crs=32651, rotated=False)
# Ground height
sf.elevation.create(elevation_list=[{"elevation": "data/dem.tif"}])
# Which squares are simulated
sf.mask.create_active(zmin=-5, reset_mask=True)
# Storm dates (match your rain file)
sf.config.update({
    "tref": datetime(2026, 9, 20),
    "tstart": datetime(2026, 9, 20),
    "tstop": datetime(2026, 9, 24, 23),
    "dtmapout": 3600,
    "dtmaxout": 432000
})
# Rain
sf.precipitation.create_uniform(timeseries="data/rain_mm.csv")
sf.write()