"""Read and check the layers config."""
from pathlib import Path
import yaml

KINDS = {"imagined", "tanaka", "towers", "image", "water_from_image", "waterways", "lines", "points", "graded_points"}


def _merge(base, extra):
    """Put `extra` on top of `base`, going down into nested sections."""
    for k, v in extra.items():
        base[k] = _merge(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return base


def _read(path):
    """Read a config. One that says `extends: other.yaml` only holds what changes (such as a translation)."""
    if not path.exists():
        raise SystemExit(f"{path} not found. Start from the template: copy config/templates/{path.name} to {path}")
    cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
    if "extends" not in cfg:
        return cfg
    base = _read(path.parent / cfg.pop("extends"))
    texts = cfg.pop("translate_layers", {})
    _merge(base, cfg)
    by_name = {old: t for name, t in texts.items() for old in [name, *t.pop("was", [])]}
    left = [l["name"] for l in base["layers"] if l["name"] not in by_name]
    if texts and left:
        raise SystemExit(f"{path.name}: no translation for {', '.join(left)}. Add it under translate_layers.")
    for lay in base["layers"]:
        _merge(lay, by_name.get(lay["name"], {}))
    return base


def load(path):
    cfg = _read(Path(path))
    w, s, e, n = cfg["area"]["bbox"]
    if not (w < e and s < n):
        raise SystemExit("area.bbox must be [west, south, east, north]")
    for lay in cfg["layers"]:
        if lay["kind"] not in KINDS:
            raise SystemExit(f"Layer '{lay['name']}': unknown kind '{lay['kind']}'")
        src = lay.get("source") or {}
        for key in ("from", "url", "obtained", "credit"):
            if not src.get(key):
                raise SystemExit(f"Layer '{lay['name']}': fill in source.{key} (where the data came from)")
    return cfg


def drop_missing_terrain(cfg, root):
    """The Tanaka plane is optional: without an elevation file the map is made without it."""
    from . import terrain
    cfg["layers"] = [l for l in cfg["layers"] if l["kind"] != "tanaka" or terrain.find_dem(root, l["dem"])]
