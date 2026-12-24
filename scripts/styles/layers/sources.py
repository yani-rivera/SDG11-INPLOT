"""Read each kind of layer. Everything comes back in the unit square of the frame."""
import csv, glob, json
from pathlib import Path
import cv2
import numpy as np
from PIL import Image
from matplotlib.colors import to_rgb


def _files(root, patterns):
    found = [f for p in patterns for f in sorted(glob.glob(str(root / p)))]
    if not found:
        raise SystemExit(f"No files found for {patterns}. Is that repo next to this project?")
    return [Path(f) for f in found]


def read_mosaic(root, manifest, frame, px):
    """Crop a tiled, georeferenced image to the frame."""
    man = root / manifest
    tiles = json.loads(man.read_text(encoding="utf-8"))["tiles"]
    h = round(px * frame.height)
    out = Image.new("RGB", (px, h))
    for t in tiles:
        (w, n), (e, _), (_, s), _ = t["coordinates"]
        a, c = max(frame.w, w), min(frame.e, e)
        b, d = min(frame.n, n), max(frame.s, s)
        if a >= c or d >= b:
            continue
        im = Image.open(man.parent / t["file"]).convert("RGB")
        sx, sy = im.width / (e - w), im.height / (n - s)
        x = [round((v - frame.w) / (frame.e - frame.w) * px) for v in (a, c)]
        y = [round((frame.n - v) / (frame.n - frame.s) * h) for v in (b, d)]
        out.paste(im.resize((x[1] - x[0], y[1] - y[0]), Image.LANCZOS,
                            box=((a - w) * sx, (n - b) * sy, (c - w) * sx, (n - d) * sy)), (x[0], y[0]))
    return np.asarray(out)


def image(root, lay, frame, px=1800):
    im = read_mosaic(root, lay["manifest"], frame, px).astype(np.float32) / 255
    k = lay.get("contrast", 1.0)
    im = np.clip((im - im.mean()) * k + im.mean(), 0, 1)
    return im * np.array(to_rgb(lay.get("tint", "white")), np.float32)


