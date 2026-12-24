"""Record provenance for every run: script version, config, sources, packages."""

import csv
import hashlib
import json
import platform
import subprocess
from datetime import datetime, timezone
from importlib.metadata import version, PackageNotFoundError
from pathlib import Path

from . import __version__

PACKAGES = ["numpy", "scipy", "rasterio", "matplotlib", "contourpy", "PyYAML",
            "h3", "pyogrio", "shapely", "pyvista", "vtk"]   # optional: None if not installed

RUN_LOG_FIELDS = ["run_id", "timestamp_utc", "script_version", "git_commit", "area_id",
                  "input_type", "config_sha256", "input_sha256", "overrides", "n_segments",
                  "outputs"]


def _git_commit(root):
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True,
                              text=True, timeout=5).stdout.strip() or None
    except Exception:
        return None


def _pkg_versions():
    out = {}
    for p in PACKAGES:
        try:
            out[p] = version(p)
        except PackageNotFoundError:
            out[p] = None
    return out


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def input_record(surface):
    """What went in: type, label, units, every local file with its SHA-256, sources."""
    return {
        "type": surface.input_type,
        "label": surface.label,
        "units": surface.units,
        "kind": surface.kind,
        "files": [{"path": p, "sha256": file_sha256(p)} for p in surface.files],
        "sources": surface.sources,
        "credits": surface.credits,
        "method_note": surface.method_note,
    }


def write_provenance(cfg, area, run_id, run_dir, surface, outputs, stats, overrides=()):
    config_text = Path(cfg["_config_path"]).read_bytes()
    inp = input_record(surface)
    record = {
        "run_id": run_id,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "pipeline": "SDG11-INPLOT",
        "script_version": __version__,
        "git_commit": _git_commit(cfg["_project_root"]),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "packages": _pkg_versions(),
        "config_path": cfg["_config_path"],
        "config_sha256": hashlib.sha256(config_text).hexdigest(),
        "overrides": list(overrides),      # --set values; "config" below includes them
        "config": {k: v for k, v in cfg.items() if not k.startswith("_")},
        "area": area,
        "input": inp,
        "outputs": outputs,
        "stats": stats,
    }
    if surface.input_type == "terrain":    # keep the 0.1 keys so older tooling still reads
        record.update(dem_sources=surface.sources, dem_file=surface.files[0],
                      dem_sha256=inp["files"][0]["sha256"])
    with open(Path(run_dir) / "provenance.json", "w", encoding="utf-8") as f:
        json.dump(record, f, indent=2, ensure_ascii=False)
    return record


def append_run_log(log_path, record):
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    row = {
        "run_id": record["run_id"],
        "timestamp_utc": record["timestamp_utc"],
        "script_version": record["script_version"],
        "git_commit": record["git_commit"] or "",
        "area_id": record["area"]["area_id"],
        "input_type": record["input"]["type"],
        "config_sha256": record["config_sha256"],
        "input_sha256": ";".join(f["sha256"] for f in record["input"]["files"]),
        "overrides": ";".join(record["overrides"]),
        "n_segments": record["stats"].get("n_segments", ""),
        "outputs": ";".join(record["outputs"]),
    }
    if log_path.exists():
        # a log from an older version has different columns: keep it, start a new one
        with log_path.open(encoding="utf-8-sig", newline="") as f:
            header = next(csv.reader(f), [])
        if header != RUN_LOG_FIELDS:
            old = log_path.with_name(f"{log_path.stem}_pre_v{__version__}{log_path.suffix}")
            log_path.replace(old)
            print(f"      run log columns changed; older log kept as {old.name}")
    new = not log_path.exists()
    with log_path.open("a", encoding="utf-8-sig" if new else "utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=RUN_LOG_FIELDS)
        if new:
            w.writeheader()
        w.writerow(row)
