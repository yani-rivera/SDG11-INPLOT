"""Resolve palette names in the config into colours, once, before anything is drawn.

Every colour-ramp key accepts three forms:

    render.fill_colormap: ["#5d7a72", "#8a9a7b", "#e2d6c0"]      # hex list (as before)
    render.fill_colormap: crameri:bamako                         # source:name
    render.fill_colormap: {spec: crameri:oleron, ramp_range: [0.55, 0.95], n: 9, reverse: false}

Keys handled: render.fill_colormap, hexagons_3d.colormap.
A custom Tanaka palette (kind: tanaka) also carries line colours; they are used for
tanaka.light_color / tanaka.dark_color when tanaka.lines_from_palette: true.

After resolve_colors(cfg) every key holds a plain hex list, so the renderers are
unchanged; cfg["_palette_info"] records where each ramp came from (spec, citation,
package version, accessibility check) for provenance and SOURCES_AND_METHODS.md.
"""
from __future__ import annotations

from .config import resolve
from .palettes.accessibility import check_palette
from .palettes.model import Palette, validate_hex
from .palettes.registry import get_palette

RAMP_KEYS = (("render", "fill_colormap"), ("hexagons_3d", "colormap"))
DEFAULT_LIBRARY = "catalogs/palettes_custom.yaml"
DEFAULT_CHECKS = {"monotonic_tolerance": 2.0, "min_lightness_span": 30,
                  "min_category_distance": 10, "min_line_contrast": 15}


class PaletteError(ValueError):
    pass


def _library(cfg):
    p = (cfg.get("palettes") or {}).get("library", DEFAULT_LIBRARY)
    return resolve(cfg, p)


def _checks(cfg):
    return {**DEFAULT_CHECKS, **((cfg.get("palettes") or {}).get("checks") or {})}


def _resolve_one(cfg, value, where):
    """Return (Palette, spec_record) for a ramp value, or (None, None) for a hex list/None."""
    if value is None or isinstance(value, list):
        if isinstance(value, list):
            try:
                validate_hex(value)
            except ValueError as e:
                raise PaletteError(f"{where}: {e}") from None
        return None, None
    if isinstance(value, str):
        spec = {"spec": value}
    elif isinstance(value, dict) and value.get("spec"):
        spec = dict(value)
    else:
        raise PaletteError(f"{where}: use a hex list, 'source:name', or {{spec: source:name, ...}}")
    src, _, name = spec["spec"].partition(":")
    if not name:
        raise PaletteError(f"{where}: palette spec must look like 'source:name', got {spec['spec']!r}")
    try:
        pal = get_palette({"source": src, "name": name}, library_path=_library(cfg),
                          n=spec.get("n"), ramp_range=tuple(spec.get("ramp_range", (0.0, 1.0))),
                          reverse=bool(spec.get("reverse", False)))
    except (KeyError, ValueError, ImportError) as e:
        msg = e.args[0] if e.args else str(e)
        raise PaletteError(f"{where}: {msg}") from None
    return pal, spec


def resolve_colors(cfg):
    """Replace palette names with hex lists in place; record their origin and checks."""
    info, errors = {}, []
    tanaka = cfg.setdefault("tanaka", {})
    for block, key in RAMP_KEYS:
        if block not in cfg or key not in (cfg.get(block) or {}):
            continue
        where = f"{block}.{key}"
        try:
            pal, spec = _resolve_one(cfg, cfg[block][key], where)
        except PaletteError as e:
            errors.append(str(e))
            continue
        if pal is None:
            continue
        cfg[block][key] = list(pal.colors)
        rec = {"spec": spec, "source": pal.source, "name": pal.name, "kind": pal.kind,
               "colors": pal.colors, "citation": pal.citation,
               "source_version": pal.source_version, "ramp_range": pal.spec.get("ramp_range")}
        if where == "render.fill_colormap" and tanaka.get("lines_from_palette"):
            if not (pal.light and pal.shadow):
                errors.append("tanaka.lines_from_palette: true needs a palette with light and "
                              f"shadow colours (a custom kind: tanaka palette); {pal.spec_id} has none")
            else:
                tanaka["light_color"], tanaka["dark_color"] = pal.light, pal.shadow
                rec["lines"] = {"light": pal.light, "shadow": pal.shadow}
        info[where] = rec
    if errors:
        raise PaletteError("Palette problems (nothing was processed):\n  - " + "\n  - ".join(errors))

    # accessibility check for every ramp actually used (named or hex list)
    for block, key in RAMP_KEYS:
        colors = (cfg.get(block) or {}).get(key)
        if not isinstance(colors, list) or len(colors) < 2:
            continue
        where = f"{block}.{key}"
        lines = where == "render.fill_colormap" and "tanaka" in cfg.get("render", {}).get("outputs", ["tanaka"])
        pal = Palette(where, "config", colors, "tanaka" if lines else "sequential",
                      tanaka.get("light_color") if lines else None,
                      tanaka.get("dark_color") if lines else None)
        rec = info.setdefault(where, {"spec": "hex list in config", "source": "config",
                                      "colors": colors, "citation": ""})
        rec["check"] = check_palette(pal, _checks(cfg))
    cfg["_palette_info"] = info
    return info
