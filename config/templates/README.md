# Templates

Clean settings for any city or country. Copy the ones you need, then change them; leave the templates as they are.

    cp config/templates/layers.yaml config/layers.yaml
    cp catalogs/templates/areas.csv catalogs/areas.csv
    cp catalogs/templates/landmarks_CITY.csv catalogs/landmarks_CITY.csv

| Template | For |
|---|---|
| `config.yaml` | illuminated contours (Tanaka) of the terrain |
| `population.yaml` | people in a city, from a population raster |
| `country_population.yaml` | people in a whole country, cut to its outline |
| `points.yaml` | schools, hospitals or other points: density or distance |
| `layers.yaml` | the stacked layers poster and interactive |
| `layers_es.yaml` | the same stack with Spanish texts |
| `palettes.yaml` | palette settings |
| `catalogs/templates/palettes_custom.yaml` | ready-made palettes; copy to `catalogs/` |
| `catalogs/templates/areas.csv` | names and bounding boxes. `utm_epsg` is 326 + UTM zone in the north, 327 + zone in the south |

## File formats for `layers.yaml`

All coordinates are longitude, latitude in degrees (WGS84), except the elevation GeoTIFF and the hexagons,
which can be in any projection.

- **image**: a folder with one or more image tiles, north at the top, and a `map.json`. Corners in this order:
  top left, top right, bottom right, bottom left.

      {"tiles": [{"file": "map.webp", "coordinates": [[west, north], [east, north], [east, south], [west, south]]}]}

- **waterways**, **lines**: GeoJSON lines with the fields named in the config.
- **graded_points**: GeoJSON points with a name, a type and a number.
- **points**: a JSON list, `[[longitude, latitude, group, "name"], ...]`.
- **towers**: a GeoPackage of hexagons with a name, a count and a value.
- **landmarks**: a CSV with `name,lon,lat,position_source`.

Check that everything is found before drawing: `python run_layers.py --config config/layers.yaml --check`
