"""Run SDG11-INPLOT:  python scripts/run.py --config config/config.yaml

input.type in the config picks the input (terrain | raster); render.outputs picks the
maps (tanaka, hexagons, hexagons_3d); aoi.mask clips to a boundary (country, municipality);
summary.by_zone adds one row per zone, e.g. city or department (boundaries required).
Quick tests without editing the file:  --set contours.n_levels=12 --set render.dpi=150
"""

import argparse
import sys

import numpy as np
from datetime import datetime, timezone
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPTS.parent
sys.path.insert(0, str(SCRIPTS))

from inplot.config import load_config, load_area, resolve, apply_overrides  # noqa: E402
from inplot.validate import validate, ConfigError                         # noqa: E402
from inplot.colors import resolve_colors, PaletteError                    # noqa: E402
from inplot.inputs import build_surface                                   # noqa: E402
from inplot.contours import contour_lines, resolve_levels                 # noqa: E402
from inplot.tanaka import segment_facing, pixel_to_map, style_segments    # noqa: E402
from inplot.render import render_map, legend_spec                         # noqa: E402
from inplot.hexagons import prepare_hexagons, render_hexagons, write_hex_csv  # noqa: E402
from inplot.aoi import finish_surface                                     # noqa: E402
from inplot.summary import zone_summary, summary_enabled                  # noqa: E402
from inplot.provenance import write_provenance, append_run_log            # noqa: E402
from inplot import sources_methods as sm                                  # noqa: E402


def method_note(surface, level_desc, cfg, light=False):
    """The method line printed on every map: how the surface was built."""
    parts = [surface.method_note, f"Contours: {level_desc}"]
    if light:
        parts.append(f"Light from {cfg['tanaka']['light_azimuth_deg']:g}°")
    return ". ".join(p for p in parts if p) + "."


