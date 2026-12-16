# Operations

SB 601 reporting, grievances, violent incidents, and restricted housing.

## Files

| File | One row is | Coverage | Source |
| :--- | :--- | :--- | :--- |
| `sb601_operations.csv` | An institution, month, and metric: lockdowns and modified programs, deaths, overtime, use of force, budget and expenditures | Jan 2019 – Jun 2026 | SB 601 dashboard |
| `sb601_programs.csv` | An institution, month, and metric: program enrollment and capacity, contraband, housing, positions, and sick leave | Jan 2020 – Jun 2026 | SB 601 dashboard |
| `sb601_grievances.csv` | An institution, report date, and metric: grievance and appeal claims | Jan 2020 – Jun 2026 | SB 601 dashboard and open data |
| `cdcr_violent_incidents_by_facility.csv` | An institution and month: violent incidents by category | Jan 2021 – Dec 2025 | CompStat and public incident reports |
| `restricted_housing.csv` | An institution and month: restricted housing population and share | Dec 2024 – Feb 2026 | STA429 monthly reports |

## Fields

| File | Column | Meaning |
| :--- | :--- | :--- |
| `sb601_programs.csv` | `category` | Contraband rows start in Jul 2024. |
| `sb601_grievances.csv` | `value` | Counts are claims; one grievance can contain several claims. The counting rules in `sources/sb601_open_data/` define each metric. |
| | `source` | `dashboard` for every month the dashboard covers (Jul 2021 on, plus a few Jan 2021 values), `open_data` for Jan 2020 – Jun 2021. |
| | `institution`, `report_date`, `month` | Institution and report date as published; `month` puts a report date that isn't the month's last day with the rest of that month. |
| `cdcr_violent_incidents_by_facility.csv` | `violent_incidents` | Incidents, not people involved: assault and battery on staff or non-incarcerated people, assault and battery on incarcerated people, cell extractions, fighting, and riots. Where reports overlap, the most recent is used. |
| | `inmate_on_inmate`, `staff_involved` | The two parts of `violent_incidents`. |
| `restricted_housing.csv` | `month` | The month whose last day the report gives (the month before the report). |

## Provenance

| Table | Source | Script and inputs | Covered through |
| :--- | :--- | :--- | :--- |
| `sb601_operations` | [SB 601 dashboard](https://app.powerbigov.us/view?r=eyJrIjoiYzlkM2RiNWEtZDRjMi00ODllLTg2YzEtZjYyM2MwMjA5NmQ0IiwidCI6IjA2NjI0NzdkLWZhMGMtNDU1Ni1hOGY1LWMzYmM2MmFhMGQ5YyJ9&pageName=5a926528bbf7e48d60c2) | `scrapers/operations/fetch_sb601_tables.py` | Jun 2026 |
| `sb601_programs` | Same | `scrapers/operations/fetch_sb601_tables.py` | Jun 2026 |
| `sb601_grievances` | Same, and [SB 601 open data](https://data.ca.gov/dataset/sb601-reporting) | `scrapers/operations/fetch_sb601_grievances.py`; download in `sources/sb601_open_data/` | Jun 2026 |
| `cdcr_violent_incidents_by_facility` | CompStat and public incident reports | `scrapers/operations/extract_violent_incidents.py`; PDFs in `sources/cdcr_incidents/` | Dec 2025 |
| `restricted_housing` | STA429 monthly reports | `scrapers/operations/extract_restricted_housing.py`; PDFs in `sources/restricted_housing/` | Feb 2026 |

## References

California Department of Corrections and Rehabilitation. (2026). *SB 601 Programs Dashboard* [Interactive dashboard]. https://app.powerbigov.us/view?r=eyJrIjoiYzlkM2RiNWEtZDRjMi00ODllLTg2YzEtZjYyM2MwMjA5NmQ0IiwidCI6IjA2NjI0NzdkLWZhMGMtNDU1Ni1hOGY1LWMzYmM2MmFhMGQ5YyJ9&pageName=5a926528bbf7e48d60c2

California Department of Corrections and Rehabilitation. (2024). *SB601 Reporting* [Dataset, data through June 2024]. California Open Data Portal. https://data.ca.gov/dataset/sb601-reporting

California Department of Corrections and Rehabilitation. (2021–2025). *CompStat Incident Report* and *Incident Report – Public*.

California Department of Corrections and Rehabilitation. (2024–2026). *Restricted Housing Monthly Report (STA429)*. Office of Research.
