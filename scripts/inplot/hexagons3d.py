"""3-D hexagon map: every hexagon becomes a column; height and colour both show the
value. Rendered with PyVista (pip install pyvista), lit from the same direction as
the Tanaka light, with shadows projected on the ground, then framed like the other maps
(title, legend, method note, credits).

Height follows contours.transform (log / sqrt), so a few dense cores do not turn into
skyscrapers while the rest of the map looks flat. Read exact values from the
hexagon CSV or the zone summary: 3-D is for the picture, not for reading numbers.

hexagons_3d:
  max_height_frac  tallest column, as a fraction of the map width (0.12)
  base_height_frac thickness of the lowest tiles (0.004)
  gap              shrink each hexagon by this fraction, so seams show (0.06)
  low_cells        flat: hexagons below the lowest level drawn as flat tiles | hide
  camera           azimuth (0 = looking north from the south), elevation, zoom
  light_elevation  degrees above the horizon (azimuth = tanaka.light_azimuth_deg)
  shadows          cast shadows on the ground and low tiles: shadow_strength (opacity,
                   0.28), shadow_softness (edge blur, 2.5), shadow_color
  background, title_color, colormap (warm cream-to-brown by default), window_px
"""

import numpy as np

from .contours import to_display
from .render import map_frame, finish_frame, legend_spec, colormap

DEFAULTS = {
    "max_height_frac": 0.12, "base_height_frac": 0.004, "gap": 0.06, "low_cells": "flat",
    "camera": {"azimuth": -15.0, "elevation": 38.0, "zoom": 1.15},
    "light_elevation": 40.0, "shadows": True, "shadow_strength": 0.28,
    "shadow_softness": 2.5, "shadow_color": "#3b2a1c", "ambient": 0.45,
    "background": "#efebe4", "title_color": "#7d7a74",
    # warm ramp for a light background (render.fill_colormap is tuned for dark maps)
    "colormap": ["#f4f0dc", "#ecd9a8", "#e3b071", "#cf7d3f", "#a24a1f", "#6e2a12"],
    "window_px": [3000, 2000],
}


def settings(cfg):
    s = {**DEFAULTS, **(cfg.get("hexagons_3d") or {})}
    s["camera"] = {**DEFAULTS["camera"], **((cfg.get("hexagons_3d") or {}).get("camera") or {})}
    return s


def prism_mesh(polys, heights, gap):
    """One PolyData with a closed prism per polygon. Returns (points, faces, n_faces_each)."""
    points, faces, n_faces = [], [], []
    offset = 0
    for poly, h in zip(polys, heights):
        poly = np.asarray(poly, dtype="float64")
        if np.allclose(poly[0], poly[-1]):
            poly = poly[:-1]                                  # drop a closing vertex
        k = len(poly)
        c = poly.mean(axis=0)
        ring = c + (poly - c) * (1.0 - gap)
        bottom = np.column_stack([ring, np.zeros(k)])
        top = np.column_stack([ring, np.full(k, h)])
        points.append(np.vstack([bottom, top]))
        b = offset + np.arange(k)
        t = b + k
        faces.append(np.concatenate([[k], t]))               # top
        faces.append(np.concatenate([[k], b[::-1]]))         # bottom
        for i in range(k):                                   # sides
            j = (i + 1) % k
            faces.append(np.array([4, b[i], b[j], t[j], t[i]]))
        n_faces.append(k + 2)
        offset += 2 * k
    return np.vstack(points), np.concatenate(faces), np.array(n_faces)


def shadow_mesh_parts(polys, heights, light_dir, z_plane):
    """Shadow of each column on the plane z = z_plane, cast along light_dir.

    The shadow of a prism is the convex hull of its base and its top projected along
    the light. Computed geometrically (not with GPU shadow maps), so it looks the same
    on every machine and graphics card.
    """
    from scipy.spatial import ConvexHull
    lx, ly, lz = light_dir
    pts_all, faces = [], []
    offset = 0
    for poly, h in zip(polys, heights):
        rise = h - z_plane
        if rise <= 1e-9:
            continue
        poly = np.asarray(poly, dtype="float64")
        top = poly - rise * np.array([lx, ly]) / lz              # top ring on the plane
        cand = np.vstack([poly, top])
        hull = cand[ConvexHull(cand).vertices]
        pts_all.append(np.column_stack([hull, np.full(len(hull), z_plane)]))
        faces.append(np.concatenate([[len(hull)], offset + np.arange(len(hull))]))
        offset += len(hull)
    if not pts_all:
        return None, None
    return np.vstack(pts_all), np.concatenate(faces)


