# Sources

Raw inputs to the tables in `data/`, as published. Most are large PDFs and aren't stored in this repository; each topic README in `data/` links to the source and names the folder it goes in.

[`powerbi_query_api.md`](powerbi_query_api.md) describes how to read CDCR's Power BI dashboards through their query endpoint, without a browser.

## In this repository

| Folder | Contents |
| :--- | :--- |
| `sb601_open_data/` | The SB 601 data download, data dictionary and counting rules from [data.ca.gov](https://data.ca.gov/dataset/sb601-reporting) |
| `imagery/naip_2024_rgb/` | 2024 USDA NAIP aerial images of the 34 adult institutions, each clipped to the prison boundary plus 300 m and compressed, used by [`scrapers/buildings/heights/`](../scrapers/buildings/heights/README.md) |
| `openstreetmap/` | `osm_cdcr_buildings.csv`: OpenStreetMap buildings inside the prison boundaries, as downloaded; their names link footprints to places in `data/buildings/locations/` |

## Not in this repository

Download these from the links in the README named for each folder.

| Folder | Contents | README |
| :--- | :--- | :--- |
| `cdcr_population_pdfs/` | Monthly (TPOP-1) and weekly population reports | [`data/population/`](../data/population/README.md) |
| `cdcr_incidents/` | Incident and COMPSTAT reports | [`data/operations/`](../data/operations/README.md) |
| `restricted_housing/` | Monthly restricted housing reports (STA429) | [`data/operations/`](../data/operations/README.md) |
| `cdcr_staffing/` | Active state employees by department | [`data/staffing/`](../data/staffing/README.md) |
| `specialized_beds/` | PIP census, PIP waitlist and MHCB court reports | [`data/mental_health_beds/`](../data/mental_health_beds/README.md) |
| `cdcr_facilities_planning/` | Master Plan Annual Reports and appendices, Capital Outlay Quarterly Reports, the Infrastructure Master Plan and other planning documents | [`data/buildings/`](../data/buildings/README.md) |
| `cdcr_web/` | Saved CDCR facility locator pages | [`data/buildings/`](../data/buildings/README.md) |
| `prea/` | PREA audit reports | [`data/buildings/`](../data/buildings/README.md) |
| `heat_cooling/` | *Coleman* and *Plata* filings, OIG and legislative documents on heat and cooling | [`data/heat/`](../data/heat/README.md), [`data/buildings/`](../data/buildings/README.md) |
| `reuters_heat_records/` | Reuters packages of CDCR's 2024 Heat Plan records | [`data/heat/heat_plan_2024/`](../data/heat/heat_plan_2024/README.md) |
