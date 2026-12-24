# Changelog

## Unreleased

- Adds the DOI to the map, the citation file and the README.

## 1.0.1 (2026-12-24)

- Adds the templates for any city or country announced in 1.0.0 (`config/templates/`, `catalogs/templates/`).
- If a layers config is missing, the message says which template to copy.
- Adds `CITATION.cff` with keywords; the license carries the author's name.
- One version number for the whole project.

## 1.0.0 (2026-12-24)

First public release: terrain, population, points and stacked layers maps, the interactive, and templates for any city or country.

## 0.8.0 (2026-12-03)

Added
- Palettes: every colour ramp in a config accepts a palette name (`crameri:bamako`,
  `custom:pinar_amanecer`, or `{spec, ramp_range, n, reverse}`) besides a hex list.
  Sources: Crameri Scientific Colour Maps, cmocean, colorcet, matplotlib, ColorBrewer,
  CARTOColors, Paul Tol, Okabe–Ito, and a custom library (`catalogs/palettes_custom.yaml`)
  with six starter Tanaka palettes.
- `tanaka.lines_from_palette`: a custom Tanaka palette also sets the line colours.
- Palette citation and package version recorded as a data source in
  `SOURCES_AND_METHODS.md` and in `provenance.json` (`stats.palette_sources`).
- Accessibility check per ramp: lightness order and span, colour-vision deficiency
  (Machado et al. 2009), Tanaka line contrast. Warns, never stops a run.
- `render.poster_check`: colour-blind, greyscale and phone-width views of every map in `checks/`.
- `scripts/palettes_cli.py`: list, show (proof sheet), check, create and save palettes by
  name; check any finished poster image.

Changed
- `requirements.txt`: cmcrameri, cmocean, colorcet, palettable, colorspacious (pure Python).

Unchanged
- Configs with hex lists behave exactly as in 0.7.0.
