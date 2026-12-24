"""Load lat/lon points and check them before they become a surface.

Accepts CSV (utf-8 or utf-8-sig, lat/lon columns in decimal degrees, WGS84),
GeoJSON points, or a GeoPackage (needs pyogrio + shapely). Every row that is skipped
is written to points_report.csv with the reason, so nothing disappears silently:
  missing_coordinates   lat or lon empty / not a number
  out_of_range          |lat| > 90 or |lon| > 180
  swapped_lat_lon       outside the area, but inside it with lat and lon swapped
  outside_area          outside the area's bounding box (or outside aoi.mask)
  filtered_out          does not match points.filter (not an error; not reported)
Co-located points (closer than tolerance_m) are a choice, not an error:
  keep       every point stays (10 services in one building count 10 times in KDE)
  merge      one point per location, weights summed (the information moves to the weight)
  flag_only  nothing changes; the groups are only reported
Either way the groups go to colocated_points.csv.
"""

import csv
import json
from pathlib import Path

import numpy as np
from rasterio.warp import transform as warp_transform

from .config import resolve


def _num(v):
    try:
        f = float(str(v).strip().replace(",", "."))
        return f if np.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def read_records(path, pcfg):
    """Return a list of dicts with at least lat, lon and the original fields."""
    path = Path(path)
    lat_f, lon_f = pcfg.get("lat_field", "lat"), pcfg.get("lon_field", "lon")
    ext = path.suffix.lower()
    if ext == ".csv":
        with open(path, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        for r in rows:
            r["_lat"], r["_lon"] = _num(r.get(lat_f)), _num(r.get(lon_f))
        return rows
    if ext in (".geojson", ".json"):
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        rows = []
        for feat in data.get("features", []):
            props = dict(feat.get("properties") or {})
            g = feat.get("geometry") or {}
            if g.get("type") == "Point" and len(g.get("coordinates", [])) >= 2:
                props["_lon"], props["_lat"] = _num(g["coordinates"][0]), _num(g["coordinates"][1])
            else:
                props["_lon"] = props["_lat"] = None
            rows.append(props)
        return rows
    if ext == ".gpkg":
        import pyogrio                                   # optional dependency
        from shapely import from_wkb                     # optional dependency
        meta, _fids, geoms, fields = pyogrio.raw.read(path)
        rows = []
        for i, g in enumerate(geoms):
            props = {n: fields[j][i] for j, n in enumerate(meta["fields"])}
            pt = from_wkb(g) if g is not None else None
            props["_lon"], props["_lat"] = (pt.x, pt.y) if pt is not None else (None, None)
            rows.append(props)
        return rows                                       # assumed WGS84, as documented
    raise ValueError(f"points.file must be .csv, .geojson/.json or .gpkg, got {ext}")


def _matches(row, filt):
    for k, v in (filt or {}).items():
        allowed = v if isinstance(v, list) else [v]
        if str(row.get(k, "")).strip() not in [str(a) for a in allowed]:
            return False
    return True


def check_points(rows, pcfg, area):
    """Split rows into kept and skipped (with reasons)."""
    w, s, e, n = area["west"], area["south"], area["east"], area["north"]

    def inside(lat, lon):
        return s <= lat <= n and w <= lon <= e

    kept, skipped, n_filtered = [], [], 0
    for i, r in enumerate(rows):
        if not _matches(r, pcfg.get("filter")):
            n_filtered += 1
            continue
        lat, lon = r["_lat"], r["_lon"]
        reason = None
        if lat is None or lon is None:
            reason = "missing_coordinates"
        elif abs(lat) > 90 or abs(lon) > 180:
            reason = ("swapped_lat_lon" if abs(lon) <= 90 and abs(lat) <= 180
                      and inside(lon, lat) else "out_of_range")
        elif not inside(lat, lon):
            reason = "swapped_lat_lon" if inside(lon, lat) else "outside_area"
        r["_row"] = i + 2 if pcfg["file"].lower().endswith(".csv") else i + 1
        (skipped if reason else kept).append((r, reason) if reason else r)
    return kept, skipped, n_filtered


def colocated_groups(x, y, tol_m):
    """Group index per point: points in the same tol_m cell share a location."""
    if tol_m <= 0:
        return np.arange(len(x))
    keys = np.stack([np.floor(x / tol_m), np.floor(y / tol_m)], axis=1)
    _, inv = np.unique(keys, axis=0, return_inverse=True)
    return inv.ravel()


def write_report(path, skipped, pcfg):
    """Skipped rows with the coordinates exactly as they were in the file."""
    idf, nf = pcfg.get("id_field", "id"), pcfg.get("name_field", "name")
    lat_f, lon_f = pcfg.get("lat_field", "lat"), pcfg.get("lon_field", "lon")
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["row", "id", "name", "lat", "lon", "reason"])
        for r, reason in skipped:
            lat = r.get(lat_f, r["_lat"])
            lon = r.get(lon_f, r["_lon"])
            wr.writerow([r.get("_row", ""), r.get(idf, ""), r.get(nf, ""),
                         "" if lat is None else lat, "" if lon is None else lon, reason])


