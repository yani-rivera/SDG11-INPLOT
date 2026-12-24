"""Check the config before any processing starts.

All problems are collected and reported together, so one run shows everything to fix.
"""

import importlib.util

from .boundaries import EXTENSIONS as BOUNDARY_EXT
from .config import resolve
from .inputs import BUILDERS, REQUIRED_BLOCKS, input_type

RENDER_OUTPUTS = {"tanaka", "hexagons", "hexagons_3d"}
HEX_GRIDS = {"flat_hex", "h3"}
TRANSFORMS = {"none", "log", "sqrt"}
RASTER_VALUES = {"count", "density", "value"}
POINT_EXT = {".csv", ".geojson", ".json", ".gpkg"}
SURFACE_METHODS = {"kde", "distance"}
COLOCATED = {"keep", "merge", "flag_only"}


class ConfigError(ValueError):
    pass


def _has(module):
    return importlib.util.find_spec(module) is not None


def _check_normalize(cfg, kind, errors):
    by = (cfg.get("normalize") or {}).get("by")
    if by is None:
        return
    allowed = {"terrain": {"none"}}
    if kind == "raster":
        values = (cfg.get("raster") or {}).get("values", "value")
        allowed["raster"] = {"area", "none"} if values == "count" else {"none"}
    if kind == "points":
        method = (cfg.get("surface") or {}).get("method", "kde")
        allowed["points"] = {"area", "population"} if method == "kde" else {"none"}
    ok = allowed.get(kind, {"none"})
    if by not in ok:
        errors.append(f"normalize.by: {by!r} does not apply to input.type {kind!r}"
                      f" (allowed: {sorted(ok)})")


def _check_boundary_file(cfg, key, value, errors):
    """A polygon file named in the config: exists, right format, readers installed."""
    path = resolve(cfg, value)
    if not path.exists():
        errors.append(f"{key} not found: {path}")
    elif path.suffix.lower() not in BOUNDARY_EXT:
        errors.append(f"{key} must be one of {sorted(BOUNDARY_EXT)}")
    elif path.suffix.lower() == ".gpkg" and not (_has("pyogrio") and _has("shapely")):
        errors.append(f"{key}: reading a GeoPackage needs pyogrio and shapely "
                      "(pip install pyogrio shapely), or save it as GeoJSON")


def _check_points(cfg, errors):
    p = cfg["points"]
    if not p.get("file"):
        errors.append("points.file is required (CSV with lat/lon, GeoJSON or GeoPackage)")
    else:
        path = resolve(cfg, p["file"])
        if not path.exists():
            errors.append(f"points.file not found: {path}")
        elif path.suffix.lower() not in POINT_EXT:
            errors.append(f"points.file must be one of {sorted(POINT_EXT)}")
        elif path.suffix.lower() == ".gpkg" and not (_has("pyogrio") and _has("shapely")):
            errors.append("points.file: a GeoPackage needs pyogrio and shapely, "
                          "or save the points as CSV / GeoJSON")
    if not p.get("credits"):
        errors.append("points.credits is required (the data credit printed on the map)")
    action = (p.get("colocated_points") or {}).get("action", "keep")
    if action not in COLOCATED:
        errors.append(f"points.colocated_points.action must be one of {sorted(COLOCATED)}")
    method = (cfg.get("surface") or {}).get("method", "kde")
    if method not in SURFACE_METHODS:
        errors.append(f"surface.method must be one of {sorted(SURFACE_METHODS)}")
    n = cfg.get("normalize") or {}
    if n.get("by") == "population":
        if not n.get("population_raster"):
            errors.append("normalize.by: population needs normalize.population_raster "
                          "(people per cell, e.g. GHS-POP or WorldPop)")
        elif not resolve(cfg, n["population_raster"]).exists():
            errors.append(f"normalize.population_raster not found: "
                          f"{resolve(cfg, n['population_raster'])}")


def _check_mask(cfg, errors):
    mask = (cfg.get("aoi") or {}).get("mask")
    if mask:
        _check_boundary_file(cfg, "aoi.mask", mask, errors)


def _check_summary(cfg, errors):
    s = cfg.get("summary") or {}
    if not (s.get("by_zone") or s.get("by_city")):
        return
    b = s.get("boundaries")
    if not b:
        errors.append("summary.by_zone is on, so summary.boundaries is required "
                      "(zone polygons: cities, municipalities, departments...)")
        return
    _check_boundary_file(cfg, "summary.boundaries", b, errors)
    if not s.get("name_field"):
        errors.append("summary.name_field is required (the column with the zone name)")


def validate(cfg):
    errors = []
    kind = input_type(cfg)
    if kind not in BUILDERS:
        raise ConfigError(f"input.type {kind!r} is not valid; choose one of {sorted(BUILDERS)}")

    for block in REQUIRED_BLOCKS[kind]:
        if not cfg.get(block):
            errors.append(f"input.type {kind!r} needs a `{block}:` block")

    if kind == "terrain" and cfg.get("dem"):
        if cfg["dem"].get("source") == "local" and not cfg["dem"].get("credits"):
            errors.append("dem.credits is required for a local DEM (the data credit "
                          "printed on the map; Copernicus is credited automatically)")

    if kind == "raster" and cfg.get("raster"):
        r = cfg["raster"]
        if not r.get("path"):
            errors.append("raster.path is required")
        elif not resolve(cfg, r["path"]).exists():
            errors.append(f"raster.path not found: {resolve(cfg, r['path'])}")
        if r.get("values", "value") not in RASTER_VALUES:
            errors.append(f"raster.values must be one of {sorted(RASTER_VALUES)}")
        if not r.get("credits"):
            errors.append("raster.credits is required (the data credit printed on the map)")

    if kind == "points" and cfg.get("points"):
        _check_points(cfg, errors)

    _check_normalize(cfg, kind, errors)

    outputs = (cfg.get("render") or {}).get("outputs", ["tanaka"])
    bad = set(outputs) - RENDER_OUTPUTS
    if not outputs or bad:
        errors.append(f"render.outputs must be one or more of {sorted(RENDER_OUTPUTS)}")
    if "hexagons_3d" in outputs and not _has("pyvista"):
        errors.append("render.outputs: hexagons_3d needs PyVista (pip install pyvista)")
    if {"hexagons", "hexagons_3d"} & set(outputs):
        grid = (cfg.get("hexagons") or {}).get("grid", "flat_hex")
        if grid not in HEX_GRIDS:
            errors.append(f"hexagons.grid must be one of {sorted(HEX_GRIDS)}")
        elif grid == "h3" and not _has("h3"):
            errors.append("hexagons.grid: h3 needs the h3 package (pip install h3), "
                          "or use flat_hex")

    t = (cfg.get("contours") or {}).get("transform", "none")
    if t not in TRANSFORMS:
        errors.append(f"contours.transform must be one of {sorted(TRANSFORMS)}")

    _check_mask(cfg, errors)
    _check_summary(cfg, errors)

    if errors:
        raise ConfigError("Config problems (nothing was processed):\n  - "
                          + "\n  - ".join(errors))
    return kind
