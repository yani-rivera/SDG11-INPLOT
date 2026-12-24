"""Finish the surface: smoothing (non-terrain inputs) and the optional boundary mask.

aoi.mask: a polygon file (country, municipality...). Cells outside it become no-data,
so neighbouring countries in the bounding box do not appear on the map, in the
hexagons or in the totals. Smoothing is done *within* the mask (normalized
convolution), so people across the border do not bleed into border cells.

Terrain is smoothed in preprocess.py and points by their own KDE; for those the mask
only blanks the outside.
"""

from pathlib import Path

import numpy as np
from scipy import ndimage

from .boundaries import inside_mask
from .config import resolve


def smooth_within(arr, sigma_px, mask=None):
    """Gaussian smoothing; with a mask, only cells inside contribute (normalized)."""
    if not sigma_px or sigma_px <= 0:
        return arr
    if mask is None:
        return ndimage.gaussian_filter(arr, sigma_px)
    m = mask.astype("float64")
    num = ndimage.gaussian_filter(np.where(mask, arr, 0.0), sigma_px)
    den = ndimage.gaussian_filter(m, sigma_px)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = np.where(den > 1e-9, num / den, 0.0)
    return out


def finish_surface(surface, cfg):
    acfg = cfg.get("aoi") or {}
    mask = None
    if acfg.get("mask"):
        path = resolve(cfg, acfg["mask"])
        mask = inside_mask(path, surface, all_touched=acfg.get("all_touched", True))
        if not mask.any():
            raise ValueError(f"aoi.mask {path.name} does not overlap the area's bounding box")
        surface.files.append(str(path))
        surface.stats.update(mask_file=path.name, mask_cells=int(mask.sum()),
                             mask_area_km2=round(float(mask.sum() * surface.cell_km2), 1))

    arr = surface.array.astype("float64")
    notes = []
    if surface.input_type == "raster":       # points are already smoothed by their KDE
        sigma = cfg.get("preprocess", {}).get("smooth_sigma_px", 0)
        if sigma:
            arr = smooth_within(arr, sigma, mask)
            res = abs(surface.transform.a)
            notes.append(f"smoothed σ = {sigma * res:,.0f} m"
                         + (" within the boundary" if mask is not None else ""))
    if mask is not None:
        arr = np.where(mask, arr, np.nan)
        notes.append(f"clipped to {Path(acfg['mask']).stem}")
        if surface.kind in ("density", "count"):
            per_cell = surface.cell_km2 if surface.kind == "density" else 1.0
            surface.stats["total_inside_mask"] = round(float(np.nansum(arr) * per_cell), 1)

    surface.array = arr.astype("float32")
    if notes:
        sep = ", " if surface.method_note else "Surface: "
        surface.method_note = surface.method_note + sep + ", ".join(notes)
    return surface
