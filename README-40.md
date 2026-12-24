# SDG11-INPLOT: one surface, many maps, in pure Python

Turns one surface into maps: terrain, a raster such as population, or lat/lon points such as schools become illuminated-contour (Tanaka), hexagon and 3-D hexagon maps, with a summary per zone. It works for any city or country: places live in `catalogs/areas.csv`, not in the code. The code package is `inplot`; every output carries its data sources and methods. It needs no GIS software and works the same on Windows, macOS and Linux.

Each contour segment is coloured by which way it faces the light: light where the slope faces the light source, dark where it faces away. Width grows with how directly the slope faces towards or away from the light.

## Everything it makes, at a glance

Maps (pick any combination in `render.outputs`):

| map | what it shows | how to get it | extra package | file |
|---|---|---|---|---|
| Tanaka | illuminated contours over a colour fill | `outputs: [tanaka]` (default) | — | `tanaka_<area>_<type>.png` |
| Tanaka, terraces | the same as stepped paper layers | `--set shadow.mode=terrace` | — | `tanaka_<area>_<type>.png` |
| Hexagons (flat) | the surface summed or averaged into hexagons | `outputs: [hexagons]` | — (`h3` for H3 cells) | `hexagons_<area>_<type>.png` + `.csv` |
| Hexagons 3-D | the hexagons as lit columns with soft shadows | `outputs: [hexagons_3d]` | `pyvista` | `hexagons3d_<area>_<type>.png` + `.csv` |

Inputs (`input.type`), each works with every map above:

| input | example config | needs |
|---|---|---|
| `terrain` | `config/config.yaml` | nothing: downloads Copernicus GLO-30 (or a local DEM) |
| `raster` | `config/population.yaml`, `config/honduras_population.yaml` | a raster in `data/raw/` (e.g. GHS-POP) |
| `points` | `config/points.yaml` | a lat/lon file in `data/points/` |

Tables and records:

| output | how to get it | file |
|---|---|---|
| Summary per zone (city, department, colonia) | `summary.by_zone: true` + `summary.boundaries` | `summary_by_zone_<area>_<type>.csv` |
| Point checks (skipped rows, co-located points) | automatic with `input.type: points` | `points_report.csv`, `colocated_points.csv` |
| Sources and methods | automatic | `SOURCES_AND_METHODS.md`, `<file>.csv-metadata.json`, PNG metadata |
| Provenance | automatic | `provenance.json`, `output/run_log.csv` |

Checks and palette tools:

| output | how to get it | file |
|---|---|---|
| Poster check (colour-blind, greyscale, phone) | `render.poster_check: true`, or `python scripts/palettes_cli.py poster <image>` | `checks/<map>_poster_check.png`, `checks/<map>_phone_390px.png` |
| Palette proof sheet | `python scripts/palettes_cli.py show crameri:bamako` | `output/palettes/<palette>_proof.png` + `.json` |
| Palette catalog | `python scripts/palettes_cli.py list` | `output/palettes/palette_catalog.csv` |

All CSVs are utf-8-sig. Each run's files go to `output/<run_id>/`.

## Install

Use a separate virtual environment, so this pipeline's packages never clash with other projects. Python's built-in `venv` is enough on every system:

```bash
cd SDG11-INPLOT
python3 -m venv .venv

# activate it (every time you come back to the project)
source .venv/bin/activate          # macOS / Linux
.venv\Scripts\activate             # Windows

pip install --upgrade pip
pip install -r requirements.txt
```

Optional extras, only for the features that need them:

```bash
pip install pyvista            # 3-D hexagons (render.outputs: hexagons_3d)
pip install h3                 # H3 hexagons (hexagons.grid: h3)
pip install pyogrio shapely    # GeoPackage files (GeoJSON and CSV need nothing extra)
```

`deactivate` leaves the environment. If you prefer conda: `conda install -c conda-forge numpy scipy rasterio matplotlib contourpy pyyaml`.

Once everything works, freeze the exact versions so the setup can be rebuilt later:

```bash
pip freeze > requirements-lock.txt
```

Every run also records the package versions it used in `provenance.json`. Keep `.venv/` out of version control and releases (it is in `.gitignore`): share `requirements.txt` and `requirements-lock.txt` instead.

## Run

```bash
python scripts/run.py --config config/config.yaml                 # terrain
python scripts/run.py --config config/population.yaml             # population, city
python scripts/run.py --config config/honduras_population.yaml    # population, whole country
python scripts/run.py --config config/points.yaml                 # schools, hospitals (lat/lon)
```

