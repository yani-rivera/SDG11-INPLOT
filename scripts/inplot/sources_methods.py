"""Sources and methods travel with every output, not only in provenance.json.

Each run folder gets:
  SOURCES_AND_METHODS.md      human-readable: every data source (citation, path/URL,
                              SHA-256), every processing step, software version, outputs
  <file>.csv-metadata.json    one per CSV, W3C CSV on the Web (CSVW) metadata: title,
                              sources, methods, licence note, and each column's meaning
                              and unit, so a CSV that travels alone still explains itself
  PNG text chunks             Title, Source, Description (methods), Software, Copyright
                              embedded in every PNG map
The maps themselves already print the data credit and a method note.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import __version__
from .config import resolve
from .provenance import file_sha256

COLUMNS = {
    "hexagons": {
        "hex_id": ("Hexagon id (flat_hex q_r axial, or H3 index)", None),
        "value": ("Value of the hexagon (see units in the description)", None),
        "n_cells": ("Grid cells inside the hexagon", "count"),
        "n_points": ("Raw points inside the hexagon", "count"),
        "covered_km2": ("Area with data inside the hexagon", "km²"),
        "x": ("Hexagon centre, easting", "m"), "y": ("Hexagon centre, northing", "m"),
        "crs": ("CRS of x and y", None),
        "lon": ("Hexagon centre, longitude (WGS84)", "degrees"),
        "lat": ("Hexagon centre, latitude (WGS84)", "degrees"),
    },
    "summary_by_zone": {
        "zone": ("Zone name, from summary.name_field", None),
        "n_cells": ("Grid cells with data inside the zone", "count"),
        "area_km2": ("Area with data inside the zone", "km²"),
        "total": ("Total inside the zone (density × cell area)", None),
        "mean_per_km2": ("Total divided by area", "per km²"),
        "mean": ("Mean of the cells inside the zone", None),
        "min": ("Minimum cell value inside the zone", None),
        "max": ("Maximum cell value inside the zone", None),
        "units": ("Units of the surface values", None),
    },
    "points_report": {
        "row": ("Row (CSV line) or feature number in the source file", None),
        "id": ("Point id", None), "name": ("Point name", None),
        "lat": ("Latitude exactly as written in the source", None),
        "lon": ("Longitude exactly as written in the source", None),
        "reason": ("Why the row was skipped: missing_coordinates, out_of_range, "
                   "swapped_lat_lon, outside_area", None),
    },
    "colocated_points": {
        "group": ("Co-located group number", None),
        "n_points": ("Points in the group", "count"),
        "lat": ("Latitude of the first point", "degrees"),
        "lon": ("Longitude of the first point", "degrees"),
        "ids": ("Point ids, separated by ;", None),
        "names": ("Point names, separated by ;", None),
        "types": ("Point types, separated by ;", None),
    },
}

DESCRIPTIONS = {
    "hexagons": "Surface values aggregated into hexagons.",
    "summary_by_zone": "Surface values summarized inside each zone polygon.",
    "points_report": "Point rows skipped by the input checks, with the reason.",
    "colocated_points": "Groups of points at the same location (within the tolerance).",
}


def lightness(hex_color):
    """CIE L* (0 black .. 100 white) of an sRGB colour."""
    from matplotlib.colors import to_rgb
    c = np.array(to_rgb(hex_color))
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    y = 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    return float(116 * np.cbrt(y) - 16 if y > 0.008856 else 903.3 * y)


def palette_check(colors):
    """Lightness order of a sequential palette: ordered data needs a steady ramp."""
    L = [lightness(c) for c in colors]
    d = np.diff(L)
    if np.all(d > 0):
        order = "light increases steadily"
    elif np.all(d < 0):
        order = "light decreases steadily"
    else:
        order = "NOT monotonic in lightness - avoid for ordered values"
    return {"colors": list(colors), "lightness": [round(v, 1) for v in L], "order": order,
            "ok": bool(np.all(d > 0) or np.all(d < 0))}


def palettes(cfg):
    """The palettes each requested map actually uses."""
    from .hexagons3d import settings as settings_3d
    out, outputs = {}, cfg["render"].get("outputs", ["tanaka"])
    if {"tanaka", "hexagons"} & set(outputs):
        out["fill (Tanaka, hexagons)"] = palette_check(cfg["render"]["fill_colormap"])
    if "tanaka" in outputs:
        out["Tanaka lines"] = {"colors": [cfg["tanaka"]["light_color"],
                                          cfg["tanaka"]["dark_color"]],
                               "order": "lit side / shaded side", "ok": True}
    if "hexagons_3d" in outputs:
        s3 = settings_3d(cfg)
        out["3-D columns"] = palette_check(s3["colormap"])
        out["3-D page / shadow"] = {"colors": [s3["background"], s3["shadow_color"]],
                                    "order": "background / shadow", "ok": True}
    return out


def _source(role, path=None, url=None, citation=None):
    rec = {"role": role, "citation": citation or "", "url": url or ""}
    if path and Path(path).exists():
        rec.update(path=Path(path).name, sha256=file_sha256(path))
    return rec


def collect(cfg, surface, area, levels_desc, stats, hexdata=None):
    """Everything an output needs to explain itself: sources + methods steps."""
    sources = []
    for i, f in enumerate(surface.files):
        url = surface.sources[i] if i < len(surface.sources) else ""
        role = {0: f"input ({surface.input_type})"}.get(i, "supporting input")
        if (cfg.get("aoi") or {}).get("mask") and Path(f).name == Path(cfg["aoi"]["mask"]).name:
            role = "boundary mask (aoi.mask)"
        sources.append(_source(role, f, url if url != f else "",
                               surface.credits if i == 0 else ""))
    if surface.input_type == "terrain" and len(surface.sources) > 1:
        sources[0]["url"] = "; ".join(surface.sources)
    s = cfg.get("summary") or {}
    if (s.get("by_zone") or s.get("by_city")) and s.get("boundaries"):
        sources.append(_source("zone boundaries (summary)", resolve(cfg, s["boundaries"])))

    methods = []
    if surface.method_note:
        methods.append(surface.method_note.rstrip(".") + ".")
    methods.append(f"Grid: {surface.crs} (UTM, metres), cell {abs(surface.transform.a):g} m; "
                   f"area {area['area_id']} bounding box W {area['west']}, S {area['south']}, "
                   f"E {area['east']}, N {area['north']} (WGS84).")
    methods.append(f"Contours: {levels_desc}.")
    outputs = cfg["render"].get("outputs", ["tanaka"])
    if "tanaka" in outputs:
        methods.append(f"Tanaka shading: each contour segment coloured and sized by how it "
                       f"faces a light from {cfg['tanaka']['light_azimuth_deg']:g}°.")
    if hexdata is not None:
        methods.append(hexdata["note"])
    if "hexagons_3d" in outputs:
        methods.append("3-D view (PyVista): column height and colour show the same value; "
                       "shadows projected geometrically along the light direction.")
    if s.get("by_zone") or s.get("by_city"):
        methods.append("Zone summary: grid cells whose centre falls inside each polygon; "
                       "only cells with data are counted.")
    methods.append("North arrow: grid north of the UTM projection (within about 1° of "
                   "true north across Honduras); on the 3-D map it follows the camera.")
    for where, rec in (cfg.get("_palette_info") or {}).items():
        if rec.get("citation"):
            sources.append({"role": f"colour palette ({where}: {rec['source']}:{rec['name']}, "
                                    f"{rec.get('source_version', '')})",
                            "citation": rec["citation"], "url": ""})
    checks = {w: r["check"] for w, r in (cfg.get("_palette_info") or {}).items() if r.get("check")}
    if checks:
        methods.append("Palette accessibility check (CAM02-UCS lightness; colour-vision "
                       "deficiency simulated with Machado et al. 2009): " + "; ".join(
                           f"{w}: " + ("passed" if c["passed"] else " ".join(w.rstrip(".") + "." for w in c["warnings"]).rstrip("."))
                           for w, c in checks.items()) + ".")
    pals = palettes(cfg)
    methods.append("Colour palettes (low to high): " + "; ".join(
        f"{name}: {' '.join(p['colors'])} ({p['order']})" for name, p in pals.items()) + ".")
    return {"sources": sources, "methods": methods, "palettes": pals,
            "software": f"SDG11-INPLOT {__version__}",
            "credits": surface.credits, "label": surface.label, "units": surface.units}


def write_run_readme(run_dir, run_id, area, info, outputs):
    lines = [f"# Sources and methods — {area['title']} · {info['label']} ({info['units']})", "",
             f"Run `{run_id}`, generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC "
             f"by {info['software']}. Full detail: `provenance.json`.", "",
             "## Data sources", ""]
    for src in info["sources"]:
        bits = [f"**{src['role']}**"]
        if src.get("citation"):
            bits.append(src["citation"])
        if src.get("path"):
            bits.append(f"file `{src['path']}` (SHA-256 `{src['sha256'][:16]}…`)")
        if src.get("url"):
            bits.append(f"from {src['url']}")
        lines.append("- " + " — ".join(bits))
    lines += ["", "## Methods", ""] + [f"{i}. {m}" for i, m in enumerate(info["methods"], 1)]
    lines += ["", "## Colour palettes", "",
              "| map | colours (low → high) | CIE L* lightness | check |",
              "|---|---|---|---|"]
    for name, p in info["palettes"].items():
        L = " → ".join(f"{v:g}" for v in p.get("lightness", [])) or "—"
        lines.append(f"| {name} | {' '.join(f'`{c}`' for c in p['colors'])} | {L} | "
                     f"{p['order']} |")
    lines += ["", "## Outputs", ""] + [f"- `{Path(o).name}`" for o in outputs]
    lines += ["", "Every CSV has a `.csv-metadata.json` file (W3C CSVW) with its sources, "
              "methods and column definitions; every PNG carries the same text in its "
              "metadata.", ""]
    path = Path(run_dir) / "SOURCES_AND_METHODS.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return str(path)


def write_csvw(csv_path, info):
    """W3C CSVW metadata next to a CSV: the table explains itself when shared alone."""
    csv_path = Path(csv_path)
    kind = next((k for k in COLUMNS if csv_path.stem.startswith(k)), None)
    with open(csv_path, encoding="utf-8-sig") as f:
        header = f.readline().strip().split(",")
    cols = []
    for name in header:
        title, unit = (COLUMNS.get(kind) or {}).get(name, (name, None))
        if name in ("value", "mean", "min", "max") and info["units"]:
            unit = info["units"]
        if name == "total":                    # density × area = a count of the label
            unit = info["label"].lower()
        col = {"name": name, "titles": name, "dc:description": title}
        if unit:
            col["unit"] = unit
        cols.append(col)
    meta = {
        "@context": "http://www.w3.org/ns/csvw",
        "url": csv_path.name,
        "dc:title": f"{info['label']} — {DESCRIPTIONS.get(kind, csv_path.stem)}",
        "dc:description": " ".join(info["methods"]),
        "dc:source": [{k: v for k, v in s.items() if v} for s in info["sources"]],
        "dc:creator": info["software"],
        "dc:rights": f"Data credits: {info['credits']}",
        "dialect": {"encoding": "utf-8-sig", "header": True},
        "tableSchema": {"columns": cols},
    }
    out = csv_path.with_name(csv_path.name + "-metadata.json")
    out.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return str(out)


def tag_png(png_path, area, info):
    """Embed title, sources and methods as PNG text chunks (readable by any image tool)."""
    from PIL import Image, PngImagePlugin
    meta = PngImagePlugin.PngInfo()
    meta.add_itxt("Title", f"{area['title']} · {info['label']} ({info['units']})")
    meta.add_itxt("Source", " | ".join(
        " — ".join(v for v in (s.get("citation"), s.get("path"), s.get("url")) if v)
        for s in info["sources"]))
    meta.add_itxt("Description", " ".join(info["methods"]))
    meta.add_itxt("Software", info["software"])
    meta.add_itxt("Copyright", info["credits"])
    with Image.open(png_path) as im:
        im.load()
        dpi = im.info.get("dpi")
        im.save(png_path, pnginfo=meta, **({"dpi": dpi} if dpi else {}))
