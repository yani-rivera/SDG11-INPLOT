"""Load the YAML config and the area catalog."""

import csv
from pathlib import Path

import yaml


def load_config(path):
    path = Path(path)
    with path.open(encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    cfg["_config_path"] = str(path.resolve())
    cfg["_project_root"] = str(path.resolve().parent.parent)
    return cfg


def apply_overrides(cfg, overrides):
    """Apply command-line overrides like "input.type=raster" or "contours.n_levels=15".

    Values are parsed as YAML (numbers, lists, true/false). Returns the list applied,
    which provenance records so the config file never silently disagrees with the run.
    """
    applied = []
    for item in overrides or []:
        if "=" not in item:
            raise ValueError(f"--set expects key.path=value, got {item!r}")
        key, raw = item.split("=", 1)
        node = cfg
        parts = key.strip().split(".")
        for p in parts[:-1]:
            node = node.setdefault(p, {})
            if not isinstance(node, dict):
                raise ValueError(f"--set {key}: {p!r} is not a section")
        node[parts[-1]] = yaml.safe_load(raw)
        applied.append(f"{key.strip()}={raw}")
    return applied


def resolve(cfg, relative):
    """Resolve a config path relative to the project root."""
    p = Path(relative)
    return p if p.is_absolute() else Path(cfg["_project_root"]) / p


def load_area(cfg):
    """Return the catalog row for cfg['area_id'], with numeric fields cast."""
    catalog = resolve(cfg, cfg["areas_catalog"])
    with catalog.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            if row["area_id"] == cfg["area_id"]:
                for k in ("west", "south", "east", "north"):
                    row[k] = float(row[k])
                row["utm_epsg"] = int(row["utm_epsg"])
                return row
    raise KeyError(f"area_id {cfg['area_id']!r} not found in {catalog}")