def shadow_texture(spts, sfaces, softness, strength, color, px=2000):
    """Union all shadow polygons into one soft, semi-transparent RGBA texture.

    Rasterizing merges overlapping shadows (so dense areas do not turn black) and a
    Gaussian blur softens the edges. Returns (rgba_image, (xmin, xmax, ymin, ymax)).
    """
    from rasterio.features import rasterize
    from rasterio.transform import from_bounds
    from scipy import ndimage
    polys, i = [], 0
    while i < len(sfaces):
        n = int(sfaces[i])
        ring = spts[sfaces[i + 1:i + 1 + n], :2]
        polys.append({"type": "Polygon", "coordinates": [np.vstack([ring, ring[:1]]).tolist()]})
        i += n + 1
    xmin, ymin = spts[:, :2].min(axis=0)
    xmax, ymax = spts[:, :2].max(axis=0)
    pad = 0.05 * max(xmax - xmin, ymax - ymin)
    xmin, xmax, ymin, ymax = xmin - pad, xmax + pad, ymin - pad, ymax + pad
    scale = px / max(xmax - xmin, ymax - ymin)
    w, h = max(int((xmax - xmin) * scale), 2), max(int((ymax - ymin) * scale), 2)
    mask = rasterize(((g, 1) for g in polys), out_shape=(h, w), fill=0, dtype="uint8",
                     transform=from_bounds(xmin, ymin, xmax, ymax, w, h)).astype("float32")
    if softness > 0:
        mask = ndimage.gaussian_filter(mask, softness * px / 1000.0)
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[..., :3] = (np.asarray(color) * 255).astype(np.uint8)
    rgba[..., 3] = (np.clip(mask, 0, 1) * strength * 255).astype(np.uint8)
    return rgba, (xmin, xmax, ymin, ymax)        # pv.Texture maps row 0 to the top (north)


def column_heights(values, hexdata, map_width, s):
    """Height per hexagon from the transformed value (same scale as the colours)."""
    d = to_display(values, hexdata["transform"])
    lo = float(hexdata["levels_display"][0])
    hi = float(np.nanmax(d))
    frac = np.clip((d - lo) / (hi - lo), 0, 1) if hi > lo else np.zeros_like(d)
    base = s["base_height_frac"] * map_width
    return base + frac * s["max_height_frac"] * map_width


def _camera_position(center, span, cam):
    az, el = np.deg2rad(cam["azimuth"]), np.deg2rad(cam["elevation"])
    d = span * 2.5
    return (center[0] - d * np.cos(el) * np.sin(az),
            center[1] - d * np.cos(el) * np.cos(az),
            d * np.sin(el))


def _screen_north(pl, span):
    """Angle (clockwise from up) at which map north appears in the rendered picture."""
    pts = []
    for p in ((0.0, 0.0, 0.0), (0.0, 0.1 * span, 0.0)):
        pl.renderer.SetWorldPoint(*p, 1.0)
        pl.renderer.WorldToDisplay()
        pts.append(pl.renderer.GetDisplayPoint()[:2])     # display y grows upwards
    dx, dy = pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]
    return float(np.degrees(np.arctan2(dx, dy)))


def _crop(img, bg_rgb, margin=0.04):
    """Trim the empty background around the rendered columns (shadows included)."""
    diff = np.abs(img[..., :3].astype(int) - np.array(bg_rgb)[None, None, :]).sum(axis=2)
    rows, cols = np.nonzero(diff > 12)
    if rows.size == 0:
        return img
    h, w = img.shape[:2]
    mr, mc = int(h * margin), int(w * margin)
    return img[max(rows.min() - mr, 0):min(rows.max() + mr, h),
               max(cols.min() - mc, 0):min(cols.max() + mc, w)]


def _feather(img, bg_rgb, frac=0.06):
    """Fade the picture's outer edge into the background, so no seam shows."""
    h, w = img.shape[:2]
    ry = np.minimum(np.arange(h), np.arange(h)[::-1]) / max(frac * h, 1)
    rx = np.minimum(np.arange(w), np.arange(w)[::-1]) / max(frac * w, 1)
    a = np.clip(np.minimum(ry[:, None], rx[None, :]), 0, 1)[..., None]
    a = a * a * (3 - 2 * a)                                  # smoothstep
    out = img.astype("float64") * a + np.asarray(bg_rgb, dtype="float64") * (1 - a)
    return out.round().astype(np.uint8)


