"""Things that do not exist yet: lines, stations, parks and trees from GeoJSON files anyone can edit in QGIS."""
import json

import numpy as np


def read(root, lay, frame):
    """{'lines': [(name, colour, xy)], 'stations': [(name, xy)], 'parks': [ring, ...]}"""
    path = root / lay["file"]
    if not path.exists():
        raise SystemExit(f"Layer '{lay['name']}': {path} not found")
    out = {"lines": [], "stations": [], "parks": []}
    for ft in json.loads(path.read_text(encoding="utf-8"))["features"]:
        p, g = ft["properties"], ft["geometry"]
        if g["type"] == "LineString":
            out["lines"].append((p["name"], p["color"], frame.to_unit(g["coordinates"])))
        elif g["type"] == "Point":
            xy = frame.to_unit([g["coordinates"]])[0]
            if 0 <= xy[0] <= 1 and 0 <= xy[1] <= frame.height:
                out["stations"].append((p["name"], xy))
        elif g["type"] in ("Polygon", "MultiPolygon"):
            for poly in [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]:
                out["parks"] += [frame.to_unit(r) for r in poly]
    return out


def trees(parks, frame, count, seed=7):
    """Scatter symbolic trees inside the parks (same places every run)."""
    import cv2
    px = 1600
    mask = np.zeros((round(px * frame.height), px), np.uint8)
    cv2.fillPoly(mask, [np.rint(r * px).astype(np.int32) for r in parks], 1)      # even-odd: holes stay empty
    ys, xs = np.nonzero(mask)
    rng, chosen = np.random.default_rng(seed), []
    taken = np.zeros_like(mask)
    for i in rng.permutation(len(xs)):
        if not taken[ys[i], xs[i]]:
            cv2.circle(taken, (int(xs[i]), int(ys[i])), 9, 1, -1)                 # keep them apart
            chosen.append((xs[i] / px, ys[i] / px, rng.uniform(.75, 1.25)))
            if len(chosen) == count:
                break
    return chosen
