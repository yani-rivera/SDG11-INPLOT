"""Draw the maps: Tanaka contours over a filled surface, and the shared map frame
(title, subtitle, legend, method note, credits) used by every output."""

import textwrap

import matplotlib
matplotlib.use("Agg")  # headless, works on any OS
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.collections import LineCollection
from matplotlib.colors import LinearSegmentedColormap, BoundaryNorm
from matplotlib.cm import ScalarMappable

from .shadows import add_line_shadow, draw_terraces


def _extent(arr, transform):
    h, w = arr.shape
    left, top = transform.c, transform.f
    return left, left + w * transform.a, top + h * transform.e, top


def colormap(rcfg):
    return LinearSegmentedColormap.from_list("fill", rcfg["fill_colormap"])


def format_value(v):
    """Short legend labels: 1,250 / 38 / 2.5 / 0.04."""
    a = abs(v)
    if a >= 1000:
        return f"{v:,.0f}"
    if a >= 10:
        return f"{v:.0f}"
    if a >= 1:
        return f"{v:.1f}"
    return f"{v:.2g}"


def map_frame(extent, rcfg, has_legend):
    """Figure + map axes sized to the map's aspect. Returns (fig, ax, layout).
    has_legend: True when a legend or a method note needs the taller footer."""
    left, right, bottom, top = extent
    aspect = (top - bottom) / (right - left)
    fig_w = rcfg["figure_width_in"]
    header = 1.3
    footer = 1.25 if has_legend else 0.8        # inches for legend, note and credits
    fig_h = fig_w * aspect + header + footer
    fig = plt.figure(figsize=(fig_w, fig_h), facecolor=rcfg["background"])
    ax = fig.add_axes([0, footer / fig_h, 1, fig_w * aspect / fig_h])
    ax.set_axis_off()
    ax.set_xlim(left, right)
    ax.set_ylim(bottom, top)
    return fig, ax, {"fig_h": fig_h, "footer": footer, "map_ax": ax}


def draw_north_arrow(fig, layout, color, angle_deg=0.0, size_in=0.7):
    """A small north arrow in the top-right corner of the map.

    angle_deg: where north points on the page, clockwise from straight up (0 on the flat
    maps: UTM grid north; on the 3-D map it is computed from the camera).
    """
    pos = layout["map_ax"].get_position()
    fw, fh = fig.get_size_inches()
    w, h = size_in / fw, size_in / fh
    ax = fig.add_axes([pos.x1 - w - 0.12 / fw, pos.y1 - h - 0.12 / fh, w, h])
    ax.set_xlim(-1, 1)
    ax.set_ylim(-1, 1)
    ax.set_aspect("equal")
    ax.set_axis_off()
    a = np.deg2rad(angle_deg)
    rot = np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])   # clockwise
    left_half = np.array([[0, 0.62], [-0.26, -0.5], [0, -0.28]]) @ rot.T
    right_half = np.array([[0, 0.62], [0.26, -0.5], [0, -0.28]]) @ rot.T
    ax.add_patch(plt.Polygon(left_half, closed=True, facecolor=color, edgecolor=color,
                             linewidth=0.8))
    ax.add_patch(plt.Polygon(right_half, closed=True, facecolor="none", edgecolor=color,
                             linewidth=0.8))
    nx, ny = np.array([0, 0.9]) @ rot.T
    ax.text(nx, ny, "N", ha="center", va="center", color=color, fontsize=8,
            fontweight="bold", rotation=-angle_deg)


