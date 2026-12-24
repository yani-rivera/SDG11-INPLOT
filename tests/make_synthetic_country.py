"""Synthetic country-level test data (NOT real data):
  - a ~1 km population raster (EPSG:4326) over the HND bounding box, with towns inside
    a rough outline AND towns across the border (to test that aoi.mask removes them)
  - a rough, approximate outline (GeoJSON) - not the real border
  - two zones (west / east halves) for the zone summary

python tests/make_synthetic_country.py data/raw/synthetic_country_pop.tif \
    data/raw/synthetic_country_outline.geojson data/raw/synthetic_country_zones.geojson
"""

import json
import sys
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_bounds

BBOX = (-89.45, 12.90, -83.05, 16.60)
OUTLINE = [(-89.35, 14.43), (-88.2, 15.72), (-87.5, 15.9), (-86.0, 15.95), (-84.9, 15.95),
           (-83.15, 15.0), (-84.6, 14.75), (-85.1, 14.2), (-86.0, 13.95), (-86.75, 13.25),
           (-87.35, 12.98), (-87.8, 13.4), (-88.5, 13.85), (-89.2, 14.1), (-89.35, 14.43)]
INSIDE = [(-87.20, 14.09, 0.06, 9000), (-88.03, 15.50, 0.06, 8000), (-86.80, 15.70, 0.04, 3000),
          (-87.19, 13.32, 0.04, 2500), (-87.64, 14.45, 0.03, 1500), (-85.90, 14.70, 0.03, 900)]
OUTSIDE = [(-89.19, 13.69, 0.07, 9000),     # across the southwest border
           (-86.35, 13.09, 0.04, 3000),     # across the south border
           (-89.30, 15.00, 0.04, 2000)]     # across the west border


def raster(cell_deg=0.009, seed=11):
    rng = np.random.default_rng(seed)
    w, s, e, n = BBOX
    nx, ny = int(round((e - w) / cell_deg)), int(round((n - s) / cell_deg))
    xx, yy = np.meshgrid(np.linspace(w, e, nx), np.linspace(n, s, ny))
    pop = np.zeros((ny, nx))
    for cx, cy, r, peak in INSIDE + OUTSIDE:
        pop += peak * np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r ** 2))
    pop += rng.gamma(0.6, 8, pop.shape)               # thin rural population everywhere
    pop *= rng.uniform(0.8, 1.2, pop.shape)
    return pop.astype("float32"), from_bounds(w, s, e, n, nx, ny)


def feature(name, coords):
    return {"type": "Feature", "properties": {"shapeName": name},
            "geometry": {"type": "Polygon", "coordinates": [coords]}}


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "data/raw/synthetic_country_pop.tif")
    outline = Path(sys.argv[2] if len(sys.argv) > 2 else "data/raw/synthetic_country_outline.geojson")
    zones = Path(sys.argv[3] if len(sys.argv) > 3 else "data/raw/synthetic_country_zones.geojson")
    out.parent.mkdir(parents=True, exist_ok=True)
    pop, transform = raster()
    with rasterio.open(out, "w", driver="GTiff", width=pop.shape[1], height=pop.shape[0],
                       count=1, dtype="float32", crs="EPSG:4326", transform=transform) as dst:
        dst.write(pop, 1)
    w, s, e, n = BBOX
    with open(outline, "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection",
                   "features": [feature("Outline (test, approximate)", OUTLINE)]}, f)
    with open(zones, "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": [
            feature("Oeste (test)", [(w, s), (-87.0, s), (-87.0, n), (w, n), (w, s)]),
            feature("Este (test)", [(-87.0, s), (e, s), (e, n), (-87.0, n), (-87.0, s)])]}, f)
    print(out, outline, zones)