def _join(mask, reach):
    """Link pieces of river closer than `reach` pixels (cut by bridges, streets and labels)."""
    if not reach:
        return mask
    count, lab = cv2.connectedComponents(mask)
    rims = []
    for i in range(1, count):
        c, _ = cv2.findContours((lab == i).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        rims.append(np.vstack(c)[:, 0, :].astype(float))
    pairs = []
    for i in range(len(rims)):
        for j in range(i + 1, len(rims)):
            d = np.hypot(*(rims[i][:, None] - rims[j][None]).transpose(2, 0, 1))
            a, b = np.unravel_index(d.argmin(), d.shape)
            if d[a, b] <= reach:
                pairs.append((d[a, b], i, j, rims[i][a], rims[j][b]))
    group = list(range(len(rims)))
    for _, i, j, a, b in sorted(pairs, key=lambda t: t[0]):    # shortest links first, never closing a loop
        if group[i] != group[j]:
            old, new = group[j], group[i]
            group = [new if g == old else g for g in group]
            cv2.line(mask, tuple(map(int, a)), tuple(map(int, b)), 1, 7, cv2.LINE_8)
    return mask


def water(root, lay, frame, px=1600):
    """Trace water polygons (rings, holes included) from the blue of a rendered map."""
    im = read_mosaic(root, lay["manifest"], frame, px).astype(int)
    r, g, b = im[..., 0], im[..., 1], im[..., 2]
    mask = ((b - r > lay["min_blue_minus_red"]) & (b > 170) & (b >= g)).astype(np.uint8)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (lay["close_px"],) * 2)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k)
    count, lab, stats, _ = cv2.connectedComponentsWithStats(mask)
    for i in range(1, count):
        long_side = max(stats[i, 2], stats[i, 3])
        if stats[i, 4] < lay["min_area_px"] or long_side < 34:   # icons are small and compact
            mask[lab == i] = 0
    mask = _join(mask, lay.get("join_px", 0))
    soft = cv2.GaussianBlur(mask * 255, (0, 0), 2.0)
    rings, _ = cv2.findContours((soft > 110).astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    h = mask.shape[0]
    return [np.column_stack([c[:, 0, 0] / px, (h - c[:, 0, 1]) / px]) for c in rings if len(c) > 12]


def lines(root, lay, frame):
    """{class: [polyline, ...]}"""
    seen, out = set(), {}
    for f in _files(root, lay["files"]):
        for ft in json.loads(f.read_text(encoding="utf-8"))["features"]:
            p, g = ft["properties"], ft["geometry"]
            if p[lay["id_field"]] in seen:
                continue
            seen.add(p[lay["id_field"]])
            parts = [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]
            for part in parts:
                xy = frame.to_unit([c[:2] for c in part])
                if xy[:, 0].max() < 0 or xy[:, 0].min() > 1 or xy[:, 1].max() < 0 or xy[:, 1].min() > frame.height:
                    continue
                out.setdefault(int(p[lay["class_field"]]), []).append(xy)
    return out


def _features(path):
    """GeoJSON, or GeoJSON text sequence (one feature per line), read line by line."""
    if path.suffix == ".geojson" or path.suffix == ".json":
        yield from json.loads(path.read_text(encoding="utf-8"))["features"]
        return
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip("\x1e \r\n")
            if line:
                yield json.loads(line)


def waterways(root, lay, frame):
    """{type: [polyline, ...]} for the waterway types listed in the config."""
    out = {k: [] for k in lay["types"]}
    for f in _files(root, lay["files"]):
        for ft in _features(f):
            g, kind = ft.get("geometry") or {}, (ft.get("properties") or {}).get(lay["type_field"])
            if kind not in out or g.get("type") not in ("LineString", "MultiLineString"):
                continue
            for part in [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]:
                xy = frame.to_unit([c[:2] for c in part])
                if xy[:, 0].max() < 0 or xy[:, 0].min() > 1 or xy[:, 1].max() < 0 or xy[:, 1].min() > frame.height:
                    continue
                out[kind].append(xy)
    if not any(out.values()):
        raise SystemExit(f"Layer '{lay['name']}': no waterways of types {list(out)} inside the area")
    return out


def named_points(root, lay, frame):
    """[(group, name, xy), ...] inside the frame."""
    out = []
    for f in _files(root, lay["files"]):
        for lon, lat, group, name, *_ in json.loads(f.read_text(encoding="utf-8")):
            if group in lay["groups"] and frame.w < lon < frame.e and frame.s < lat < frame.n:
                out.append((group, str(name), frame.to_unit([(lon, lat)])[0]))
    return out


def points(root, lay, frame):
    """{group: Nx2 array}"""
    out = {k: [xy for g, _, xy in named_points(root, lay, frame) if g == k] for k in lay["groups"]}
    return {k: np.array(v) if v else np.empty((0, 2)) for k, v in out.items()}


def _rename(name, pairs):
    """Change words inside names that come with the data (for translations)."""
    for old, new in (pairs or {}).items():
        name = name.replace(old, new)
    return name


def graded_points(root, lay, frame):
    """[(type, value, xy, name), ...] inside the frame, smallest value first."""
    out = []
    for f in _files(root, lay["files"]):
        for ft in _features(f):
            lon, lat = ft["geometry"]["coordinates"][:2]
            kind = ft["properties"][lay["type_field"]]
            if kind in lay["types"] and frame.w < lon < frame.e and frame.s < lat < frame.n:
                out.append((kind, float(ft["properties"][lay["size_field"]]), frame.to_unit([(lon, lat)])[0],
                            _rename(str(ft["properties"].get(lay.get("name_field", "name")) or ""), lay.get("name_replace"))))
    return sorted(out, key=lambda t: t[1])


def landmarks(root, path, frame):
    with open(root / path, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    return [(r["name"], frame.to_unit([(float(r["lon"]), float(r["lat"]))])[0]) for r in rows]