def finish_frame(fig, layout, area, rcfg, credits, note=None, legend=None, out_base=None,
                 north_deg=0.0):
    """Title, subtitle, north arrow, optional legend + method note, credits; save."""
    fig_h, tc = layout["fig_h"], rcfg["title_color"]
    if rcfg.get("north_arrow", True):
        draw_north_arrow(fig, layout, tc, north_deg)
    fig.text(0.5, 1 - 0.55 / fig_h, area["title"], ha="center", va="center",
             color=tc, fontsize=30, fontweight="bold", fontfamily="DejaVu Sans")
    fig.text(0.5, 1 - 1.0 / fig_h, area["subtitle"], ha="center", va="center",
             color=tc, fontsize=12, alpha=0.85)

    if legend is not None:
        # horizontal colour bar, ticks in the surface's own units
        cax = fig.add_axes([0.62, 0.78 / fig_h, 0.34, 0.11 / fig_h])
        sm = ScalarMappable(norm=legend["norm"], cmap=legend["cmap"])
        cb = fig.colorbar(sm, cax=cax, orientation="horizontal",
                          ticks=legend["ticks_display"], extend="neither")
        cb.ax.set_xticklabels([format_value(v) for v in legend["ticks_original"]])
        cb.ax.tick_params(colors=tc, labelsize=7, length=2)
        cb.outline.set_edgecolor(tc)
        cb.outline.set_linewidth(0.4)
        fig.text(0.62, 1.02 / fig_h, legend["title"], ha="left", va="bottom",
                 color=tc, fontsize=8.5)
    if note:
        width = 95 if legend is not None else 140
        fig.text(0.02, 0.85 / fig_h, "\n".join(textwrap.wrap(note, width)), ha="left",
                 va="center", color=tc, fontsize=7, alpha=0.9)

    credits = "\n".join(textwrap.wrap(" ".join((credits or "").split()), 140))
    fig.text(0.02, 0.4 / fig_h, credits, ha="left", va="center", color=tc,
             fontsize=6.5, alpha=0.75)

    written = []
    for fmt in rcfg["formats"]:
        path = f"{out_base}.{fmt}"
        fig.savefig(path, dpi=rcfg["dpi"], facecolor=fig.get_facecolor())
        written.append(path)
    plt.close(fig)
    return written


def legend_spec(levels_display, levels_original, title, rcfg, max_ticks=6):
    """Colour bar description shared by the Tanaka and hexagon maps."""
    cmap = colormap(rcfg)
    norm = BoundaryNorm(levels_display, cmap.N, extend="both")
    idx = np.unique(np.linspace(0, len(levels_display) - 1, max_ticks).round().astype(int))
    return {"cmap": cmap, "norm": norm, "title": title,
            "ticks_display": np.asarray(levels_display)[idx],
            "ticks_original": np.asarray(levels_original)[idx]}


def render_map(arr, transform, segs_map, colors, widths, facing, levels, area, rcfg,
               scfg, azimuth_deg, out_base, credits, note=None, legend=None):
    """Tanaka map: fill + illuminated contours, in the shared frame."""
    extent = _extent(arr, transform)
    left, right, bottom, top = extent
    fig, ax, layout = map_frame(extent, rcfg, legend is not None or bool(note))

    cmap = colormap(rcfg)
    norm = BoundaryNorm(levels, cmap.N, extend="both")
    mode = (scfg or {}).get("mode", "none")

    if mode == "terrace":
        # base colour under the lowest level (only where there is data), then the layers
        base = np.where(np.isfinite(arr), 0.0, np.nan)
        ax.imshow(base, extent=extent, cmap=LinearSegmentedColormap.from_list(
                  "base", [cmap(0.0), cmap(0.0)]), interpolation="nearest",
                  origin="upper", zorder=0.5)
        draw_terraces(ax, arr, transform, levels, cmap, norm, azimuth_deg, scfg)
    else:
        ax.imshow(arr, extent=extent, cmap=cmap, norm=norm,
                  alpha=rcfg["fill_alpha"], interpolation="nearest", origin="upper",
                  zorder=1)

    if mode == "lines":
        add_line_shadow(ax, segs_map, widths, azimuth_deg, scfg)

    # draw dark lines first, light lines on top
    order = np.argsort(facing > 0, kind="stable")
    lc = LineCollection(segs_map[order], colors=colors[order], linewidths=widths[order],
                        capstyle="round", joinstyle="round", zorder=3)
    ax.add_collection(lc)
    ax.set_xlim(left, right)
    ax.set_ylim(bottom, top)
    ax.set_aspect("auto")   # figure already has the map's aspect; fill the frame edge to edge

    return finish_frame(fig, layout, area, rcfg, credits, note, legend, out_base)
