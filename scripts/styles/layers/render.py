"""Draw the stack."""
import textwrap

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager
from matplotlib.collections import LineCollection
from matplotlib.patches import PathPatch, Polygon
from matplotlib.path import Path as MPath

from . import imagined, sources, terrain, towers


ps_dark = "#13212b"


def pick_font(names):
    have = {f.name for f in font_manager.fontManager.ttflist}
    return next((n for n in names if n in have), "DejaVu Sans")


def _plate(ax, frame, tr, z, face, edge, alpha, glass=False):
    h = frame.height
    corners = np.array([(0, 0), (1, 0), (1, h), (0, h)])
    ax.add_patch(Polygon(tr.transform(corners) - (0, 0.012), fc="#000000", alpha=0.05 if glass else 0.28, lw=0, zorder=z))
    ax.add_patch(Polygon(tr.transform(corners), fc=face, alpha=alpha, lw=0, zorder=z + 0.01))
    ax.add_patch(Polygon(tr.transform(corners), fc="none", ec=edge, lw=0.7, alpha=0.6, zorder=z + 0.6))
    return Polygon(tr.transform(corners), transform=ax.transData)


def _draw_layer(ax, root, lay, frame, tr, z, clip):
    """Draw one layer on its plane; returns its note text."""
    note = lay.get("note", "")
    if lay["kind"] in ("image", "tanaka"):
        picture = (terrain if lay["kind"] == "tanaka" else sources).image(root, lay, frame)
        im = ax.imshow(picture, extent=(0, 1, 0, frame.height),
                       transform=tr + ax.transData, interpolation="bilinear", zorder=z + 0.1)
        im.set_clip_path(clip)
    elif lay["kind"] == "water_from_image":
        rings = sources.water(root, lay, frame)
        verts, codes = [], []
        for r in rings:
            verts += [*tr.transform(r), tr.transform(r[:1])[0]]
            codes += [MPath.MOVETO] + [MPath.LINETO] * (len(r) - 1) + [MPath.CLOSEPOLY]
        p = PathPatch(MPath(verts, codes), fc=lay["color"], ec=lay["color"], lw=0.5, zorder=z + 0.1)
        ax.add_patch(p)
        p.set_clip_path(clip)
    elif lay["kind"] == "waterways":
        for n, (kind, segs) in enumerate(reversed(sources.waterways(root, lay, frame).items())):
            st = lay["types"][kind]
            c = LineCollection([tr.transform(s) for s in segs], colors=st["color"], linewidths=st["width"],
                               capstyle="round", joinstyle="round", zorder=z + 0.1 + n * 0.01)
            ax.add_collection(c, autolim=False)
            c.set_clip_path(clip)
    elif lay["kind"] == "lines":
        for cl, segs in sorted(sources.lines(root, lay, frame).items()):
            c = LineCollection([tr.transform(s) for s in segs], colors=lay["colors"][cl],
                               linewidths=lay["widths"][cl], capstyle="round", zorder=z + 0.1 + cl * 0.01)
            ax.add_collection(c, autolim=False)
            c.set_clip_path(clip)
    elif lay["kind"] == "graded_points":
        pts = sources.graded_points(root, lay, frame)
        lo, hi = lay["size_range"]
        biggest = max((p[1] for p in pts), default=1) or 1
        for n, (kind, v, xy, _) in enumerate(pts):
            st = lay["types"][kind]
            ax.scatter(*tr.transform(xy), s=lo + (hi - lo) * v / biggest, lw=st.get("line_width", 0.6),
                       fc=st["color"] if st["filled"] else "none", ec=st["edge"], zorder=z + 0.1 + n * 1e-4)
        note = note.replace("{count}", str(len(pts)))
    elif lay["kind"] == "imagined":
        d = imagined.read(root, lay, frame)
        if d["parks"]:
            verts, codes = [], []
            for r in d["parks"]:
                verts += [*tr.transform(r)]
                codes += [MPath.MOVETO] + [MPath.LINETO] * (len(r) - 2) + [MPath.CLOSEPOLY]
            p = PathPatch(MPath(verts, codes), fc=lay["park_color"], lw=0, zorder=z + 0.1)
            ax.add_patch(p)
            p.set_clip_path(clip)
        for x, y, s in sorted(imagined.trees(d["parks"], frame, lay.get("trees", 0)), key=lambda t: -t[1]):
            foot = tr.transform([(x, y)])[0]
            ax.plot([foot[0]] * 2, [foot[1], foot[1] + .012 * s], color=lay["trunk_color"], lw=0.8, zorder=z + 0.7)
            ax.scatter(foot[0], foot[1] + .016 * s, s=26 * s, c=lay["tree_color"], ec=lay["tree_edge"], lw=0.4, zorder=z + 0.71 - y * .001)
        for _, color, xy in d["lines"]:
            line, = ax.plot(*tr.transform(xy).T, color=color, lw=3.2, ls=(0, (3, 1.2)), zorder=z + 0.2)
            line.set_clip_path(clip)
        if d["stations"]:
            ax.scatter(*tr.transform([xy for _, xy in d["stations"]]).T, s=30, c="#fff", ec=ps_dark, lw=1.2, zorder=z + 0.3)
        note = note.replace("{stations}", str(len(d["stations"]))).replace("{lines}", str(len(d["lines"])))
    elif lay["kind"] == "towers":
        found = towers.read(root, lay, frame)
        tallest = max((t.count for t in found), default=1)
        towers.draw(ax, lay, found, tr, z, lay["line_every"] / tallest)
    elif lay["kind"] == "points":
        pts = sources.points(root, lay, frame)
        up = np.array([0, lay["pin_height"]])
        for g, xy in pts.items():
            foot, col = tr.transform(xy), lay["groups"][g]["color"]
            ax.add_collection(LineCollection([(f, f + up) for f in foot], colors=col, linewidths=0.7,
                                             alpha=0.75, zorder=z + 0.7), autolim=False)
            ax.scatter(*(foot + up).T, s=30, c=col, ec="#13212b", lw=0.5, zorder=z + 0.75)
        note = note.replace("{counts}", " · ".join(f"{len(xy)} {lay['groups'][g]['label']}" for g, xy in pts.items()))
    return note


