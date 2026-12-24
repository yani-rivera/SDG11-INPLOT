"""Tanaka (illuminated contours) plane from an elevation GeoTIFF.

Same method as SDG11-TANAKA-STYLE: contour segments facing the light are light, those facing away
are dark, and lines get thicker the more directly they face towards or away from it.
"""
import glob

import contourpy
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.collections import LineCollection
from matplotlib.colors import BoundaryNorm, LinearSegmentedColormap
from scipy import ndimage


def find_dem(root, patterns):
    """First file that matches, or None."""
    return next((f for p in patterns for f in sorted(glob.glob(str(root / p)))), None)


def read_dem(path, frame, px):
    """Elevation resampled to the frame, on roughly square ground cells (north at the top)."""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.transform import from_bounds
    from rasterio.warp import reproject
    h = round(px * frame.height)
    out = np.full((h, px), np.nan, "float32")
    with rasterio.open(path) as src:
        reproject(rasterio.band(src, 1), out, src_nodata=src.nodata, dst_nodata=np.nan, dst_crs="EPSG:4326",
                  dst_transform=from_bounds(frame.w, frame.s, frame.e, frame.n, px, h), resampling=Resampling.bilinear)
    empty = np.isnan(out)
    if empty.mean() > 0.02:
        raise SystemExit(f"{path} does not cover the whole map area ({empty.mean():.0%} is empty)")
    if empty.any():
        out = out[tuple(ndimage.distance_transform_edt(empty, return_indices=True)[1])]
    return out


def image(root, lay, frame, px=1800):
    """The Tanaka map as a flat picture, ready to lie on its plane."""
    cells = lay.get("cells", 480)
    dem = ndimage.gaussian_filter(read_dem(find_dem(root, lay["dem"]), frame, cells), lay["smooth_cells"])
    step = lay["interval_m"]
    levels = np.arange(np.floor(dem.min() / step) * step, np.ceil(dem.max() / step) * step + step, step)
    h = dem.shape[0]

    segs = []
    gen = contourpy.contour_generator(z=dem, line_type="Separate")
    for lv in levels:
        segs += [np.stack([a[:-1], a[1:]], 1) for a in gen.lines(lv) if len(a) >= 8]
    segs = np.concatenate(segs)
    mid = segs.mean(1)
    d_row, d_col = np.gradient(dem)
    at = lambda g: ndimage.map_coordinates(g, [mid[:, 1], mid[:, 0]], order=1, mode="nearest")
    east, north = at(d_col), -at(d_row)
    size = np.hypot(east, north)
    size[size == 0] = 1
    az = np.deg2rad(lay["light_azimuth_deg"])
    facing = -(east * np.sin(az) + north * np.cos(az)) / size

    fig = plt.figure(figsize=(6, 6 * h / cells), dpi=px / 6)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.axis("off")
    cmap = LinearSegmentedColormap.from_list("land", lay["colors"], N=max(2, len(levels) - 1))
    ax.contourf(dem, levels=levels, cmap=cmap, norm=BoundaryNorm(levels, cmap.N))
    lo, hi = lay["line_width"]
    widths = lo + (hi - lo) * np.abs(facing)
    ax.add_collection(LineCollection(segs + (0.5, 0.7), colors="#0d1418", alpha=0.28, linewidths=widths * 1.4))
    ax.add_collection(LineCollection(segs, colors=np.where(facing > 0, lay["light"], lay["dark"]),
                                     linewidths=widths, capstyle="round"))
    ax.set_xlim(0, cells - 1)
    ax.set_ylim(h - 1, 0)
    fig.canvas.draw()
    rgb = np.asarray(fig.canvas.buffer_rgba())[..., :3].astype(np.float32) / 255
    plt.close(fig)
    return rgb
