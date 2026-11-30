# CDCR Facility Data

The California Department of Corrections and Rehabilitation (CDCR) releases most of its data within PDFs, as Power BI dashboards without export options, or scattered across Public Records Act responses. This repository makes that data available as CSVs, along with related data from California Correctional Health Care Services (CCHCS), the State Controller's Office, the Department of General Services, and federal court filings.

## Data

| Folder | Contents | Years covered |
| :--- | :--- | :--- |
| [`data/facilities_summary/`](data/facilities_summary/) | One row per adult institution, summarizing the other tables for the latest complete year | 2025 |
| [`data/population/`](data/population/) | Population, capacity, demographics, sentences, and returns to prison | 2015–2026; return cohorts FY 2008-09 to 2020-21 |
| [`data/health_care/`](data/health_care/) | Health risk, staffing vacancies, costs, and hospital send-outs by institution; system-wide mortality | 2017–2026; mortality 2006–2024 |
| [`data/mental_health_beds/`](data/mental_health_beds/) | Inpatient and crisis bed census, waitlists, bed need, and programs by facility | 2014–2026; forecasts to 2030 |
| [`data/operations/`](data/operations/) | SB 601 reporting, grievances, violent incidents, and restricted housing | 2019–2026 |
| [`data/staffing/`](data/staffing/) | Active state employees by facility | 2021–2026 |
| [`data/buildings/`](data/buildings/) | Capital projects, condition ratings, property inventory, and building mentions | 2020–2026 |
| [`data/heat/`](data/heat/) | Cooling infrastructure and court monitoring of the Heat Plan | 2015–2026 |
| [`data/heat/heat_plan_2024/`](data/heat/heat_plan_2024/) | CDCR's 2024 Heat Plan monthly summaries, a page index, and indoor temperature logs transcribed from the page images, raw and cleaned | May–Oct 2024 |

Coverage varies by table within each folder; each folder's README provides specifics of the fields and sources. [`data/README.md`](data/README.md) describes the conventions the tables share.

`sources/` holds raw inputs; most pdfs are too large to maintain on github so they are not in this repo, but they are described and available as public data sources. `scrapers/` is the code that scrapes pdfs or online dashboards and produces the tables in `data/`.

## Identifiers

`cdcr_code` identifies an institution in every table and is blank for locations that aren't CDCR institutions. Names as the source published them stay in `_as_stated` columns. [`data/institutions.csv`](data/institutions.csv) lists each code with its FEMA facility ID and the other codes sources use for it.

## License and citation

Code is MIT and data is CC BY 4.0; see [LICENSE.md](LICENSE.md). The license covers this project's compilation, cleaning, and transcriptions, not the underlying figures, which are public records. Please credit the original agency as well.

Becica, M. (2026). *CDCR Facility Data* [Data set]. GitHub. https://github.com/mbecica/cdcr_facility_data