def _price_key(ax, lay, x, y, ps):
    """Row of colour squares, lowest to highest class."""
    first, last = lay["key_ends"]
    label = ax.text(x + 0.012, y, first, color=ps["muted"], fontsize=10, va="center")
    label.figure.canvas.draw()
    x = ax.transData.inverted().transform(label.get_window_extent().get_points())[1][0] + 0.012
    for i, c in enumerate(lay["classes"]):
        ax.add_patch(Polygon([(x + i * .026, y - .011), (x + i * .026 + .023, y - .011), (x + i * .026 + .023, y + .011),
                              (x + i * .026, y + .011)], fc=c["color"], lw=0))
    ax.text(x + len(lay["classes"]) * .026 + .01, y, last, color=ps["muted"], fontsize=10, va="center")


def poster(cfg, root, frame, stack):
    ps, layers = cfg["poster"], [l for l in cfg["layers"] if l.get("poster", True)]
    font = pick_font(ps["fonts"])
    plt.rcParams.update({"font.family": font, "pdf.fonttype": 42, "svg.fonttype": "none"})
    W, H = ps["size_in"]
    fig = plt.figure(figsize=(W, H), facecolor=ps["background"])
    ax = fig.add_axes([0, 0, 1, 1])
    ax.axis("off")
    width = 1.72
    left = -0.10
    tall = width * H / W
    ax.set_aspect("equal")
    ax.set_xlim(left, left + width)
    ax.set_ylim(-0.17, -0.17 + tall)

    for i, lay in enumerate(layers):
        tr, z = stack.transform(i), i * 10
        is_image = lay["kind"] in ("image", "tanaka")
        glass = i > 0 and layers[i - 1]["kind"] == "towers"           # a clear plane, so the towers show through
        clip = _plate(ax, frame, tr, z, ps["plate"], ps["muted"], 1 if is_image else 0.2 if glass else 0.82, glass)
        note = _draw_layer(ax, root, lay, frame, tr, z, clip)
        x, y = 1.105, i * stack.gap
        ax.plot([1.0, x - 0.012], [y, y], color=ps["muted"], lw=0.7, zorder=z)
        if lay["kind"] == "towers":
            _price_key(ax, lay, x, y + 0.092, ps)
        ax.text(x, y + 0.034, lay["name"], color=ps["text"], fontsize=17, weight="bold", va="bottom")
        ax.text(x, y + 0.006, note, color=ps["muted"], fontsize=11.5, va="bottom")

    marks = sources.landmarks(root, cfg["landmarks"], frame)
    top = len(layers) - 1
    for name, xy in marks:
        p = np.vstack([stack.project(xy, i)[0] for i in range(top + 1)])
        head = p[-1] + (0, ps["label_height"])
        for i in range(top + 1):                      # each piece hides behind the plane above it
            end = p[i + 1] if i < top else head
            ax.plot(*np.array([p[i], end]).T, color=ps["thread"], lw=0.9, alpha=0.8, zorder=i * 10 + 0.8)
            ax.scatter(*p[i], s=26, fc=ps["background"], ec=ps["thread"], lw=1.2, zorder=i * 10 + 0.85)
        ax.text(head[0], head[1] + 0.008, name, color=ps["thread"], fontsize=11, ha="center",
                va="bottom", zorder=100)

    fig.text(0.058, 0.966, ps["title"], color=ps["text"], fontsize=37, weight="bold", va="top")
    fig.text(0.058, 0.926, ps["subtitle"], color=ps["muted"], fontsize=17, va="top")
    credits = " · ".join(dict.fromkeys(l["source"]["credit"] for l in layers))
    fig.text(0.058, 0.014, textwrap.fill(credits, 142), color=ps["muted"], fontsize=8, va="bottom", linespacing=1.4)
    fig.text(0.942, 0.014, ps["author"], color=ps["text"], fontsize=12, ha="right", va="bottom")
    return fig, font