def write_colocated(path, kept, groups, pcfg):
    idf, nf = pcfg.get("id_field", "id"), pcfg.get("name_field", "name")
    tf = pcfg.get("type_field")
    counts = np.bincount(groups)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["group", "n_points", "lat", "lon", "ids", "names", "types"])
        for g in np.nonzero(counts > 1)[0]:
            members = [kept[i] for i in np.nonzero(groups == g)[0]]
            wr.writerow([int(g), len(members), members[0]["_lat"], members[0]["_lon"],
                         ";".join(str(m.get(idf, "")) for m in members),
                         ";".join(str(m.get(nf, "")) for m in members),
                         ";".join(str(m.get(tf, "")) for m in members) if tf else ""])


def load_points(cfg, area, crs, inside_fn=None):
    """Return (x, y, w, stats, writers) in map metres, after all checks.

    writers: functions(run_dir) -> path that write points_report.csv and
    colocated_points.csv once the run folder exists.
    """
    pcfg = cfg["points"]
    path = resolve(cfg, pcfg["file"])
    rows = read_records(path, pcfg)
    kept, skipped, n_filtered = check_points(rows, pcfg, area)
    if kept:
        x, y = warp_transform("EPSG:4326", crs, [r["_lon"] for r in kept],
                              [r["_lat"] for r in kept])
        x, y = np.asarray(x), np.asarray(y)
    else:
        x = y = np.empty(0)
    if inside_fn is not None and len(x):                 # aoi.mask
        ok = inside_fn(x, y)
        skipped += [(r, "outside_area") for r, k in zip(kept, ok) if not k]
        kept = [r for r, k in zip(kept, ok) if k]
        x, y = x[ok], y[ok]
    if not len(x):
        raise ValueError(f"no usable points in {path.name} after the checks "
                         f"({len(skipped)} skipped, {n_filtered} filtered out)")

    wf = pcfg.get("weight_field")
    w = np.array([_num(r.get(wf)) or 0.0 for r in kept]) if wf else np.ones(len(x))

    co = pcfg.get("colocated_points") or {}
    action, tol = co.get("action", "keep"), float(co.get("tolerance_m", 5))
    groups = colocated_groups(x, y, tol)
    writers = []
    stats = {"points_read": len(rows), "points_filtered_out": n_filtered,
             "points_skipped": len(skipped), "points_used": len(x),
             "colocated_action": action, "colocated_tolerance_m": tol}
    for reason in ("missing_coordinates", "out_of_range", "swapped_lat_lon", "outside_area"):
        stats[f"skipped_{reason}"] = sum(1 for _r, rs in skipped if rs == reason)
    counts = np.bincount(groups)
    stats.update(colocated_groups=int((counts > 1).sum()),
                 colocated_points=int(counts[counts > 1].sum()))

    def _report(run_dir):
        out = Path(run_dir) / "points_report.csv"
        write_report(out, skipped, pcfg)
        return str(out)

    def _colocated(run_dir):
        out = Path(run_dir) / "colocated_points.csv"
        write_colocated(out, kept, groups, pcfg)
        return str(out)
    writers += [_report, _colocated]
    if action == "merge":
        n = groups.max() + 1
        mx = np.bincount(groups, weights=x) / np.bincount(groups)
        my = np.bincount(groups, weights=y) / np.bincount(groups)
        mw = np.bincount(groups, weights=w, minlength=n)
        x, y, w = mx, my, mw
        stats["points_after_merge"] = len(x)
    return x, y, w, stats, writers
