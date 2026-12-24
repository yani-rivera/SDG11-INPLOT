"""Input builders. `input.type` in the config picks one; each returns a grid.Surface.

To add a new input type: write a build_<type>(cfg, area, refresh) function that returns
a Surface, add it to BUILDERS, and add its required blocks to REQUIRED_BLOCKS.
"""

from .terrain import build_terrain
from .raster import build_raster
from .points import build_points

BUILDERS = {
    "terrain": build_terrain,
    "raster": build_raster,
    "points": build_points,
}

# config blocks each input type needs (checked before any processing)
REQUIRED_BLOCKS = {
    "terrain": ["dem"],
    "raster": ["raster"],
    "points": ["points"],
}


def input_type(cfg):
    """The selected input type. Configs without an `input` block are terrain (old format)."""
    return (cfg.get("input") or {}).get("type", "terrain")


def build_surface(cfg, area, refresh=False):
    kind = input_type(cfg)
    if kind not in BUILDERS:
        raise ValueError(f"input.type {kind!r} is not valid; choose one of {sorted(BUILDERS)}")
    return BUILDERS[kind](cfg, area, refresh)