def render_hexagons_3d(surface, area, cfg, hexdata, out_base, credits, note):
    import pyvista as pv                                     # optional dependency
    from matplotlib.colors import to_rgb

    s = settings(cfg)
    rcfg3 = {**cfg["render"], "background": s["background"], "title_color": s["title_color"],
             "fill_colormap": s["colormap"] or DEFAULTS["colormap"]}
    legend = legend_spec(hexdata["levels_display"], hexdata["levels_original"],
                         hexdata["title"], rcfg3)
    cmap = colormap(rcfg3)

    rows = hexdata["rows"]
    if s["low_cells"] == "flat" and hexdata.get("rows_low"):
        rows = hexdata["rows_low"] + rows                    # flat tiles first, columns on top
    values = np.array([r["value"] for r in rows])
    # normalized scene: centred, 10 units wide. Metre coordinates (UTM ~10^6 m, maps of
    # 20-700 km) are too large for the GPU shadow maps and leave dark artefacts.
    allpts = np.vstack([r["poly"] for r in rows])
    origin = (allpts.min(axis=0) + allpts.max(axis=0)) / 2
    unit = (allpts[:, 0].max() - allpts[:, 0].min()) / 10.0
    polys = [(np.asarray(r["poly"]) - origin) / unit for r in rows]

    allpts = (allpts - origin) / unit
    xmin, ymin = allpts.min(axis=0)
    xmax, ymax = allpts.max(axis=0)
    width = xmax - xmin
    heights = column_heights(values, hexdata, width, s)
    pts, faces, nf = prism_mesh(polys, heights, float(s["gap"]))
    mesh = pv.PolyData(pts, faces)
    rgb = cmap(legend["norm"](to_display(values, hexdata["transform"])))[:, :3]
    mesh.cell_data["rgb"] = (np.repeat(rgb, nf, axis=0) * 255).astype(np.uint8)

    pl = pv.Plotter(off_screen=True, window_size=list(s["window_px"]), lighting="none")
    pl.set_background(s["background"])
    pl.add_mesh(mesh, scalars="rgb", rgb=True, ambient=s["ambient"], diffuse=0.75,
                specular=0.05, smooth_shading=False, show_edges=False)
    center = (0.0, 0.0, 0.0)
    laz = np.deg2rad(cfg["tanaka"]["light_azimuth_deg"])
    lel = np.deg2rad(s["light_elevation"])
    light_dir = (np.cos(lel) * np.sin(laz), np.cos(lel) * np.cos(laz), np.sin(lel))
    ld = 3 * width
    pl.add_light(pv.Light(position=tuple(ld * np.array(light_dir)), focal_point=center,
                          intensity=0.95, light_type="scene light", positional=False))

    if s["shadows"]:
        # shadows lie on top of the lowest tiles, so they show on tiles and ground alike
        z_shadow = float(heights.min()) + 0.0004 * width
        spts, sfaces = shadow_mesh_parts(polys, heights, light_dir, z_shadow)
        if spts is not None:
            rgba, (sx0, sx1, sy0, sy1) = shadow_texture(
                spts, sfaces, float(s["shadow_softness"]), float(s["shadow_strength"]),
                to_rgb(s["shadow_color"]))
            sheet = pv.Plane(center=((sx0 + sx1) / 2, (sy0 + sy1) / 2, z_shadow),
                             direction=(0, 0, 1), i_size=sx1 - sx0, j_size=sy1 - sy0,
                             i_resolution=1, j_resolution=1)
            pl.add_mesh(sheet, texture=pv.Texture(rgba), lighting=False)

    pl.camera.focal_point = center
    pl.camera.position = _camera_position(center, max(width, ymax - ymin), s["camera"])
    pl.camera.up = (0, 0, 1)
    pl.reset_camera(bounds=mesh.bounds)
    pl.camera.zoom(float(s["camera"]["zoom"]))
    north_deg = _screen_north(pl, max(width, ymax - ymin))
    try:
        pl.enable_anti_aliasing("ssaa")
    except Exception:                                        # not every OpenGL offers it
        pass
    img = pl.screenshot(return_img=True)
    pl.close()
    bg = np.array([int(round(255 * c)) for c in to_rgb(s["background"])])
    img = _feather(_crop(img[..., :3], bg), bg)
    h, w = img.shape[:2]
    fig, ax, layout = map_frame((0, w, 0, h), rcfg3, True)
    ax.imshow(img, extent=(0, w, 0, h), interpolation="lanczos", zorder=1)
    ax.set_aspect("auto")
    view = (f"3-D view: height and colour show the same value"
            f"{' (' + hexdata['transform'] + ' scale)' if hexdata['transform'] != 'none' else ''}.")
    return finish_frame(fig, layout, area, rcfg3, credits,
                        f"{note} {hexdata['note']} {view}".strip(), legend, out_base,
                        north_deg=north_deg)
