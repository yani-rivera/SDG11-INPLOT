"""Check every input file before drawing, so everything that is missing is reported at once."""
import glob
from pathlib import Path


def _patterns(lay):
    """Groups of paths; a layer needs at least one match in each group."""
    if lay["kind"] == "tanaka":
        return [lay["dem"]]                                   # first match is used
    one = [lay[k] for k in ("manifest", "file") if k in lay]
    return [[p] for p in one + list(lay.get("files", []))]


def _hint(root, pattern):
    """Where a copy of the file seems to be, one folder deeper than expected."""
    parts = Path(pattern).parts
    if parts[0] != ".." or len(parts) < 3:
        return ""
    hits = sorted(glob.glob(str(root.parent / "*" / Path(*parts[1:]))))
    if not hits:
        return ""
    project = Path(hits[0]).relative_to(root.parent).parts[:2]
    here = "/".join(project)
    return f"\n             found inside {here}. Link it:  ln -s {here} ../{parts[1]}"


def check(cfg, root):
    """Print one line per input. Returns the number of missing files that the map cannot do without."""
    missing = 0
    rows = [(l["name"], group, l["kind"] == "tanaka") for l in cfg["layers"] for group in _patterns(l)]
    rows.append(("Landmarks", [cfg["landmarks"]], False))
    for name, group, optional in rows:
        found = any(glob.glob(str(root / p)) for p in group)
        state = "ok      " if found else "skipped " if optional else "MISSING "
        missing += state.startswith("MISSING")
        print(f"  {state} {name}: {' or '.join(group)}" + ("" if found else _hint(root, group[-1])))
    return missing
