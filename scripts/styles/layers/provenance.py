"""Record what was run, with which inputs."""
import hashlib, json, platform
from datetime import datetime, timezone
from pathlib import Path


def write(out, cfg, cfg_path, version, font):
    rec = {"script": "run_layers.py", "style": "layers", "version": version,
           "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "python": platform.python_version(), "font_used": font,
           "config_sha256": hashlib.sha256(Path(cfg_path).read_bytes()).hexdigest(), "config": cfg}
    out.write_text(json.dumps(rec, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
