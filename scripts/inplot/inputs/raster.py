"""input.type: raster — any gridded variable (population, heat, canopy...).

`raster.values` says what the cells hold, which decides how they are resampled:
  count    people (or things) per cell, e.g. GHS-POP or WorldPop. Converted to a
           density before resampling so totals are kept, then reported per km²
           (normalize.by: area) or per output cell (normalize.by: none).
  density  already per km². Resampled as an average.
  value    a continuous value (temperature, NDVI...). Resampled as an average.
"""

import math
from pathlib import Path

import numpy as np
import rasterio
from rasterio.warp import Resampling, reproject, transform, transform_bounds
from rasterio.windows import from_bounds as window_from_bounds

from ..config import resolve
from ..grid import Surface, target_grid, cell_centers
from ..preprocess import fill_nodata

EARTH_RADIUS_KM = 6371.0088


def source_cell_km2(src, window_transform, n_rows):
    """Area (km²) of each source cell, as a column vector (one value per row)."""
    if src.crs.is_projected:
        unit = src.crs.linear_units_factor[1]          # metres per CRS unit
        a = abs(window_transform.a * window_transform.e) * unit ** 2 / 1e6
        return np.full((n_rows, 1), a)
    # geographic: exact area of a lat/lon cell on a sphere
    dlon = np.deg2rad(abs(window_transform.a))
    top = window_transform.f
    edges = np.deg2rad(top + np.arange(n_rows + 1) * window_transform.e)
    area = EARTH_RADIUS_KM ** 2 * dlon * np.abs(np.sin(edges[:-1]) - np.sin(edges[1:]))
    return area.reshape(-1, 1)


def read_window(src, area, band, pad_px=3):
    """Read only the part of the source that covers the area (plus a small pad)."""
    bounds = transform_bounds("EPSG:4326", src.crs, area["west"], area["south"],
                              area["east"], area["north"], densify_pts=21)
    win = window_from_bounds(*bounds, transform=src.transform)
    # round by hand: Window rounding methods changed between rasterio versions
    col0 = max(math.floor(win.col_off) - pad_px, 0)
    row0 = max(math.floor(win.row_off) - pad_px, 0)
    col1 = min(math.ceil(win.col_off + win.width) + pad_px, src.width)
    row1 = min(math.ceil(win.row_off + win.height) + pad_px, src.height)
    if col1 <= col0 or row1 <= row0:
        raise ValueError("raster does not cover the area's bounding box - check raster.path")
    win = rasterio.windows.Window(col0, row0, col1 - col0, row1 - row0)
    data = src.read(band, window=win, masked=True).astype("float64").filled(np.nan)
    return data, src.window_transform(win)


def source_total_in_grid(data, win_transform, src_crs, dst_transform, dst_shape, dst_crs):
    """Sum of source counts whose cell centres fall inside the output grid (a check)."""
    x, y = cell_centers(win_transform, data.shape)
    gx, gy = transform(src_crs, dst_crs, x.ravel(), y.ravel())
    gx, gy = np.asarray(gx), np.asarray(gy)
    left, top = dst_transform.c, dst_transform.f
    right = left + dst_shape[1] * dst_transform.a
    bottom = top + dst_shape[0] * dst_transform.e
    inside = (gx >= left) & (gx < right) & (gy > bottom) & (gy <= top)
    return float(np.nansum(data.ravel()[inside]))


def resample_raster(path, area, res, band=1, values="value", nodata_fill="zero"):
    """Read a raster onto the area's UTM grid at `res` metres.

    count rasters come back as a density per km² (totals kept); density / value
    rasters as averages. Returns (array, transform, crs, total_source_in_grid or None).
    """
    dst_transform, width, height, dst_crs = target_grid(area, res)
    total_src = None
    with rasterio.open(path) as src:
        data, win_transform = read_window(src, area, band)
        src_crs = src.crs
        if values == "count":
            total_src = source_total_in_grid(data, win_transform, src_crs, dst_transform,
                                             (height, width), dst_crs)
            data = data / source_cell_km2(src, win_transform, data.shape[0])  # -> per km²
        out = np.full((height, width), np.nan, dtype="float64")
        reproject(source=data, destination=out, src_transform=win_transform, src_crs=src_crs,
                  src_nodata=np.nan, dst_transform=dst_transform, dst_crs=dst_crs,
                  dst_nodata=np.nan, resampling=Resampling.average)
    out = np.where(np.isnan(out), 0.0, out) if nodata_fill == "zero" else fill_nodata(out)
    return out, dst_transform, dst_crs, total_src


def build_raster(cfg, area, refresh=False):
    rcfg = cfg["raster"]
    path = resolve(cfg, rcfg["path"])
    if not Path(path).exists():
        raise FileNotFoundError(f"raster.path not found: {path}")
    values = rcfg.get("values", "value")
    res = rcfg.get("resolution_m", 100)
    by = cfg.get("normalize", {}).get("by", "area" if values == "count" else "none")
    dst_cell_km2 = res * res / 1e6
    out, dst_transform, dst_crs, total_src = resample_raster(
        path, area, res, rcfg.get("band", 1), values, rcfg.get("nodata_fill", "zero"))
    # smoothing and the boundary mask are applied afterwards, in aoi.finish_surface

    stats = {"raster_values": values, "resolution_m": res, "normalize_by": by}
    if values == "count":
        total_grid = float(np.nansum(out) * dst_cell_km2)
        stats.update(total_source_in_grid=round(total_src, 1),
                     total_on_grid=round(total_grid, 1),
                     total_ratio=round(total_grid / total_src, 4) if total_src else None)
        if by == "area":
            units, kind = "per km²", "density"
        else:                                   # counts per output cell
            out = out * dst_cell_km2
            units, kind = f"per {res:g} m cell", "count"
    elif values == "density":
        units, kind = "per km²", "density"
    else:
        units, kind = rcfg.get("units", ""), "value"

    label = cfg["input"].get("label") or Path(path).stem
    note = f"Surface: {Path(path).name}, {values} resampled to {res:,.0f} m"
    return Surface(
        array=out.astype("float32"), transform=dst_transform, crs=dst_crs,
        input_type="raster", label=label, units=rcfg.get("units") or units, kind=kind,
        files=[str(path)], sources=[rcfg.get("source_url") or str(path)],
        credits=rcfg.get("credits", ""), method_note=note, stats=stats,
    )
