"""Stacked-layers poster and interactive.

python run_layers.py --config config/layers.yaml            make the map
python run_layers.py --config config/layers.yaml --check    only check that every input file is there
"""
import argparse, sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "scripts"))
try:
    from styles.layers import __version__, config, inputs, provenance, render, viewer
    from styles.layers.plane import Frame, Stack
except ImportError as e:
    raise SystemExit(f"A Python package is missing or broken: {e}\nPython in use: {sys.executable}\n"
                     "Use the project's own environment: see 'Set up' in docs/layers.md")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=str(ROOT / "config/layers.yaml"))
    ap.add_argument("--check", action="store_true", help="only check the input files")
    a = ap.parse_args()
    cfg = config.load(a.config)
    print("Input files:")
    missing = inputs.check(cfg, ROOT)
    if missing:
        raise SystemExit(f"{missing} missing. Nothing was drawn. See 'If something goes wrong' in docs/layers.md")
    if a.check:
        return
    config.drop_missing_terrain(cfg, ROOT)
    print("Drawing (a minute or two) ...", flush=True)
    frame = Frame(cfg["area"]["bbox"])
    fig, font = render.poster(cfg, ROOT, frame, Stack(**cfg["stack"]))
    out = ROOT / "output" / f"layers_{cfg['area']['id']}_{datetime.now():%Y%m%dT%H%M%S}"
    out.mkdir(parents=True)
    for ext in cfg["poster"]["formats"]:
        fig.savefig(out / f"layers_{cfg['area']['id']}.{ext}", dpi=cfg["poster"]["dpi"], facecolor=fig.get_facecolor())
    if cfg.get("viewer", {}).get("make"):
        viewer.write(out / "index.html", cfg, ROOT, frame, __version__)
    provenance.write(out / "provenance.json", cfg, a.config, __version__, font)
    print("Saved in", out)


if __name__ == "__main__":
    main()
