import rasterio
from rasterio.warp import calculate_default_transform
from rasterio.warp import reproject
from rasterio.warp import Resampling

src_file = "data/dem.tif"
dst_file = "data/dem_32651.tif"

with rasterio.open(src_file) as src:

    transform, width, height = calculate_default_transform(
        src.crs,
        "EPSG:32651",
        src.width,
        src.height,
        *src.bounds
    )

    kwargs = src.meta.copy()

    kwargs.update({
        "crs": "EPSG:32651",
        "transform": transform,
        "width": width,
        "height": height
    })

    with rasterio.open(dst_file, "w", **kwargs) as dst:

        for i in range(1, src.count + 1):

            reproject(
                source=rasterio.band(src, i),
                destination=rasterio.band(dst, i),
                src_transform=src.transform,
                src_crs=src.crs,
                dst_transform=transform,
                dst_crs="EPSG:32651",
                resampling=Resampling.bilinear
            )

print("done")