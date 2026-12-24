"""Contour levels and lines (in pixel coordinates) with contourpy.

Terrain keeps the old behaviour (`contours.interval_m`). Other surfaces (population,
heat...) choose levels with, in order of priority:
  contours.levels     fixed list in the surface's units (same scale across cities)
  contours.interval   fixed step in the surface's units
  contours.n_levels   that many levels spread between the min and max (default 20);
                      contours.min_value sets where the first level starts
`contours.transform` (none | log | sqrt) contours a transformed surface, so a few very
dense cells do not take all the lines. Levels are always given in the original units.
"""

import numpy as np
import contourpy


def to_display(values, transform="none"):
    v = np.asarray(values, dtype="float64")
    if transform == "log":
        return np.log10(1.0 + np.clip(v, 0, None))
    if transform == "sqrt":
        return np.sqrt(np.clip(v, 0, None))
    return v


def from_display(values, transform="none"):
    v = np.asarray(values, dtype="float64")
    if transform == "log":
        return 10.0 ** v - 1.0
    if transform == "sqrt":
        return v ** 2
    return v


def contour_levels(dem, interval):
    lo = np.ceil(np.nanmin(dem) / interval) * interval
    hi = np.floor(np.nanmax(dem) / interval) * interval
    return np.arange(lo, hi + interval / 2, interval)


def resolve_levels(surface, ccfg):
    """Return (display_array, levels_display, levels_original, description)."""
    t = ccfg.get("transform", "none")
    arr = surface.array
    disp = to_display(arr, t)
    if ccfg.get("levels"):
        orig = np.sort(np.asarray(ccfg["levels"], dtype="float64"))
        desc = f"{len(orig)} fixed levels"
    elif ccfg.get("interval"):
        step = float(ccfg["interval"])
        orig = contour_levels(arr, step)
        orig = orig[orig > np.nanmin(arr)]            # no line at the empty floor
        desc = f"every {step:g} {surface.units}"
    elif surface.input_type == "terrain" and ccfg.get("interval_m"):
        orig = contour_levels(arr, ccfg["interval_m"])
        return disp, orig, orig, f"every {ccfg['interval_m']:g} m"
    else:
        n = int(ccfg.get("n_levels", 20))
        lo, hi = np.nanmin(disp), np.nanmax(disp)
        if ccfg.get("min_value") is not None:        # first level starts here, not at the
            lo = max(lo, float(to_display(ccfg["min_value"], t)))   # near-empty fringe
            if lo >= hi:
                raise ValueError(f"contours.min_value {ccfg['min_value']} is at or above "
                                 f"the surface maximum ({float(np.nanmax(arr)):g})")
            levels_d = np.linspace(lo, hi, n + 1)[:-1]              # include min_value
            desc = f"{n} levels from {ccfg['min_value']:g} {surface.units}"
            desc += f", {t} scale" if t != "none" else ""
            return disp, levels_d, from_display(levels_d, t), desc
        if not np.isfinite(lo) or hi <= lo:
            raise ValueError("surface is flat or empty - nothing to contour")
        levels_d = np.linspace(lo, hi, n + 2)[1:-1]   # skip the exact min and max
        desc = f"{n} levels" + (f", {t} scale" if t != "none" else "")
        return disp, levels_d, from_display(levels_d, t), desc
    orig = orig[(orig >= np.nanmin(arr)) & (orig <= np.nanmax(arr))]
    if len(orig) < 2:
        raise ValueError("fewer than 2 contour levels fall inside the data range - "
                         "check contours.levels / contours.interval")
    return disp, to_display(orig, t), orig, desc + (f", {t} scale" if t != "none" else "")


def contour_lines(arr, levels, min_vertices=6):
    """Return a list of (level, Nx2 array of (col, row)) lines.
    No-data (NaN, e.g. outside aoi.mask) is masked: lines stop at its edge."""
    gen = contourpy.contour_generator(z=np.ma.masked_invalid(arr), line_type="Separate")
    lines = []
    for level in levels:
        for line in gen.lines(level):
            if len(line) >= min_vertices:
                lines.append((float(level), line))
    return lines
