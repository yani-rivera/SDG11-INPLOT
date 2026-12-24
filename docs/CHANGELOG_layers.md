# Changelog: layers style
## 0.9.1 (2026-12-24)
- Clean templates for any city or country in `config/templates/` and `catalogs/templates/`, with a guide to the file formats.
- If a config is missing, the message says which template to copy.
## 0.9.0 (2026-12-24)
- Spanish version: `config/layers_es.yaml`. It only holds the texts; data, colours and order come from `layers.yaml`.
- A config can now say `extends: other.yaml` and change only what is different.
- The fixed texts of the interactive are in `scripts/styles/layers/lang/`, one file per language.
- English config: the river plane is now called "Rivers and streams".
## 0.8.1 (2026-12-24)
- Every input file is checked before drawing, and everything missing is listed at once. New `--check` option.
- If a project is one folder deeper than expected, the message says where and how to link it.
- A broken Python environment gives a short explanation instead of a long error.
- `docs/layers.md`: how to set up the environment, where each input file comes from, common problems and fixes.
- The map itself and `config/layers.yaml` are unchanged.
## 0.8.0 (2026-12-23)
- Viewer: a transparency slider for every layer. Reset makes them all solid again.
- Removed the imagined map (`config/layers_imagined.yaml` and `data/imagined/`): the release holds only the real city.
## 0.7.0 (2026-12-23)
- New layer kind `imagined`: lines, stations, parks and trees from GeoJSON files that can be edited in QGIS.
- New config `config/layers_imagined.yaml`: "The City We Could Have", with a sketched metro and parks along the quebradas.
- Viewer: layers can be rearranged with up and down arrows; Reset puts the original order back.
- `config/layers.yaml`: "Coffee and bread" is now above the towers, and "The bridges" above the streets. A plane right above towers is drawn as clear glass.
## 0.6.0 (2026-12-23)
- New layer kind `towers`: hexagon towers from the GeoPackage of a 3D hexagon run (height = count, colour = value),
  with a colour key and a tap for name, count and value. Groups under `min_count` get no count or value anywhere.
- Tegucigalpa config: "The Towers of Welcome" on top; the area is now about 13 x 12 km.
- On the poster, the bridges are off to stay at six planes (`poster: false`); they stay in the interactive.
- Now also needs `geopandas`.
## 0.5.0 (2026-12-23)
- New layer kind `tanaka`: illuminated contours from an elevation GeoTIFF, with the SDG11-TANAKA-STYLE method.
- Tegucigalpa config: "The land" is now the bottom plane. The satellite image is in the interactive only
  (`poster: false`), so the poster stays at six planes.
- Now also needs `rasterio`, `scipy` and `contourpy`.
## 0.4.0 (2026-12-23)
- New interactive viewer (`index.html` in each run): turn, tilt, zoom, pull the layers apart, press them flat,
  show or hide layers, drop a thread through every layer, and tap bridges and places for their names.
- Includes How to cite, sources, signature and logo. One file, no outside requests, strict content security policy.
- Settings under `viewer:` in the config.
## 0.3.0 (2026-12-23)
- New layer kind `graded_points`: points sized by a value and styled by type.
- Tegucigalpa config: new bridges plane between the rivers and the streets (six planes).
- Poster is now 12 x 20 in, to make room for the sixth plane.
## 0.2.0 (2026-12-23)
- New layer kind `waterways`: rivers, streams, canals and drains from an OSM export (GeoJSON or GeoJSONSeq),
  with colour and width per type.
- The Tegucigalpa config uses it instead of tracing rivers from a map image, which missed the quebradas.
## 0.1.0 (2026-12-23)
- New style: stacked tilted planes (image, traced water, lines, points) with landmark threads.
- First config: Tegucigalpa and Comayagüela, five layers.
