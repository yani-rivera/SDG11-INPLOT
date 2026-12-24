"""One row per zone (city, municipality, department...): the headline numbers inside
each boundary.

summary.boundaries is required when summary.by_zone (or the older by_city) is on;
validate.py checks it. Columns depend on the surface:
  density (e.g. people per km²)  area_km2, total, mean_per_km2
  count / value                  area_km2, mean, min, max
Area counts only cells with data, so with aoi.mask a zone cut by the mask edge
reports the part inside the map.
"""

import csv

import numpy as np

from .boundaries import read_boundaries, zones_grid
from .config import resolve


def summary_enabled(cfg):
    s = cfg.get("summary") or {}
    return bool(s.get("by_zone") or s.get("by_city"))


def zone_summary(surface, cfg, out_csv):
    scfg = cfg["summary"]
    feats, src_crs = read_boundaries(resolve(cfg, scfg["boundaries"]))
    name_field = scfg["name_field"]
    arr = surface.array
    zones = zones_grid(feats, src_crs, surface)

    rows, warnings = [], []
    for i, (_g, props) in enumerate(feats):
        name = props.get(name_field, f"feature_{i + 1}")
        cells = arr[(zones == i + 1) & np.isfinite(arr)]
        row = {"zone": name, "n_cells": int(cells.size),
               "area_km2": round(cells.size * surface.cell_km2, 3)}
        if cells.size == 0:
            warnings.append(f"{name}: boundary has no cells with data inside the map area")
        if surface.kind == "density":
            row["total"] = round(float(cells.sum() * surface.cell_km2), 1)
            row["mean_per_km2"] = (round(row["total"] / row["area_km2"], 2)
                                   if row["area_km2"] else None)
        else:
            row["mean"] = round(float(cells.mean()), 3) if cells.size else None
            row["min"] = round(float(cells.min()), 3) if cells.size else None
            row["max"] = round(float(cells.max()), 3) if cells.size else None
        row["units"] = surface.units
        rows.append(row)

    with open(out_csv, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for msg in warnings:
        print("      warning:", msg)
    return rows, warnings
