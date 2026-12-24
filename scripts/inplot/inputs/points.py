"""input.type: points — lat/lon points (schools, hospitals, intersections...) turned
into a surface.

surface.method:
  kde       kernel density: points per km² (normalize.by: area), or per N people
            (normalize.by: population; the population raster is smoothed with the same
            kernel, and cells with too few people are left blank instead of exploding)
  distance  straight-line distance to the nearest point, in km, capped at max_km.
            Straight lines cross ravines and rivers; network or slope-aware travel
            time is a later step.
The bandwidth decides the shape of a KDE: it is printed on the map and in provenance.
"""

from pathlib import Path

import numpy as np
from scipy import ndimage

from ..aoi import smooth_within
from ..boundaries import inside_mask
from ..config import resolve
from ..grid import Surface, target_grid
from ..points_io import load_points
from .raster import resample_raster


def _mask_lookup(cfg, transform, shape, crs):
    """Function (x, y) -> inside aoi.mask, or None when there is no mask."""
    mask_path = (cfg.get("aoi") or {}).get("mask")
    if not mask_path:
        return None, None
    tmp = Surface(array=np.zeros(shape), transform=transform, crs=crs, input_type="points",
                  label="", units="")
    grid = inside_mask(resolve(cfg, mask_path), tmp,
                       all_touched=(cfg.get("aoi") or {}).get("all_touched", True))

    def inside(x, y):
        col = np.floor((x - transform.c) / transform.a).astype(int)
        row = np.floor((y - transform.f) / transform.e).astype(int)
        ok = (row >= 0) & (row < shape[0]) & (col >= 0) & (col < shape[1])
        out = np.zeros(len(x), dtype=bool)
        out[ok] = grid[row[ok], col[ok]]
        return out
    return inside, grid


def _bin(x, y, w, transform, shape):
    counts = np.zeros(shape)
    col = np.floor((x - transform.c) / transform.a).astype(int)
    row = np.floor((y - transform.f) / transform.e).astype(int)
    ok = (row >= 0) & (row < shape[0]) & (col >= 0) & (col < shape[1])
    np.add.at(counts, (row[ok], col[ok]), w[ok])
    return counts


def build_points(cfg, area, refresh=False):
    pcfg, scfg = cfg["points"], cfg.get("surface") or {}
    method = scfg.get("method", "kde")
    res = float(scfg.get("resolution_m", 50))
    transform, width, height, crs = target_grid(area, res)
    shape = (height, width)
    cell_km2 = res * res / 1e6
    inside_fn, mask_grid = _mask_lookup(cfg, transform, shape, crs)
    x, y, w, stats, writers = load_points(cfg, area, crs, inside_fn)
    path = resolve(cfg, pcfg["file"])
    label = cfg["input"].get("label") or Path(path).stem
    by = (cfg.get("normalize") or {}).get("by", "area" if method == "kde" else "none")
    files = [str(path)]
    stats.update(surface_method=method, resolution_m=res, normalize_by=by)

    if method == "distance":
        seeds = _bin(x, y, np.ones(len(x)), transform, shape) > 0
        dist_km = ndimage.distance_transform_edt(~seeds) * res / 1000.0
        max_km = scfg.get("max_km")
        if max_km:
            dist_km = np.minimum(dist_km, float(max_km))
        arr, units, kind = dist_km, "km", "value"
        note = (f"Surface: straight-line distance to the nearest of {len(x):,} points "
                f"({path.name}), {res:g} m grid"
                + (f", capped at {float(max_km):g} km" if max_km else ""))
        pts = None
    else:
        bw = float(scfg.get("bandwidth_m", 400))
        sigma = bw / res
        counts = _bin(x, y, w, transform, shape)
        smoothed = ndimage.gaussian_filter(counts, sigma, mode="constant")
        density = smoothed / cell_km2                         # points per km²
        stats.update(bandwidth_m=bw, points_weight_total=float(w.sum()),
                     points_weight_on_grid=round(float(smoothed.sum()), 2))
        note = (f"Surface: kernel density of {len(x):,} points ({path.name}), "
                f"bandwidth {bw:g} m, {res:g} m grid")
        pts = {"x": x, "y": y, "w": w}
        if by == "population":
            ncfg = cfg["normalize"]
            pop_path = resolve(cfg, ncfg["population_raster"])
            pop, *_ = resample_raster(pop_path, area, res, ncfg.get("band", 1), "count")
            pop_s = (smooth_within(pop, sigma, mask_grid) if mask_grid is not None
                     else ndimage.gaussian_filter(pop, sigma, mode="constant"))
            per = float(ncfg.get("per", 1000))
            min_pop = float(ncfg.get("min_population_density", 50))
            with np.errstate(divide="ignore", invalid="ignore"):
                arr = np.where(pop_s >= min_pop, density / pop_s * per, np.nan)
            units, kind = f"per {per:,.0f} people", "value"
            files.append(str(pop_path))
            note += (f"; divided by population smoothed the same way "
                     f"({pop_path.name}), blank under {min_pop:g} people/km²")
            stats.update(population_raster=pop_path.name, per=per,
                         min_population_density=min_pop)
        else:
            arr, units, kind = density, "per km²", "density"

    return Surface(
        array=arr.astype("float32"), transform=transform, crs=crs, input_type="points",
        label=label, units=units, kind=kind, files=files, sources=[pcfg.get("source_url")
                                                                   or str(path)],
        credits=pcfg.get("credits", ""), method_note=note, stats=stats, points=pts,
        writers=writers)
