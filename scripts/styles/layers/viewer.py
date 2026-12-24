"""One self-contained interactive HTML of the stack. No outside requests; strict content security policy."""
import base64, hashlib, html, io, json, re
from pathlib import Path
import cv2
import numpy as np
import yaml
from PIL import Image

from . import imagined, sources, terrain, towers

Q = 10000     # coordinates are written as integers: 1/10000 of the map width
TEMPLATE = Path(__file__).parent / "templates" / "viewer.html"
LANG = Path(__file__).parent / "lang"


def _flat(xy, tol):
    """Simplify a line and return [x, y, x, y, ...] as integers."""
    a = cv2.approxPolyDP((np.asarray(xy) * Q).astype(np.float32)[:, None], tol, False)[:, 0]
    return np.rint(a).astype(int).ravel().tolist()


def _webp(arr, px):
    im = Image.fromarray((arr * 255).astype(np.uint8))
    im.thumbnail((px, px), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "WEBP", quality=84)
    return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()


def _lines(items):
    return {"type": "lines", "groups": [{"color": c, "width": w, "paths": [_flat(s, 4) for s in segs]}
                                        for c, w, segs in items if segs]}


def _layer(root, lay, frame, image_px):
    kind, note = lay["kind"], lay.get("viewer_note", lay.get("note", ""))
    if kind == "image":
        d = {"type": "image", "src": _webp(sources.image(root, lay, frame), lay.get("viewer_px", image_px))}
    elif kind == "tanaka":
        d = {"type": "image", "src": _webp(terrain.image(root, lay, frame, 1400), lay.get("viewer_px", 1400))}
    elif kind == "water_from_image":
        d = {"type": "rings", "groups": [{"color": lay["color"], "width": 1,
                                          "paths": [_flat(r, 3) for r in sources.water(root, lay, frame)]}]}
    elif kind == "waterways":
        found = sources.waterways(root, lay, frame)
        d = _lines([(lay["types"][k]["color"], lay["types"][k]["width"], found[k]) for k in reversed(found)])
    elif kind == "lines":
        found = sources.lines(root, lay, frame)
        d = _lines([(lay["colors"][c], lay["widths"][c], found[c]) for c in sorted(found)])
    elif kind == "imagined":
        m = imagined.read(root, lay, frame)
        ints = lambda xy: np.rint(np.asarray(xy) * Q).astype(int).tolist()
        if m["parks"]:
            d = {"type": "rings", "groups": [{"color": lay["park_color"], "width": 1, "paths": [_flat(r, 3) for r in m["parks"]]}],
                 "trees": [[*ints((x, y)), round(s, 2)] for x, y, s in imagined.trees(m["parks"], frame, lay.get("trees", 0))],
                 "treeColors": [lay["tree_color"], lay["tree_edge"], lay["trunk_color"]]}
        else:
            d = {"type": "lines", "groups": [{"color": c, "width": 3.4, "dash": 1, "paths": [_flat(xy, 3)]} for _, c, xy in m["lines"]],
                 "styles": [{"color": "#ffffff", "filled": True, "label": "imagined"}],
                 "points": [[*ints(xy), 3.6, 0, n] for n, xy in m["stations"]],
                 "legend": [[c, n] for n, c, _ in m["lines"]]}
        note = note.replace("{stations}", str(len(m["stations"]))).replace("{lines}", str(len(m["lines"])))
    elif kind == "towers":
        found = towers.read(root, lay, frame)
        places = list(dict.fromkeys((t.name, t.count, t.value, t.color) for t in found))
        tallest = max((t.count for t in found), default=1)
        say = lambda n, c, v: f"{n} · " + (lay["say"].format(count=c, value=v) if c else lay["say_few"])
        d = {"type": "towers", "tall": lay["tower_height"], "step": lay["line_every"] / tallest,
             "places": [[say(n, c, v), col] for n, c, v, col in places],
             "legend": [[c["color"], c["label"]] for c in lay["classes"]] + [[lay["few_color"], lay["few_label"]]],
             "hex": [[places.index((t.name, t.count, t.value, t.color)), round(t.height, 4),
                      np.rint(t.corners * Q).astype(int).ravel().tolist(), [round(b, 4) for b in t.beside]] for t in found]}
    elif kind == "graded_points":
        pts, keys = sources.graded_points(root, lay, frame), list(lay["types"])
        big = max((p[1] for p in pts), default=1) or 1
        lo, hi = lay["size_range"]
        d = {"type": "dots", "styles": [{**{k: lay["types"][t][k] for k in ("color", "filled")}, "label": lay["types"][t]["label"]} for t in keys],
             "points": [[*np.rint(p[2] * Q).astype(int).tolist(), round(((lo + (hi - lo) * p[1] / big) ** .5) * .72, 2),
                         keys.index(p[0]), p[3]] for p in pts]}
        note = note.replace("{count}", str(len(pts)))
    else:
        named, keys = sources.named_points(root, lay, frame), list(lay["groups"])
        d = {"type": "pins", "styles": [{"color": lay["groups"][k]["color"], "label": lay["groups"][k]["one"]} for k in keys],
             "points": [[*np.rint(xy * Q).astype(int).tolist(), 0, keys.index(g), name] for g, name, xy in named]}
        note = note.replace("{counts}", " · ".join(f"{sum(n[0] == k for n in named)} {lay['groups'][k]['label']}" for k in keys))
    return {"name": lay["name"], "note": note, **d}


def _texts(code):
    path = LANG / f"{code}.yaml"
    if not path.exists():
        raise SystemExit(f"No texts for language '{code}': {path} not found")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _cite(c, version, t):
    text = f"{c['author']} ({c['year']}). {c['title']} ({t['cite_version']} {version}) [{t['cite_kind']}]."
    return text + (f" https://doi.org/{c['doi']}" if c.get("doi") else "")


def write(out, cfg, root, frame, version):
    v, ps = cfg["viewer"], cfg["poster"]
    code = cfg.get("language", "en")
    t = _texts(code)
    logo = v.get("logo") and root / v["logo"]
    data = {"title": ps["title"], "subtitle": ps["subtitle"], "bbox": cfg["area"]["bbox"], "height": round(frame.height, 6),
            "scale": Q, "gap": v.get("start_gap"), "author": v["signature"], "note": v.get("note", ""), "cite": _cite(v["cite"], version, t), "t": t,
            "credits": " · ".join(dict.fromkeys(l["source"]["credit"] for l in cfg["layers"])),
            "logo": "data:image/png;base64," + base64.b64encode(logo.read_bytes()).decode() if logo and logo.exists() else "",
            "layers": [_layer(root, l, frame, v.get("image_px", 1100)) for l in cfg["layers"]],
            "landmarks": [[n, *np.rint(xy * Q).astype(int).tolist()] for n, xy in sources.landmarks(root, cfg["landmarks"], frame)]}
    page = TEMPLATE.read_text(encoding="utf-8")
    page = re.sub(r"\{\{(\w+)\}\}", lambda m: html.escape(code if m[1] == "lang" else t[m[1]]), page)
    digest = lambda s: "'sha256-" + base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() + "'"
    style = re.search(r"<style>(.*?)</style>", page, re.S).group(1)
    script = re.search(r"<script>(.*?)</script>", page, re.S).group(1)
    csp = ("<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; img-src data:; "
           f"style-src {digest(style)}; script-src {digest(script)}; base-uri 'none'; form-action 'none'\">")
    safe = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    page = page.replace("<!--CSP-->", csp).replace("/*TITLE*/", html.escape(ps["title"])).replace("/*DATA*/", safe)
    out.write_text(page, encoding="utf-8")