One config file per map: it is the map's reproducible recipe. For quick tests, override values without editing the file. Overrides are recorded in provenance and in the run log:

```bash
python scripts/run.py --config config/population.yaml --set contours.n_levels=12 --set render.dpi=150
```

### 3-D hexagons

The 3-D map is the hexagons extruded into columns, rendered with PyVista. Install it once,
in the project's environment:

```bash
python -m pip install pyvista
```

Then add `hexagons_3d` to `render.outputs`, in the config (`outputs: [tanaka, hexagons_3d]`)
or for one run:

```bash
python scripts/run.py --set "render.outputs=[hexagons_3d]"                       # terrain: mean elevation
python scripts/run.py --config config/honduras_population.yaml \
    --set "render.outputs=[tanaka, hexagons, hexagons_3d]"                          # population, whole country
```

It writes `hexagons3d_<area>_<type>.png` and the hexagon CSV to `output/<run_id>/`.
Adjust it under `hexagons_3d:` in the config:

| setting | what it changes |
|---|---|
| `camera: {azimuth, elevation, zoom}` | viewing angle (azimuth 0 = looking north) |
| `max_height_frac` | height of the tallest column (fraction of the map width) |
| `colormap` | column colours: hex list or palette name, e.g. `crameri:lajolla` |
| `hexagons.cell_area_km2` | hexagon size: bigger = fewer, chunkier columns |

## What goes in, what comes out

`input.type` at the top of the config picks the input. The pipeline checks the whole config before processing anything and lists every problem at once.

| `input.type` | needs | Tanaka surface | hexagons (`value: auto`) | zone summary |
|---|---|---|---|---|
| `terrain` | `dem:` (Copernicus or local GeoTIFF) | elevation | mean elevation | mean / min / max |
| `raster` | `raster:` path, `values`, `credits` | the raster, e.g. people per km² | density per km² (or sum / mean) | total + mean per km² (or mean / min / max) |
| `points` | `points:` file (lat/lon), `credits`; `surface.method` | KDE per km² or per N people, or distance to nearest (km) | raw points per km² (KDE) or mean distance | total + mean per km², or mean / min / max |

### Points (schools, hospitals, intersections...)

`points.file` is a CSV (lat/lon in decimal degrees, WGS84; utf-8 or utf-8-sig), GeoJSON points, or a GeoPackage. Each point needs an id; name and type help with checking. `points.filter` keeps only matching rows (e.g. `{type: school}` or `{type: [hospital, clinic]}`); `points.weight_field` counts each point by a value such as enrollment or beds.

Before anything is drawn, every row is checked. Skipped rows go to `points_report.csv` (utf-8-sig) with the coordinates exactly as written and the reason: `missing_coordinates`, `out_of_range`, `swapped_lat_lon` (lat and lon exchanged: a common error), or `outside_area` (outside the bounding box or `aoi.mask`). The counts are in provenance.

Co-located points (closer than `colocated_points.tolerance_m`, e.g. a hospital building with a dental clinic and a lab) are a choice, not an error. `keep` counts each one (right for "amount of service", misleading for "number of places"); `merge` makes one point per location with the weights summed; `flag_only` changes nothing. Either way the groups are listed in `colocated_points.csv`, and provenance records the action. For distance maps it makes no difference: the nearest hospital is equally far whether 1 or 10 points sit there.

`surface.method`:
- `kde`: kernel density. `surface.bandwidth_m` decides the shape (too small: spikes; too wide: one blurred hill), so it is printed on the map. `normalize.by: area` gives points per km²; `normalize.by: population` gives points per `per` people, dividing by a population raster smoothed with the same kernel, and leaving cells under `min_population_density` blank where the ratio would explode. Hexagons count the **raw points**, not the smoothed surface, which makes them an honesty check: a Tanaka hill with no hexagons under it means the bandwidth is too wide.
- `distance`: straight-line distance to the nearest point in km, capped at `max_km`. Straight lines cross ravines and rivers, so in Tegucigalpa the real trip can be much longer; network or slope-aware travel time is a later step.

Points data in Honduras (OSM tags, ministry lists) is often incomplete or duplicated: the map is only as good as the point list, so record the source in `points.source_url` and `points.credits`.

`raster.values` decides how cells are resampled:
- `count` (people per cell, e.g. GHS-POP, WorldPop): converted to a density first so totals are kept. Provenance records the source total and the grid total as a check (`total_ratio` is usually 0.99 or higher; the gap is smoothing at the map edge).
- `density` (already per km²) and `value` (temperature, NDVI...): averaged.