def run_tanaka(surface, cfg, area, run_dir, base, levels):
    disp, lv_d, lv_o, desc = levels
    lines = contour_lines(disp, lv_d, cfg["contours"].get("min_vertices", 6))
    az = cfg["tanaka"]["light_azimuth_deg"]
    segs_px, facing = segment_facing(disp, lines, az)
    segs_map = pixel_to_map(segs_px, surface.transform)
    colors, widths = style_segments(facing, cfg["tanaka"])
    legend = None
    if surface.input_type != "terrain":
        legend = legend_spec(lv_d, lv_o, f"{surface.label} ({surface.units})", cfg["render"])
    written = render_map(disp, surface.transform, segs_map, colors, widths, facing, lv_d,
                         area, cfg["render"], cfg.get("shadow"), az,
                         run_dir / f"tanaka_{base}", surface.credits,
                         method_note(surface, desc, cfg, light=True), legend)
    return written, {"n_contour_lines": len(lines), "n_segments": int(len(facing))}


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=str(PROJECT_ROOT / "config" / "config.yaml"))
    ap.add_argument("--refresh-dem", action="store_true",
                    help="download the DEM again even if it is cached")
    ap.add_argument("--set", dest="overrides", action="append", default=[],
                    metavar="KEY=VALUE", help="override a config value (recorded in provenance)")
    args = ap.parse_args()

    cfg = load_config(args.config)
    overrides = apply_overrides(cfg, args.overrides)
    try:
        kind = validate(cfg)
        resolve_colors(cfg)          # palette names -> hex lists (+ citations, checks)
    except (ConfigError, PaletteError) as e:
        sys.exit(str(e))
    area = load_area(cfg)
    if (cfg.get("input") or {}).get("subtitle"):     # e.g. "People per km² · 2025"
        area = {**area, "subtitle": cfg["input"]["subtitle"]}
    outputs_wanted = cfg["render"].get("outputs", ["tanaka"])
    run_id = f"{cfg['area_id']}_{kind}_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"
    run_dir = resolve(cfg, cfg["output"]["dir"]) / run_id
    base = f"{cfg['area_id']}_{kind}"

    print(f"[1/4] Input: {kind}")
    surface = finish_surface(build_surface(cfg, area, args.refresh_dem), cfg)

    print("[2/4] Contour levels")
    levels = resolve_levels(surface, cfg["contours"])
    run_dir.mkdir(parents=True, exist_ok=True)      # only once there is something to write
    reports = [write(run_dir) for write in surface.writers]   # e.g. points_report.csv

    stats = {"crs": surface.crs, "grid_shape": list(surface.array.shape),
             "value_min": float(np.nanmin(surface.array)),
             "value_max": float(np.nanmax(surface.array)),
             "units": surface.units, "contours": levels[3], **surface.stats}
    written = []
    print(f"[3/4] Render: {', '.join(outputs_wanted)}")
    if "tanaka" in outputs_wanted:
        paths, s = run_tanaka(surface, cfg, area, run_dir, base, levels)
        written += paths
        stats.update(s)
    hexdata = None
    if {"hexagons", "hexagons_3d"} & set(outputs_wanted):
        hexdata = prepare_hexagons(surface, cfg, levels[1], levels[2])
        note = method_note(surface, levels[3], cfg) or ""
        if "hexagons" in outputs_wanted:
            written += render_hexagons(surface, area, cfg, hexdata,
                                       run_dir / f"hexagons_{base}", surface.credits, note)
        if "hexagons_3d" in outputs_wanted:
            from inplot.hexagons3d import render_hexagons_3d   # needs pyvista
            written += render_hexagons_3d(surface, area, cfg, hexdata,
                                          run_dir / f"hexagons3d_{base}", surface.credits,
                                          note)
        csv_path = run_dir / f"hexagons_{base}.csv"
        write_hex_csv(hexdata["rows"], surface.crs, csv_path, hexdata["count_label"])
        written.append(str(csv_path))
        stats.update(hexdata["stats"])

    print("[4/4] Summary + provenance")
    if summary_enabled(cfg):
        out_csv = run_dir / f"summary_by_zone_{base}.csv"
        rows, warnings = zone_summary(surface, cfg, out_csv)
        written.append(str(out_csv))
        stats.update(n_zones=len(rows), summary_warnings=warnings)

    written += reports

    # sources + methods on every output: run README, CSVW per CSV, PNG metadata
    info = sm.collect(cfg, surface, area, levels[3], stats, hexdata)
    for name, pal in info["palettes"].items():
        if not pal["ok"]:
            print(f"      warning: palette '{name}' is not monotonic in lightness - "
                  "higher values will not always look stronger")
    for where, rec in cfg.get("_palette_info", {}).items():
        for w in (rec.get("check") or {}).get("warnings", []):
            print(f"      palette check ({where}): {w}")
    stats["palettes"] = {k: {"colors": v["colors"], "order": v["order"]}
                         for k, v in info["palettes"].items()}
    stats["palette_sources"] = cfg.get("_palette_info", {})
    meta_files = []
    for path in written:
        if path.endswith(".csv"):
            meta_files.append(sm.write_csvw(path, info))
        elif path.endswith(".png"):
            sm.tag_png(path, area, info)
    written += meta_files
    if cfg["render"].get("poster_check"):     # colour blindness, greyscale, phone size
        from inplot.palettes.poster_check import poster_sheet
        for png in [p for p in written if p.endswith(".png")]:
            files = poster_sheet(png, run_dir / "checks")
            written += [files["sheet"], files["phone"]]
    written.append(sm.write_run_readme(run_dir, run_id, area, info, written))
    if kind == "terrain":                   # names used by the 0.1 provenance
        stats.update(elev_min_m=stats["value_min"], elev_max_m=stats["value_max"])
    record = write_provenance(cfg, area, run_id, run_dir, surface,
                              [str(p) for p in written], stats, overrides)
    append_run_log(resolve(cfg, cfg["output"]["run_log"]), record)
    print("Done:", *written, sep="\n  ")


if __name__ == "__main__":
    main()
