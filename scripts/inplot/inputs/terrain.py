"""input.type: terrain — a DEM (Copernicus GLO-30 or a local GeoTIFF).

Reads the `dem:` block exactly as before, so older configs still run unchanged.
"""

from ..fetch_dem import get_dem
from ..grid import Surface
from pathlib import Path

from ..preprocess import prepare

DEFAULT_CREDITS = (
    "Copernicus DEM GLO-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH "
    "2014-2018, provided under COPERNICUS by the European Union and ESA")


def build_terrain(cfg, area, refresh=False):
    dem_path, dem_sources, dem_cache = get_dem(cfg, area, refresh)
    dem_path = Path(dem_path)
    arr, transform, crs = prepare(dem_path, area, cfg)
    label = cfg.get("input", {}).get("label") or "Elevation"
    res = cfg["dem"]["resolution_m"]
    sigma = cfg["preprocess"].get("smooth_sigma_px", 0)
    source = ("Copernicus DEM GLO-30" if cfg["dem"]["source"] == "copernicus"
              else f"local DEM {dem_path.name}")
    note = (f"Surface: {source}, reprojected to {crs} at {res:g} m (bilinear), gaps filled "
            f"with the nearest value" + (f", smoothed σ = {sigma * res:g} m" if sigma else ""))
    return Surface(
        array=arr, transform=transform, crs=crs, input_type="terrain",
        label=label, units="m", kind="value",
        files=[str(dem_path)], sources=dem_sources,
        # a local DEM credits its own source (dem.credits, required); Copernicus keeps
        # render.credits or the standard Copernicus line
        credits=(cfg["dem"].get("credits") if cfg["dem"]["source"] == "local"
                 else cfg["render"].get("credits") or DEFAULT_CREDITS),
        method_note=note,
        stats={"dem_cache": dem_cache, "dem_source": cfg["dem"]["source"]},
    )
