"""Hexagon map: aggregate the surface's grid cells into hexagons.

hexagons.grid:
  flat_hex  flat-topped hexagons in the UTM grid, anchored at the CRS origin so the same
            cell_area_km2 gives the same cells on every run. No extra package needed.
  h3        Uber H3 cells at hexagons.resolution (needs `pip install h3`).
hexagons.value:
  auto      density surfaces -> per km² (total / covered area); counts -> sum; values -> mean
  sum | mean | density
Partial hexagons at the map edge are divided by the area actually covered, not the full
hexagon area, so edge cells are not underestimated.
"""

import csv

import numpy as np
from matplotlib.collections import PolyCollection
from matplotlib.colors import ListedColormap
from rasterio.warp import transform as warp_transform

from .contours import to_display, from_display
from .grid import cell_centers
from .render import _extent, map_frame, finish_frame, legend_spec, colormap

SQRT3 = np.sqrt(3.0)


# ---------- flat-topped hexagons in projected metres ----------

def flat_hex_radius(cell_area_km2):
    return np.sqrt(2.0 * cell_area_km2 * 1e6 / (3.0 * SQRT3))


def flat_hex_ids(x, y, radius):
    """Axial (q, r) of the hexagon containing each point (cube rounding)."""
    q = (2.0 / 3.0) * x / radius
    r = (-x / 3.0 + SQRT3 / 3.0 * y) / radius
    cx, cz = q, r
    cy = -cx - cz
    rx, ry, rz = np.round(cx), np.round(cy), np.round(cz)
    dx, dy, dz = np.abs(rx - cx), np.abs(ry - cy), np.abs(rz - cz)
    fix_x = (dx > dy) & (dx > dz)
    fix_z = ~fix_x & (dz >= dy)
    rx = np.where(fix_x, -ry - rz, rx)
    rz = np.where(fix_z, -rx - ry, rz)
    return rx.astype(np.int64), rz.astype(np.int64)


def flat_hex_polygon(q, r, radius):
    cx = radius * 1.5 * q
    cy = radius * SQRT3 * (r + q / 2.0)
    ang = np.deg2rad(np.arange(0, 360, 60))
    return np.column_stack([cx + radius * np.cos(ang), cy + radius * np.sin(ang)]), (cx, cy)


# ---------- aggregation ----------

def _cell_keys(surface, hcfg):
    """One hexagon key per grid cell, plus a function key -> (polygon, centre)."""
    x, y = cell_centers(surface.transform, surface.array.shape)
    grid = hcfg.get("grid", "flat_hex")
    if grid == "flat_hex":
        radius = flat_hex_radius(float(hcfg.get("cell_area_km2", 0.1)))
        q, r = flat_hex_ids(x.ravel(), y.ravel(), radius)
        keys = [f"{a}_{b}" for a, b in zip(q, r)]

        def geom(key):
            a, b = map(int, key.split("_"))
            return flat_hex_polygon(a, b, radius)
        return keys, geom

    import h3                                            # optional dependency
    res = int(hcfg.get("resolution", 9))
    lon, lat = warp_transform(surface.crs, "EPSG:4326", x.ravel(), y.ravel())
    keys = [h3.latlng_to_cell(la, lo, res) for la, lo in zip(lat, lon)]

    def geom(key):
        ring = h3.cell_to_boundary(key)                  # ((lat, lon), ...)
        gx, gy = warp_transform("EPSG:4326", surface.crs, [p[1] for p in ring],
                                [p[0] for p in ring])
        poly = np.column_stack([gx, gy])
        return poly, tuple(poly.mean(axis=0))
    return keys, geom


