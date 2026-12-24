# Layers style

Maps of one place stacked as tilted planes, with threads joining the same landmark on every plane.
Makes a poster (PNG, PDF) and an interactive (`index.html`).

## Set up (once)

From the project folder. The environment is private to this project, so nothing else on your computer changes.

    python -m venv .venv-layers
    .venv-layers/bin/python -m pip install -r requirements_layers.txt
    .venv-layers/bin/python -c "from scipy import ndimage; print('scipy OK')"

On Windows, write `.venv-layers\Scripts\python` instead of `.venv-layers/bin/python`.
Needs Python 3.10 or newer.

## Run

    .venv-layers/bin/python run_layers.py --config config/layers.yaml --check
    .venv-layers/bin/python run_layers.py --config config/layers.yaml

The first line only checks that every input file is there. The second makes the map (a minute or two) and prints
`Saved in ...`. Always start with `.venv-layers/bin/python`: it works even if the prompt says `(base)`.

Open the newest interactive (macOS):

    open "$(ls -td output/layers_TGU_2*/ | head -1)index.html"

**In Spanish.** The same map, with every text in Spanish, in its own output folder (`layers_TGU_ES_...`):

    .venv-layers/bin/python run_layers.py --config config/layers_es.yaml

Change data, colours or order only in `config/layers.yaml`; both languages follow. If you add or rename a layer there,
add its text to `config/layers_es.yaml` too. For another language, copy `layers_es.yaml` and `lang/es.yaml`.

## Input files

These three projects are expected in folders **beside** this one:

    Documents/
      SDG11-INPLOT/            this project
      SDG11-TGU-EVOLUTION/     1983 sheet and satellite image
      SDG9-HND-NETWORKS/       rivers, streets, bridges
      SDG11-CITY-PLACES/       coffee places and bakeries

| File | Where it goes | Where to get it |
|---|---|---|
| Elevation, `*TGU*.tif` | `data/raw/` | Copernicus DEM GLO-30, https://dataspace.copernicus.eu. A Tanaka run downloads it. Without it the map is made without the land. |
| Rivers, `waterways_260619.geojsonseq` | `SDG9-HND-NETWORKS/data/HND/` | Not on GitHub. OpenStreetMap waterways from the Geofabrik Honduras extract, https://download.geofabrik.de/central-america/honduras.html |
| Hexagons, `poster_TGU_2026_hexagons_3d_swap.gpkg` | `data/local/` | The author's own Airbnb capture. **Not shared**: it holds the real counts of neighborhoods with fewer than 5 listings. |

To run without the hexagons, delete the block "The Towers of Welcome" in `config/layers.yaml`.

## If something goes wrong

**`A Python package is missing or broken`, or `ImportError ... _spropack`.**
You are using another Python, often Anaconda's `base`, where pip and conda have mixed versions of scipy.
Don't repair `base`; use `.venv-layers/bin/python` as in "Run".

**`MISSING ... SDG11-TGU-EVOLUTION` (or another project), but you do have it.**
It is in another folder, for example inside `Documents/GitHub`. Make a shortcut; nothing is moved or copied.
The first path is seen from the folder that holds the projects, not from this one:

    ln -s GitHub/SDG11-TGU-EVOLUTION ../SDG11-TGU-EVOLUTION
    ln -s GitHub/SDG11-CITY-PLACES ../SDG11-CITY-PLACES

On Windows, change the paths in `config/layers.yaml` instead.

**You don't know where a file is.**

    find ~/Documents ~/Downloads -name "waterways_*.geojsonseq" 2>/dev/null

**`command not found` or `no such file or directory: .venv-layers/bin/python`.**
You are in another folder. Go to the project first: `cd ~/Documents/SDG11-INPLOT`

## Before you push to GitHub

`.gitignore` must contain:

    .venv-layers/
    data/raw/
    data/local/
    output/

Run `git status` and stop if you see a `.tif` or a `.gpkg`.

**Publish the interactive:** copy `index.html` to the folder GitHub Pages serves. Everything is inside that one file.
Add your DOI in `viewer.cite.doi`.

## Your own city or country

Start from the templates in `config/templates/` (see the README there).

## Change it

Order, colours, tilt and spacing are in `config/layers.yaml`; landmark names are in `catalogs/landmarks_TGU.csv`.
Every layer must say where its data came from (`source`).

## Limits

- Rivers and quebradas are what OpenStreetMap has mapped; some small quebradas may be missing.
- `water_from_image` (tracing from a rendered map) is for places without a waterways file.
  It finds only the big rivers and is not for measuring.
- Landmark positions were read from the maps by eye.
- The towers show the listings captured, not all that exist.
- Place counts show what Overture lists, not every café or bakery in the city.
- No GeoPackage or companion graph yet.
