"""Hexagon towers: height = a count, colour = a value. Reads the hexagons an INPLOT 3D hexagon run exports."""
from dataclasses import dataclass

import numpy as np


@dataclass
class Tower:
    name: str
    count: int            # 0 when there are too few to show
    value: float | None
    height: float         # 0..1, share of the tallest
    color: str
    corners: np.ndarray   # 6 x 2, unit square
    beside: list          # height of the neighbour across each edge (0 = nothing there)

    @property
    def center(self):
        return self.corners.mean(0)


def _color(lay, count, value):
    if count < lay["min_count"] or value is None or np.isnan(value):
        return lay["few_color"]
    for c in lay["classes"]:
        if value < c["below"]:
            return c["color"]
    return lay["classes"][-1]["color"]


def read(root, lay, frame):
    import geopandas as gpd
    path = root / lay["file"]
    if not path.exists():
        raise SystemExit(f"Layer '{lay['name']}': {path} not found")
    f = lay["fields"]
    g = gpd.read_file(path, layer=lay["layer"]).to_crs(4326)
    g = g[g[f["count"]] > 0]
    top = float(g[f["count"]].max())
    out, edges = [], {}
    for _, r in g.iterrows():
        xy = frame.to_unit(np.asarray(r.geometry.exterior.coords)[:6, :2])
        c = xy.mean(0)
        if not (0 <= c[0] <= 1 and 0 <= c[1] <= frame.height):
            continue
        n, v = int(r[f["count"]]), r[f["value"]]
        few = n < lay["min_count"]                       # small groups: no count, no value, one low height
        t = Tower(str(r[f["name"]] or ""), 0 if few else n, None if few or np.isnan(v) else float(v),
                  lay["min_count"] / 2 / top if few else n / top, _color(lay, n, v), xy, [0.0] * 6)
        out.append(t)
        for i in range(6):
            m = (xy[i] + xy[(i + 1) % 6]) / 2
            edges.setdefault(tuple(np.rint(m * 2500).astype(int)), []).append((t, i))
    for pair in edges.values():
        if len(pair) == 2:
            (a, i), (b, j) = pair
            a.beside[i], b.beside[j] = b.height, a.height
    return out


def draw(ax, lay, towers, tr, z, step_of):
    """Back to front, on the poster's tilted plane. step_of = height of one gridline step."""
    from matplotlib.collections import PolyCollection
    from matplotlib.colors import to_rgb
    polys, colors, tall = [], [], lay["tower_height"]
    for t in sorted(towers, key=lambda t: -t.center[1]):
        base, col = tr.transform(t.corners), np.array(to_rgb(t.color))
        up = lambda h: np.array([0, h * tall])
        for i in range(6):
            a, b = base[i], base[(i + 1) % 6]
            low = t.beside[i]
            if (a[1] + b[1]) / 2 >= base[:, 1].mean() - 1e-9 or low >= t.height:
                continue
            shade = 0.86 if (a[0] + b[0]) / 2 < base[:, 0].mean() else 0.72
            marks = [low, *[k for k in np.arange(step_of, t.height, step_of) if k > low], t.height]
            for k, (p, q) in enumerate(zip(marks[:-1], marks[1:])):
                polys.append([a + up(p), b + up(p), b + up(q), a + up(q)])
                colors.append(col * shade * (1 if k % 2 == 0 else 0.93))
        polys.append(base + up(t.height))
        colors.append(col)
    ax.add_collection(PolyCollection(polys, facecolors=colors, edgecolors=[c * 0.88 for c in colors],
                                     linewidths=0.2, zorder=z + 0.7), autolim=False)
