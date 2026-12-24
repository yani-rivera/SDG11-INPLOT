"""Palettes for SDG11-INPLOT: scientific colour maps, custom palettes, accessibility checks."""
from .. import __version__  # noqa: F401  (one version for the whole pipeline)

from .model import Palette  # noqa: E402,F401
from .registry import get_palette, parse_spec, catalog_rows  # noqa: E402,F401
