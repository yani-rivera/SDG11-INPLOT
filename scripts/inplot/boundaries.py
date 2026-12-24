"""Read polygon boundaries and burn them onto the surface grid.

Used by the mask (aoi.mask) and the zone summary (summary.boundaries).
GeoJSON is read with the standard library and assumed WGS84 (EPSG:4326, as RFC 7946
says) unless it names a CRS. A GeoPackage needs pyogrio and shapely.
"""

import json
from pathlib import Path

from rasterio.features import rasterize
from rasterio.warp import transform_geom

EXTENSIONS = {".geojson", ".json", ".gpkg"}


def _read_geojson(path):
    with open(path, encoding="utf-8-sig") as f:
        data = json.load(f)
    crs = "EPSG:4326"
    name = (((data.get("crs") or {}).get("properties") or {}).get("name") or "")
    if "EPSG" in name.upper():                       # e.g. urn:ogc:def:crs:EPSG::32616
        crs = "EPSG:" + name.replace("::", ":").split(":")[-1]
    feats = data["features"] if data.get("type") == "FeatureCollection" else [data]
    return [(f["geometry"], f.get("properties") or {}) for f in feats if f.get("geometry")], crs


def _read_gpkg(path):
    import pyogrio                                   # optional dependency
    from shapely import from_wkb                     # optional dependency
    meta, _fids, geoms, fields = pyogrio.raw.read(path)
    names = meta["fields"]
    feats = []
    for i, g in enumerate(geoms):
        if g is None:
            continue
        feats.append((from_wkb(g).__geo_interface__,
                      {n: fields[j][i] for j, n in enumerate(names)}))
    return feats, meta["crs"]


def read_boundaries(path):
    """Return ([(geometry, properties), ...], crs_string)."""
    path = Path(path)
    return _read_gpkg(path) if path.suffix.lower() == ".gpkg" else _read_geojson(path)


def zones_grid(feats, src_crs, surface, all_touched=False):
    """int32 grid: 0 outside every polygon, i+1 inside feature i."""
    return rasterize(
        ((transform_geom(src_crs, surface.crs, g), i + 1) for i, (g, _p) in enumerate(feats)),
        out_shape=surface.array.shape, transform=surface.transform, fill=0, dtype="int32",
        all_touched=all_touched)


def inside_mask(path, surface, all_touched=True):
    """Boolean grid: True inside any polygon of the file."""
    feats, crs = read_boundaries(path)
    if not feats:
        raise ValueError(f"no polygons in {path}")
    return zones_grid(feats, crs, surface, all_touched) > 0
