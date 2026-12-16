# Scrapers

The scripts that fetch, extract and build the tables in `data/`. Folders match the topic folders in `data/`, and each topic README's Provenance table says which script produces each table and where its inputs go.

## Layout

| Folder | Builds | Scripts |
| :--- | :--- | :--- |
| `population/` | `data/population/` | Dashboard scrapers (`fetch_cdcr_population.js`, `fetch_cdcr_demographics.js`, `fetch_cdcr_avg_sentence.js`), `fetch_cdcr_recidivism_los.py`, `extract_tpop1.py` |
| `operations/` | `data/operations/` | `fetch_sb601_tables.py`, `fetch_sb601_grievances.py`, `extract_violent_incidents.py`, `extract_restricted_housing.py` |
| `staffing/` | `data/staffing/` | `extract_sco_staffing.py`, `build_sco_staffing_avg.py` |
| `health_care/` | `data/health_care/` | `fetch_cchcs_tables.py` |
| `mental_health_beds/` | `data/mental_health_beds/` | `extract_specialized_beds.py` |
| `buildings/` | `data/buildings/` | `fetch_spi_structures.py`, `extract_mpar_projects.py`, `build_buildings.py`, `build_places.py`, `link_cooling_places.py` |
| `buildings/heights/` | `building_heights.csv`, `building_footprints.geojson`, `locations/footprint_places.csv` | See [`buildings/heights/README.md`](buildings/heights/README.md) |
| `heat/heat_plan_2024/` | `data/heat/heat_plan_2024/` | `index_reuters_heat_pages.py`, `extract_reuters_msr.py`, `build_heat_log_raw.py`, `build_heat_log_clean.py`, `heat_form_name_check.py` |
| `heat/heat_plan_2024/locations/` | `indoor/locations.csv`, `ac_outage/locations.csv` | `build_lookup.py`, `build_levels.py`, `build_locations.py`, `check_locations.py`, and the rule files they read |
| `heat/heat_plan_2024/clean_rules/` | | Hand-kept rule files `build_heat_log_clean.py` reads: drops, value fixes, outdoor site names, heat-form units |
| `heat/cooling/` | `data/heat/cooling/housing_cooling_equipment_2024.csv` | `extract_housing_cooling_types.py` |
| `heat/monitoring/` | `data/heat/monitoring/` | `extract_coleman_heat.py`, `build_spot_readings.py` (with its `spot_drops.csv`), `check_temperature_log_statements.py` |
| `facilities_summary/` | `data/facilities_summary/` | `build_cdcr_facilities.py` |
| `lib/` | | Code the scripts share: `institution_codes.py` and `tidy.js` (institution code lookups, output formatting), `powerbi.js` and `powerbi_query.py` (Power BI browser and query code), `partial_dates.py` |

## Setup

- **Dashboard scrapers (`fetch_*.js`):** Node and Playwright with Chromium. They drive live Power BI dashboards in a visible browser, so they need a display, and they can break when a dashboard's layout changes.
- **Dashboard query scripts (`fetch_sb601_*.py`, `fetch_cchcs_tables.py`, `fetch_cdcr_recidivism_los.py`):** these read the dashboard's public query endpoint and need no browser. [`sources/powerbi_query_api.md`](../sources/powerbi_query_api.md) describes it.
- **Python scripts:** pandas, numpy, and pdfplumber. `extract_housing_cooling_types.py`, `extract_reuters_msr.py`, and `index_reuters_heat_pages.py` also need `tesseract`. See [`buildings/heights/README.md`](buildings/heights/README.md) for LiDAR/NAIP spatial dependencies. The heat-log builders need only the standard library.
- **Working files** (large downloads, intermediate tables, checking lists) go in the gitignored `.cache/` folder at the repository root; deleting it only means the next run downloads or rebuilds them.
- **PDFs** aren't stored in the repository. Download them into the `sources/` folder the topic README names, then run the extractor.

## Running

Run every script from the repository root:

```
node scrapers/population/fetch_cdcr_demographics.js
python3 scrapers/population/extract_tpop1.py
python3 scrapers/facilities_summary/build_cdcr_facilities.py
```

The heat logs build in this order. The first step reads the transcription's working files, which aren't in the repository; the rest start from the published raw tables.

```
python3 scrapers/heat/heat_plan_2024/build_heat_log_raw.py
python3 scrapers/heat/heat_plan_2024/locations/build_lookup.py
python3 scrapers/heat/heat_plan_2024/locations/build_locations.py
python3 scrapers/heat/heat_plan_2024/build_heat_log_clean.py indoor
python3 scrapers/heat/heat_plan_2024/locations/check_locations.py
```

`build_heat_log_clean.py` builds one folder at a time: `indoor`, `ac-outage`, `activations`, `outdoor-locations` (after `indoor`) or `outdoor-readings` (after `outdoor-locations`). `medical` builds the medical heat-form tables. `heat_form_name_check.py` fails a build when a published heat-form table names a person; it needs the gitignored name list and skips without it.

`heat/monitoring/check_temperature_log_statements.py` checks `data/heat/monitoring/temperature_log_statements.csv` and `temperature_log_statement_units.csv`: run it after editing either table or rebuilding `data/buildings/locations/`.

`heat/monitoring/build_spot_readings.py` builds `data/heat/monitoring/spot_readings/clean.csv` from `raw.csv` and `locations.csv` in the same folder: run it after editing either one or rebuilding `data/buildings/locations/`.

`buildings/build_places.py` uses `build_buildings.py` to read the building inventory.

After updating any table the main table uses, rerun `scrapers/facilities_summary/build_cdcr_facilities.py`. Some scrapers have a `LATEST_YEAR`, `FISCAL_YEAR`, or file list near the top of the script to change at refresh.
