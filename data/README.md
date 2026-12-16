# Data

Each folder covers one topic and has its own README with file coverage, field definitions, and sources.

## Conventions

- **Time series** are long: one row per period and measure or group. `month` is `YYYY-MM`.
- **Institutions** are identified by `cdcr_code`, with the name as published beside it wherever possible. `cdcr_code` is blank for places that aren't CDCR institutions. [`institutions.csv`](institutions.csv) lists the codes, FEMA facility IDs, and the alias codes sources use.
- **Source wording** stays in `_as_stated` columns (`_as_written` for handwritten logs). Source identifiers are kept as entered, and normalized keys go in separate columns.
- **Numbers** are stored without commas or `%` and `$` signs. Blanks stay blank and aren't converted to 0.
- **Suppressed values** stay as published (`*`, `**`) unless a table's README says otherwise.
- **Basis columns** (`basis`, `*_basis`, `*_source`) say `written` when a source states the value and start with `inferred_` when it was inferred. Each README defines its keys.

## How data is joined

- [`facilities_summary/`](facilities_summary/) summarizes the other folders, one row per institution, and is built by `scrapers/facilities_summary/build_cdcr_facilities.py`.
- Tables with a `cdcr_code` or `institution` column join on institution code.
- [`buildings/locations/`](buildings/locations/) links facilities (`facility_key`), housing units (`unit_key`), buildings (`place_key`), parts of buildings (`part_key`) and sets of identical buildings (`set_key`). `unit_links.csv` joins units to buildings; `footprint_places.csv` and `footprint_sets.csv` join buildings to `footprint_id` in `buildings/building_heights.csv`.
- `heat/cooling/housing_cooling_equipment_2024.csv` joins buildings on `place_key`; `buildings/locations/place_cooling_types.csv` gives one cooling type per `place_key`, with dates where the type changed, or per `unit_key` for a housing unit typed on its own: join on `unit_key` first, then on `place_key` where it is not blank. Condition ratings join on `cdcr_code` and `system`.
- The cleaned heat logs in [`heat/heat_plan_2024/`](heat/heat_plan_2024/) carry `facility_key`, `unit_key` and `place_key` from `buildings/locations/`. Within a log folder, raw readings, cleaned readings, `pages.csv` and `locations.csv` join on `package` and `page`, plus the location as written (`housing_unit_as_written` or `location_as_written`) where a page has more than one.

## Revisions

CDCR changes some published values later. A refresh replaces the old value with the current one. These revisions have been seen so far:

| Series | Refreshes compared | What changed |
| :--- | :--- | :--- |
| Average sentence | Apr and Nov 2026 | 16 of 86 values, most by 1–2 months, for months back to Jul 2023 |
| SB 601 contraband | Mar and Nov 2026 | 516 quantities for Oct 2024 – Apr 2025 fell, most by half |

## Verification flags

`verification_flags.csv` lists values in these tables that conflict with the source's own totals or with other sources, with the evidence on each side and what would resolve it. Values are left as transcribed if conflicts are found.
