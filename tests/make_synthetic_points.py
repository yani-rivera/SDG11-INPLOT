"""Synthetic services (schools + hospitals) for testing the points input (NOT real data).

Points are drawn where the synthetic population raster has people, plus deliberate
problems the loader must catch: missing coordinates, swapped lat/lon, out-of-range,
outside the area, and co-located services (several in one building).

python tests/make_synthetic_points.py data/raw/synthetic_pop.tif data/raw/synthetic_services.csv
"""

import csv
import sys
from pathlib import Path

import numpy as np
import rasterio


def main(pop_path, out_path, n_schools=320, n_hospitals=7, seed=5):
    rng = np.random.default_rng(seed)
    with rasterio.open(pop_path) as src:
        pop = src.read(1, masked=True).filled(0).astype("float64")
        t = src.transform
    p = np.clip(pop, 0, None).ravel()
    p /= p.sum()

    def draw(n):
        idx = rng.choice(p.size, n, p=p)
        rows, cols = np.unravel_index(idx, pop.shape)
        lon = t.c + (cols + rng.uniform(0, 1, n)) * t.a
        lat = t.f + (rows + rng.uniform(0, 1, n)) * t.e
        return lat, lon

    out = []
    lat, lon = draw(n_schools)
    for i, (la, lo) in enumerate(zip(lat, lon)):
        out.append({"id": f"S{i:04d}", "name": f"Escuela {i}", "type": "school",
                    "level": rng.choice(["primary", "secondary"], p=[0.7, 0.3]),
                    "sector": rng.choice(["public", "private"], p=[0.6, 0.4]),
                    "enrollment": int(rng.integers(40, 900)), "lat": f"{la:.6f}", "lon": f"{lo:.6f}"})
    lat, lon = draw(n_hospitals)
    for i, (la, lo) in enumerate(zip(lat, lon)):
        out.append({"id": f"H{i:02d}", "name": f"Hospital {i}", "type": "hospital", "level": "",
                    "sector": "public", "enrollment": "", "lat": f"{la:.6f}", "lon": f"{lo:.6f}"})
    # co-located: a hospital building that also holds a dental clinic and a lab
    h0 = out[n_schools]
    for j, extra in enumerate(["Clínica dental", "Laboratorio"]):
        out.append({**h0, "id": f"H00-{j}", "name": f"{extra} (en Hospital 0)", "type": "clinic"})
    # two schools sharing one campus (morning / evening shift)
    out.append({**out[3], "id": "S0003-T", "name": "Escuela 3 (jornada vespertina)"})
    # problems the loader must catch
    out.append({**out[10], "id": "BAD1", "name": "sin coordenadas", "lat": "", "lon": ""})
    out.append({**out[11], "id": "BAD2", "name": "lat/lon al revés", "lat": out[11]["lon"], "lon": out[11]["lat"]})
    out.append({**out[12], "id": "BAD3", "name": "fuera del área", "lat": "15.50", "lon": "-88.03"})
    out.append({**out[13], "id": "BAD4", "name": "fuera de rango", "lat": "141.08", "lon": "-87.20"})
    out.append({**out[14], "id": "BAD5", "name": "texto", "lat": "catorce", "lon": "-87.2"})
    with open(out_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    print(out_path, len(out), "rows")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "data/raw/synthetic_pop.tif"),
         Path(sys.argv[2] if len(sys.argv) > 2 else "data/raw/synthetic_services.csv"))