`render.outputs` draws one or both maps:
- `tanaka`: illuminated contours. Non-terrain maps get a legend and a method note (source, resampling, smoothing, contour levels) printed on the map, because a density surface drawn as hills looks as solid as real terrain.
- `hexagons`: the grid cells summed or averaged into hexagons. `flat_hex` needs no extra package and is anchored at the CRS origin, so the same size gives the same cells on every run. `h3` uses Uber H3. Edge hexagons are divided by the area they actually cover. Also writes `hexagons_*.csv` (utf-8-sig) with each hexagon's value and lon/lat.

`aoi.mask` (optional) clips everything to a polygon file: a country, a municipality, Distrito Central. Cells outside become no-data, so they leave the map, the hexagons and the totals. A bounding box around Honduras also covers parts of Guatemala, El Salvador and Nicaragua, so the country config needs it. Smoothing is done inside the mask, so people across the border do not bleed into border cells. Provenance records the mask file's hash, the area inside it and `total_inside_mask`.

- `hexagons_3d`: the same hexagons as columns, rendered with PyVista. Height and colour both show the value, and both follow `contours.transform`, so dense cores do not dwarf everything else. Columns are lit from `tanaka.light_azimuth_deg`, on a cream page with a warm colour ramp by default (all set in `hexagons_3d:`). Hexagons below the lowest level are drawn as flat tiles, so the country or city outline still reads. Shadows are computed geometrically: each column's outline is projected along the light, all shadows are merged and blurred into one soft, semi-transparent layer. This avoids GPU shadow maps, which gave dark artefacts in testing and can differ between graphics cards, so the map looks the same on every machine. 3-D is for the picture: tall columns can hide what is behind them (adjust `camera`), and exact values belong in the hexagon CSV or the zone summary.

`summary.by_zone: true` writes `summary_by_zone_*.csv` (utf-8-sig), one row per polygon: cities, colonias, municipalities or departments. (`by_city` from 0.2.0 still works.) `summary.boundaries` is then **required**: GeoJSON (WGS84, read with the standard library) or GeoPackage (needs pyogrio and shapely). The run warns about any zone with no data inside the map. Area counts only cells with data, so a zone cut by the mask reports the part inside. Note which boundary you used: the municipality and the built-up area give very different numbers.

### Country level (Honduras)

`config/honduras_population.yaml` maps the whole country (`area_id: HND`; one UTM zone, 16N, is fine at this scale). It needs three files you download yourself:

| file | what | example source |
|---|---|---|
| `data/raw/population_1km.tif` | population counts per ~1 km cell covering the bounding box | GHS-POP 1 km or WorldPop 1 km |
| `data/aoi/honduras_adm0.geojson` | country outline (the mask) | HDX (OCHA COD-AB) or geoBoundaries ADM0 |
| `data/aoi/honduras_adm1.geojson` | departments (the zone summary) | HDX or geoBoundaries ADM1 |

Set `summary.name_field` to the department-name column of your file (`shapeName` in geoBoundaries, `ADM1_ES` in HDX COD-AB). Use a 1 km grid: 100 m over the whole country is about 28 million cells. At 1 km it is about 290,000 and runs in seconds.

### Contour levels for non-terrain surfaces