def aggregate_points(surface, hcfg, how):
    """Hexagons from the raw points (not the smoothed surface): an honest check on the
    KDE. density = (weighted) points per km² of hexagon; sum = (weighted) points."""
    p = surface.points
    grid = hcfg.get("grid", "flat_hex")
    if grid == "flat_hex":
        area_km2 = float(hcfg.get("cell_area_km2", 0.1))
        radius = flat_hex_radius(area_km2)
        q, r = flat_hex_ids(p["x"], p["y"], radius)
        keys = np.array([f"{a}_{b}" for a, b in zip(q, r)])

        def geom(key):
            a, b = map(int, key.split("_"))
            return flat_hex_polygon(a, b, radius)

        def hex_area(_key):
            return area_km2
    else:
        import h3                                        # optional dependency
        res = int(hcfg.get("resolution", 9))
        lon, lat = warp_transform(surface.crs, "EPSG:4326", p["x"], p["y"])
        keys = np.array([h3.latlng_to_cell(la, lo, res) for la, lo in zip(lat, lon)])

        def geom(key):
            ring = h3.cell_to_boundary(key)
            gx, gy = warp_transform("EPSG:4326", surface.crs, [c[1] for c in ring],
                                    [c[0] for c in ring])
            poly = np.column_stack([gx, gy])
            return poly, tuple(poly.mean(axis=0))

        def hex_area(key):
            return h3.cell_area(key, unit="km^2")
    uniq, inv = np.unique(keys, return_inverse=True)
    sums = np.bincount(inv, weights=p["w"])
    counts = np.bincount(inv)
    rows = []
    for key, s_, n in zip(uniq, sums, counts):
        poly, (cx, cy) = geom(key)
        a = hex_area(key)
        rows.append({"hex_id": key, "value": float(s_ / a if how == "density" else s_),
                     "n_cells": int(n), "covered_km2": float(a), "x": float(cx),
                     "y": float(cy), "poly": poly})
    units = "per km²" if how == "density" else "points"
    return rows, how, units


def aggregate(surface, hcfg):
    """Return (rows, value_kind, units) with one row per hexagon."""
    how = hcfg.get("value", "auto")
    if how == "auto":
        how = {"density": "density", "count": "sum"}.get(surface.kind, "mean")
    if surface.points is not None and how in ("density", "sum"):
        return aggregate_points(surface, hcfg, how)
    keys, geom = _cell_keys(surface, hcfg)
    vals = surface.array.ravel().astype("float64")
    ok = np.isfinite(vals)
    if surface.kind == "density" and how in ("sum", "density"):
        vals = vals * surface.cell_km2                  # density -> amount per cell

    uniq, inv = np.unique(np.asarray(keys)[ok], return_inverse=True)
    sums = np.bincount(inv, weights=vals[ok])
    counts = np.bincount(inv)
    covered_km2 = counts * surface.cell_km2
    if how == "sum":
        value, units = sums, ("total" if surface.kind == "density" else surface.units)
    elif how == "density":
        value, units = sums / covered_km2, "per km²"
    else:
        value, units = sums / counts, surface.units

    rows = []
    for key, v, n, a in zip(uniq, value, counts, covered_km2):
        poly, (cx, cy) = geom(key)
        rows.append({"hex_id": key, "value": float(v), "n_cells": int(n),
                     "covered_km2": float(a), "x": float(cx), "y": float(cy), "poly": poly})
    return rows, how, units


def write_hex_csv(rows, crs, path, count_label="n_cells"):
    """Hexagon values as an open table (utf-8-sig), with lon/lat of each centre.
    count_label: n_cells (grid cells in the hexagon) or n_points (raw points)."""
    lon, lat = warp_transform(crs, "EPSG:4326", [r["x"] for r in rows], [r["y"] for r in rows])
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["hex_id", "value", count_label, "covered_km2", "x", "y", "crs", "lon", "lat"])
        for r, lo, la in zip(rows, lon, lat):
            w.writerow([r["hex_id"], f"{r['value']:.6g}", r["n_cells"],
                        f"{r['covered_km2']:.4f}", f"{r['x']:.1f}", f"{r['y']:.1f}", crs,
                        f"{lo:.6f}", f"{la:.6f}"])


