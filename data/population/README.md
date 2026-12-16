# Population

Population counts, capacity, demographics, sentences, and returns to prison.

## Files

| File | One row is | Coverage | Source |
| :--- | :--- | :--- | :--- |
| `tpop1_institutions.csv` | An institution section in a monthly report: population, design capacity, percent occupied, staffed capacity | Jan 2015 – Mar 2026 | TPOP-1 reports |
| `tpop1_summary.csv` | A line in a report's system-wide table | Jan 2015 – Mar 2026 | TPOP-1 reports |
| `tpop1_weekly_institutions.csv` | An institution section in a weekly report: population, design capacity, percent occupied, staffed capacity | Jan 2015 – Dec 2018, 208 weeks | TPOP-1 reports |
| `tpop1_weekly_summary.csv` | A line in a weekly report's system-wide table | Jan 2015 – Dec 2018, 208 weeks | TPOP-1 reports |
| `cdcr_population_by_location.csv` | A location and month: in-custody count | Jan 2023 – Oct 2026 | Population Data Points dashboard |
| `cdcr_in-custody-age.csv`, `-gender`, `-race`, `-ethnicity`, `-countryofbirth`, `-controllingcounty` | A month, location, and demographic group: in-custody count | Jan 2023 – Oct 2026 | Population Data Points dashboard |
| `cdcr_avg_sentence_by_admission.csv` | A month and admission type: average sentence in months | Jan 2023 – Oct 2026 | Population Data Points dashboard |
| `cdcr_recidivism_los.csv` | A release cohort and length of stay: three-year return rate | FY 2008-09 – 2020-21 | Adult Recidivism dashboard |

## Fields

| File | Column | Meaning |
| :--- | :--- | :--- |
| `tpop1_institutions.csv` | `report_date` | For 2015–2018, when only weekly reports exist, the last report of each month. The weekly tables have every report. |
| `tpop1_*institutions.csv` | `institution_name` | As printed: full names from 2018 on, short names in 2015–2017. |
| | `gender` | Tells apart the male and female sections of an institution that has both; blank from Nov 2021, when reports stopped having gendered sections. |
| `tpop1_*summary.csv` | `change_last_period` | Change since last month in monthly reports, since last week in 2018 weekly reports, and year over year in 2015–2017 reports, where `change_last_year` is blank. |
| | `row_label`, `row_label_as_stated` | One label for each line across years, and the label as printed. |
| `cdcr_in-custody-*.csv` | `population` | `*` (under 10) and `**` (under 50) as published; blank means zero, as the dashboard states. |
| `cdcr_population_by_location.csv` | `in_custody` | Blank for counts under 10. |

## Provenance

| Table | Source | Script and inputs | Covered through |
| :--- | :--- | :--- | :--- |
| `tpop1_*` | [Population reports](https://www.cdcr.ca.gov/research/population-reports-2/) | `scrapers/population/extract_tpop1.py`; monthly PDFs in `sources/cdcr_population_pdfs/`, 2015–2018 weekly in `tpop_weekly/` | Mar 2026; weekly Dec 2018 |
| `cdcr_population_by_location` | [Population Data Points](https://app.powerbigov.us/view?r=eyJrIjoiN2RjZmFjNzItMzI0Ni00M2IwLWJmZjgtNDgyMjUyMjVhOWMwIiwidCI6IjA2NjI0NzdkLWZhMGMtNDU1Ni1hOGY1LWMzYmM2MmFhMGQ5YyJ9&pageName=6eb2cf1a956ed8b180cb) | `scrapers/population/fetch_cdcr_population.js` | Oct 2026 |
| `cdcr_in-custody-*` | Same | `scrapers/population/fetch_cdcr_demographics.js` | Oct 2026 |
| `cdcr_avg_sentence_by_admission` | Same | `scrapers/population/fetch_cdcr_avg_sentence.js` | Oct 2026 |
| `cdcr_recidivism_los` | [Adult Recidivism dashboard](https://app.powerbigov.us/view?r=eyJrIjoiNmRjOTkwMWEtYmVkMy00MTA1LWIxZDYtYzg4OTIzYjkxNTRlIiwidCI6IjA2NjI0NzdkLWZhMGMtNDU1Ni1hOGY1LWMzYmM2MmFhMGQ5YyJ9) | `scrapers/population/fetch_cdcr_recidivism_los.py` | FY 2020-21 cohort |

## References

California Department of Corrections and Rehabilitation. (2015–2026). *Monthly Total Population Report (TPOP-1)*. Office of Research. https://www.cdcr.ca.gov/research/population-reports-2/

California Department of Corrections and Rehabilitation. (2026). *Population Data Points* [Dashboard]. Office of Research.