In order of priority: `contours.levels` (a fixed list in the surface's units, for the same scale across cities), `contours.interval`, or `contours.n_levels` with an optional `contours.min_value` where the first level starts. `contours.transform: log` (or `sqrt`) stops a few very dense cells from taking all the lines. Levels are always given in the original units.

With `dem.source: copernicus`, the pipeline reads only the bounding-box window of the Copernicus GLO-30 tiles over HTTPS and caches it in `data/raw/`. **An existing DEM is never downloaded again:** the cache file is named after the area and its exact bounding box, so the same area reuses it and a changed box gets a new file. Downloads are written to a temporary file and renamed only when complete, so a broken download never enters the cache. `--refresh-dem` forces a new download; provenance records `dem_cache: hit / downloaded / local`. You can also use your own DEM: set `dem.source: local`, `dem.local_path` and `dem.credits`.

### Offline tests

```bash
python tests/make_synthetic_dem.py data/raw/synthetic_dem.tif
python scripts/run.py --config tests/config_synthetic.yaml          # terrain

python tests/make_synthetic_pop.py data/raw/synthetic_pop.tif data/raw/synthetic_cities.geojson
python scripts/run.py --config tests/config_synthetic_pop.yaml      # raster + hexagons + summary

python tests/make_synthetic_country.py                              # towns on both sides of a border
python scripts/run.py --config tests/config_synthetic_country.yaml  # mask + zones, country scale

python tests/make_synthetic_points.py                               # services with deliberate errors
python scripts/run.py --config tests/config_synthetic_points.yaml   # KDE, hexagons, reports
```

All test data is synthetic, and the test outline is approximate, not the real border.

## Layout

```
README.md
catalogs/areas.csv        area_id, title, subtitle, bbox (WGS84), UTM EPSG  (utf-8-sig)
config/config.yaml        terrain map: all parameters (no place names)
config/population.yaml    population map, city (input.type: raster)
config/honduras_population.yaml  population map, whole country, masked to the outline
config/points.yaml        points map: schools / hospitals (input.type: points)
data/points/              point files (not versioned)
data/aoi/                 boundary files: masks and zones (not versioned)
data/raw/                 DEM cache (not versioned)
output/<run_id>/          map + provenance.json; output/run_log.csv (not versioned)
scripts/run.py            orchestrates the steps
scripts/inplot/
  config.py               config + catalog loading, --set overrides
  validate.py             checks the whole config before any processing
  grid.py                 Surface: the common grid every input returns
  inputs/__init__.py      BUILDERS registry: input.type -> builder
  inputs/terrain.py       DEM (uses fetch_dem + preprocess)
  inputs/raster.py        any raster: count / density / value, totals kept
  inputs/points.py        lat/lon points -> KDE (per km² or per people) or distance
  points_io.py            point loading, checks, co-located groups, reports
  aoi.py                  smoothing (inside the mask) + aoi.mask clipping
  boundaries.py           read GeoJSON / GeoPackage polygons, burn them onto the grid
  fetch_dem.py            Copernicus GLO-30 window or local GeoTIFF
  preprocess.py           reproject to UTM, fill gaps, Gaussian smoothing
  contours.py             levels (interval, fixed, n_levels, log/sqrt) + contour lines
  tanaka.py               aspect vs light -> colour and width per segment
  render.py               fill + Tanaka lines; shared frame: title, legend, note, credits
  shadows.py              cast shadows: under the lines, or stepped terraces
  hexagons.py             flat_hex or H3 aggregation, flat map + CSV
  hexagons3d.py           extruded hexagons (PyVista), geometric soft shadows
  summary.py              one row per zone inside the boundaries
  provenance.py           provenance.json per run + output/run_log.csv (utf-8-sig)
  sources_methods.py      SOURCES_AND_METHODS.md, CSVW metadata per CSV, PNG metadata
  colors.py               palette names in the config -> colours, citations, checks
  palettes/               palette sources, custom library, accessibility + poster checks
scripts/palettes_cli.py   list / show / check / create palettes, check a finished poster
catalogs/palettes_custom.yaml  your saved palettes (utf-8, keeps Ñ)
config/palettes.yaml      palette tool settings and check thresholds
tests/make_synthetic_dem.py
tests/make_synthetic_pop.py
tests/make_synthetic_country.py
tests/make_synthetic_points.py
```

To map another place, add a row to `catalogs/areas.csv` and change `area_id`.

To add a new input type, write a builder that returns a `Surface`, add it to `BUILDERS` and its required blocks to `REQUIRED_BLOCKS` in `inputs/__init__.py`. Rendering, hexagons, summary and provenance work unchanged.

## Sources and methods on every output

No output relies on `provenance.json` alone to explain itself. Each run folder also has:

- `SOURCES_AND_METHODS.md`: every data source (citation, file, SHA-256, URL), every processing step (resampling, smoothing, KDE bandwidth, contour levels, light direction, hexagons, zone summary, north arrow), the software version, and the list of outputs.
- `<file>.csv-metadata.json` next to every CSV: W3C CSV on the Web (CSVW) metadata with title, sources, methods, credits and each column's meaning and unit. A CSV shared on its own still explains itself.
- PNG text metadata in every map (Title, Source, Description = methods, Software, Copyright), readable with any image tool.
- The colour palettes of every map, with their hex codes and CIE L* lightness. Sequential palettes are checked: lightness must change steadily from low to high values, so higher values always look stronger, including in greyscale and for most colour-vision differences. The run warns if a palette breaks that order.
- On every map: the data credit, a method note, and a north arrow. The arrow shows grid north of the UTM projection (within about 1° of true north across Honduras); on the 3-D map it is computed from the camera, so it points where north really is in the picture.

Every input names its credit: `raster.credits`, `points.credits`, and `dem.credits` for a local DEM (Copernicus is credited automatically). The run stops if one is missing. `render.north_arrow: false` hides the arrow.

## Provenance

Every run writes `output/<run_id>/provenance.json`. It records the script version, git commit, Python and package versions, the full config and its SHA-256, any `--set` overrides, the area row, the input (type, label, units, every input file with its SHA-256, sources, credits, method note) and the outputs. Each run also appends one row to `output/run_log.csv`, including `input_type` and `overrides`. If the log was written by an older version with different columns, it is kept as `run_log_pre_v<version>.csv` and a new log is started.

## Palettes

Every colour ramp in a config (`render.fill_colormap`, `hexagons_3d.colormap`) takes a hex
list as before, or a palette name:

```yaml
render:
  fill_colormap: crameri:bamako
  # fill_colormap: {spec: crameri:oleron, ramp_range: [0.55, 0.95], n: 9, reverse: false}
  # fill_colormap: custom:pinar_amanecer
tanaka:
  lines_from_palette: true      # a custom kind: tanaka palette also sets the line colours
```

Sources (all pure Python, in `requirements.txt`):

| source | example | notes |
|---|---|---|
| `crameri` | `crameri:oleron` | Scientific Colour Maps. `S` names categorical, `O` names cyclic; `oleron`, `bukavu`, `fes` split land and water |
| `cmocean` | `cmocean:topo` | oceanography |
| `colorcet` | `colorcet:CET_L2` | Kovesi CET maps |
| `matplotlib` | `matplotlib:cividis` | viridis family |
| `colorbrewer` | `colorbrewer:YlGnBu_9` | name + number of classes |
| `carto` | `carto:Teal_7` | CARTOColors |
| `tol` | `tol:muted` | Paul Tol (hex transcribed from his technical note; verify before a release) |
| `okabe_ito` | `okabe_ito:okabe_ito` | 8 categories |
| `custom` | `custom:pinar_amanecer` | your library, `catalogs/palettes_custom.yaml` |

Names are resolved once, before anything is drawn; a wrong name stops the run with a clear
message. Each run then records, in `provenance.json` (`stats.palette_sources`) and in
`SOURCES_AND_METHODS.md`: the palette spec, the package version, the citation (listed as a
data source), and an accessibility check: lightness order and span, colour-vision
deficiency (Machado et al. 2009, via colorspacious), and for Tanaka the contrast of the
light and dark lines against the ground. The check warns; it never stops a run.

`render.poster_check: true` adds, for every map, a sheet in `checks/` with the map as
designed, with deuteranopia, protanopia and tritanopia, in greyscale and at phone width,
plus the phone-size image to open at 100 %.

### Browse, check and save palettes

```bash
python scripts/palettes_cli.py list                       # all palettes + output/palettes/palette_catalog.csv
python scripts/palettes_cli.py show crameri:oleron --range 0.55 0.95   # proof sheet + provenance
python scripts/palettes_cli.py check custom:arrecife
python scripts/palettes_cli.py create --name "Cañada" --kind tanaka \
    --colors "#304b3b" "#7d9471" "#cfc6a4" --light "#fff6e0" --shadow "#15221b"
python scripts/palettes_cli.py create --name oleron_tierra --from crameri:oleron --range 0.55 0.95 --n 7
python scripts/palettes_cli.py poster output/<run_id>/tanaka_TGU_terrain.png   # any PNG/JPG, e.g. from Affinity
```

Saved names keep accents and Ñ (`cañada` and `canada` are different palettes); an existing
name is replaced only with `--force`. Settings and thresholds: `config/palettes.yaml`.

## Tuning

| Parameter | Effect |
|---|---|
| `contours.interval_m` | Line density. Try 10 m for the basin floor, 20 to 40 m for steep areas. |
| `preprocess.smooth_sigma_px` | More smoothing gives calmer, cleaner lines. |
| `tanaka.light_azimuth_deg` | 315 (NW) is the classic choice. Try 225 or 270 to change how the ridges read. |
| `tanaka.width_min/max` | Contrast of the effect. |
| `render.fill_colormap` | Hypsometric tint, low to high: hex list or palette name (see Palettes). |
| `shadow.mode` | `none`, `lines` (drop shadow under every contour) or `terrace` (stepped paper layers; slower). |
| `hexagons_3d.max_height_frac` | How tall the tallest column is (fraction of the map width). |
| `hexagons_3d.camera` | `azimuth` (0 = looking north from the south), `elevation`, `zoom`. |
| `shadow.layers` | Stack several shadows, like QGIS draw effects: `color`, `alpha`, `distance_pt`, `softness_steps`, `width_scale`. Shadows fall away from the light. |

## Data credit

Each map prints the credit of its own input: `render.credits` for terrain, `raster.credits` (required) for rasters.

Copernicus DEM GLO-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the European Union and ESA.
