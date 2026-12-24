"""The common grid every input builder returns.

Whatever the input (DEM, population raster, later points), the rest of the pipeline
only sees a Surface: a 2-D array on the area's UTM grid plus what it measures.
"""

from dataclasses import dataclass, field

import numpy as np
from rasterio.transform import from_origin
from rasterio.warp import transform_bounds


@dataclass
class Surface:
    array: np.ndarray              # values on the grid (NaN = no data)
    transform: object              # rasterio Affine, UTM metres
    crs: str                       # e.g. "EPSG:32616"
    input_type: str                # terrain | raster | ...
    label: str                     # what the values are, shown on the map
    units: str                     # e.g. "m", "people per km²"
    kind: str = "value"            # "density": per km² (sums to totals); "value": mean-able
    files: list = field(default_factory=list)     # local input files (hashed in provenance)
    sources: list = field(default_factory=list)   # URLs / paths the data came from
    credits: str = ""              # data credit line for the map
    method_note: str = ""          # how the surface was built, printed on the map
    stats: dict = field(default_factory=dict)
    points: dict = None            # points input only: {"x", "y", "w"} in map metres, so
                                   # hexagons can count the raw points, not the smoothed surface
    writers: list = field(default_factory=list)   # f(run_dir) -> path, run once the folder exists

    @property
    def cell_km2(self):
        return abs(self.transform.a * self.transform.e) / 1e6


def target_grid(area, resolution_m):
    """(transform, width, height, crs) of the UTM grid covering the area's bbox."""
    crs = f"EPSG:{area['utm_epsg']}"
    left, bottom, right, top = transform_bounds("EPSG:4326", crs, area["west"], area["south"],
                                                area["east"], area["north"])
    width = int(np.ceil((right - left) / resolution_m))
    height = int(np.ceil((top - bottom) / resolution_m))
    return from_origin(left, top, resolution_m, resolution_m), width, height, crs


def cell_centers(transform, shape):
    """x, y arrays (map coordinates) of every cell centre."""
    rows, cols = np.indices(shape)
    x = transform.c + (cols + 0.5) * transform.a
    y = transform.f + (rows + 0.5) * transform.e
    return x, y
