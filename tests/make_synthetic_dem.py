"""Write a synthetic basin-and-hills DEM (EPSG:4326) to test the pipeline offline.

python tests/make_synthetic_dem.py data/raw/synthetic_dem.tif
"""

import sys
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_bounds


def synthetic(west=-87.34, south=13.96, east=-87.08, north=14.20, n=900, seed=7):
    rng = np.random.default_rng(seed)
    x = np.linspace(0, 1, n)
    xx, yy = np.meshgrid(x, x)
    z = 950 + 500 * np.hypot(xx - 0.5, yy - 0.5) ** 1.5          # basin
    for _ in range(14):                                           # hills
        cx, cy = rng.uniform(0, 1, 2)
        r, h = rng.uniform(0.04, 0.14), rng.uniform(80, 420)
        z += h * np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r ** 2))
    z += 6 * rng.standard_normal(z.shape)                         # roughness
    return z.astype("float32"), from_bounds(west, south, east, north, n, n)


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "data/raw/synthetic_dem.tif")
    out.parent.mkdir(parents=True, exist_ok=True)
    z, transform = synthetic()
    with rasterio.open(out, "w", driver="GTiff", width=z.shape[1], height=z.shape[0],
                       count=1, dtype="float32", crs="EPSG:4326", transform=transform,
                       nodata=-9999) as dst:
        dst.write(z, 1)
    print(out)