def prepare_hexagons(surface, cfg, levels_display, levels_original):
    """Aggregate once; the flat and 3-D hexagon maps both draw from this."""
    hcfg = cfg.get("hexagons") or {}
    t = (cfg.get("contours") or {}).get("transform", "none")
    rows, how, units = aggregate(surface, hcfg)
    all_values = np.array([r["value"] for r in rows])
    if units == surface.units:          # same units as the contours: share their scale
        lv_d, lv_o = levels_display, levels_original
    else:                               # e.g. totals per hexagon: own levels, same transform
        n = int((cfg.get("contours") or {}).get("n_levels", 20))
        d = to_display(all_values[all_values > 0] if (all_values > 0).any() else all_values, t)
        lv_d = np.linspace(d.min(), d.max(), n + 2)[1:-1]
        lv_o = from_display(lv_d, t)

    rows_low = []
    if hcfg.get("empty_cells", "hide") == "hide" and how in ("sum", "density"):
        # below the lowest level counts as empty (smoothing leaves near-zero tails),
        # the same rule the contours follow: no line below the first level.
        # The 3-D map can still draw those as flat tiles (hexagons_3d.low_cells).
        rows_low = [r for r in rows if r["value"] < lv_o[0]]
        rows = [r for r in rows if r["value"] >= lv_o[0]]
    if not rows:
        raise ValueError("no hexagons with values - check the surface or hexagons settings")

    source = ("raw points" if surface.points is not None and how in ("density", "sum")
              else "grid cells")
    size = (f"{float(hcfg.get('cell_area_km2', 0.1)):g} km² flat hexagons"
            if hcfg.get("grid", "flat_hex") == "flat_hex"
            else f"H3 resolution {int(hcfg.get('resolution', 9))}")
    return {
        "rows": rows,
        "rows_low": rows_low,
        "values": np.array([r["value"] for r in rows]),
        "how": how, "units": units, "transform": t,
        "levels_display": lv_d, "levels_original": lv_o,
        "title": f"{surface.label} ({units})" if units else surface.label,
        "note": f"Hexagons: {size}, value = {how} of {source}.",
        "stats": {"n_hexagons": len(rows), "hex_value": how, "hex_units": units},
        "count_label": "n_points" if source == "raw points" else "n_cells",
    }


def render_hexagons(surface, area, cfg, hexdata, out_base, credits, note):
    """Draw the flat hexagon map; returns the written paths."""
    hcfg, rcfg = cfg.get("hexagons") or {}, cfg["render"]
    rows, values, t = hexdata["rows"], hexdata["values"], hexdata["transform"]
    legend = legend_spec(hexdata["levels_display"], hexdata["levels_original"],
                         hexdata["title"], rcfg)
    cmap = colormap(rcfg)
    face = cmap(legend["norm"](to_display(values, t)))

    extent = _extent(surface.array, surface.transform)
    fig, ax, layout = map_frame(extent, rcfg, True)
    if (cfg.get("aoi") or {}).get("mask"):
        # faint land under the hexagons, so the outline still reads where cells are empty
        land = np.where(np.isfinite(surface.array), 1.0, np.nan)
        base = ListedColormap([cmap(0.0)])
        ax.imshow(land, extent=extent, cmap=base, alpha=float(hcfg.get("land_alpha", 0.35)),
                  interpolation="nearest", origin="upper", zorder=1)
    ax.add_collection(PolyCollection([r["poly"] for r in rows], facecolors=face,
                                     edgecolors=rcfg["background"],
                                     linewidths=float(hcfg.get("edge_width", 0.15)),
                                     zorder=2))
    ax.set_xlim(extent[0], extent[1])
    ax.set_ylim(extent[2], extent[3])
    ax.set_aspect("auto")
    return finish_frame(fig, layout, area, rcfg, credits,
                        f"{note} {hexdata['note']}".strip(), legend, out_base)
