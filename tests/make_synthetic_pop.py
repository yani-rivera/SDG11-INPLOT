"""Write a synthetic population raster (people per cell, EPSG:4326, ~100 m) and two
city boundaries (GeoJSON) to test the raster input offline.

python tests/make_synthetic_pop.py data/raw/synthetic_pop.tif data/raw/synthetic_cities.geojson
"""

import json
import sys
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_bounds


def synthetic(west=-87.34, south=13.96, east=-87.08, north=14.20, cell_deg=0.0009, seed=3):
    rng = np.random.default_rng(seed)
    nx = int(round((east - west) / cell_deg))
    ny = int(round((north - south) / cell_deg))
    lon = np.linspace(west, east, nx)
    lat = np.linspace(north, south, ny)
    xx, yy = np.meshgrid(lon, lat)
    pop = np.zeros((ny, nx))
    centres = [(-87.205, 14.085, 0.022, 160), (-87.175, 14.06, 0.014, 110),
               (-87.24, 14.11, 0.012, 70)]
    for _ in range(25):                                    # scattered small barrios
        centres.append((rng.uniform(-87.30, -87.12), rng.uniform(14.00, 14.16),
                        rng.uniform(0.003, 0.008), rng.uniform(15, 60)))
    for cx, cy, r, peak in centres:
        pop += peak * np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r ** 2))
    pop *= rng.uniform(0.7, 1.3, pop.shape)               # cell-to-cell noise
    pop[pop < 1] = 0                                       # empty land
    pop[:12, :12] = -200                                   # a nodata corner
    return pop.astype("float32"), from_bounds(west, south, east, north, nx, ny)


def cities():
    def box(w, s, e, n):
        return {"type": "Polygon", "coordinates": [[[w, s], [e, s], [e, n], [w, n], [w, s]]]}
    return {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"name": "Centro (test)"},
         "geometry": box(-87.235, 14.06, -87.175, 14.11)},
        {"type": "Feature", "properties": {"name": "Ciudad Este (test)"},
         "geometry": box(-87.195, 14.035, -87.155, 14.08)},
        {"type": "Feature", "properties": {"name": "Fuera del mapa (test)"},
         "geometry": box(-86.50, 14.50, -86.40, 14.60)},
    ]}


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "data/raw/synthetic_pop.tif")
    geo = Path(sys.argv[2] if len(sys.argv) > 2 else "data/raw/synthetic_cities.geojson")
    out.parent.mkdir(parents=True, exist_ok=True)
    pop, transform = synthetic()
    with rasterio.open(out, "w", driver="GTiff", width=pop.shape[1], height=pop.shape[0],
                       count=1, dtype="float32", crs="EPSG:4326", transform=transform,
                       nodata=-200) as dst:
        dst.write(pop, 1)
    with open(geo, "w", encoding="utf-8") as f:
        json.dump(cities(), f, ensure_ascii=False)
    print(out, geo, f"total people: {pop[pop > 0].sum():,.0f}")
