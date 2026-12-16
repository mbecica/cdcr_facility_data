# Scrapers

Each topic README in `data/` says which script produces each table and where its inputs go.

## Setup

- **Dashboard scrapers (`fetch_*.js`):** Node and Playwright with Chromium. They drive live Power BI dashboards in a visible browser, so they need a display, and they can break when a dashboard's layout changes.
- **Dashboard query scripts (`fetch_sb601_*.py`, `fetch_cchcs_tables.py`, `fetch_cdcr_recidivism_los.py`):** these read the dashboard's public query endpoint and need no browser. [`sources/powerbi_query_api.md`](../sources/powerbi_query_api.md) describes it.
- **Python scripts:** pandas, numpy, and pdfplumber. `extract_housing_cooling_types.py`, `extract_reuters_msr.py`, and `index_reuters_heat_pages.py` also need `tesseract`. See [`building_heights/README.md`](building_heights/README.md) for LiDAR/NAIP spatial dependencies. The heat-log builders need only the standard library.
- **Working files** (large downloads, intermediate tables, checking lists) go in the gitignored `.cache/` folder at the repository root; deleting it only means the next run downloads or rebuilds them.
- **PDFs** aren't stored in the repository. Download them into the `sources/` folder the topic README names, then run the extractor.

## Running

```
node scrapers/fetch_cdcr_demographics.js
python3 scrapers/extract_tpop1.py
python3 build_cdcr_facilities.py
```

The heat logs build in this order. The first step reads the transcription's working files, which aren't in the repository; the rest start from the published raw tables.

```
python3 scrapers/build_heat_log_raw.py
python3 scrapers/heat_log_locations/build_lookup.py
python3 scrapers/heat_log_locations/build_locations.py
python3 scrapers/build_heat_log_clean.py indoor
python3 scrapers/heat_log_locations/check_locations.py
```

`check_temperature_log_statements.py` checks `data/heat/monitoring/temperature_log_statements.csv` and `temperature_log_statement_units.csv`: run it after editing either table or rebuilding `data/buildings/locations/`.

`build_spot_readings.py` builds `data/heat/monitoring/spot_readings/clean.csv` from `raw.csv` and `locations.csv` in the same folder: run it after editing either one or rebuilding `data/buildings/locations/`.

`build_heat_log_clean.py` builds one folder at a time: `indoor`, `ac-outage`, `activations`, `outdoor-locations` (after `indoor`) or `outdoor-readings` (after `outdoor-locations`). `medical` builds the medical heat-form tables. `heat_form_name_check.py` fails a build when a published heat-form table names a person; it needs the gitignored name list and skips without it. `build_places.py` uses `build_buildings.py` to read the building inventory.

After updating any table the main table uses, rerun `build_cdcr_facilities.py`. Some scrapers have a `LATEST_YEAR`, `FISCAL_YEAR`, or file list near the top of the script to change at refresh.

`tidy.js` and `institution_codes.py` have the output formatting and institution code lookups the scripts share; `powerbi.js` and `powerbi_query.py` have the Power BI browser and query code.
