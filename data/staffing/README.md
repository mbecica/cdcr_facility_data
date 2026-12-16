# Staffing

Active state employee counts for CDCR institutions from the State Controller's Office (SCO). Regional offices, training academies, parole, and administrative units aren't included.

## Files

| File | One row is | Coverage | Source |
| :--- | :--- | :--- | :--- |
| `sco_staffing.csv` | A report and SCO facility line: full-time, part-time, intermittent, indeterminate, and total employees | 8 reports, Apr 2021 – Feb 2026 | SCO, Active State Employees by Department |
| `sco_staffing_avg.csv` | An institution and SCO facility line, averaged across the year's reports | 3 reports, 2025 | Built from `sco_staffing.csv` |

## Fields

| File | Column | Meaning |
| :--- | :--- | :--- |
| Both | `sco_facility_name` | The facility line as SCO prints it. Prison Industry Authority (PIA) sub-entries are separate lines ending in `- PIA`; PIA workers are incarcerated people. |
| `sco_staffing_avg.csv` | `is_pia`, `is_cchcs` | `True` for PIA lines and for CCHCS lines. |
| | `n_snapshots` | How many of the year's reports the line appears in. |

## Provenance

| Table | Source | Script and inputs | Covered through |
| :--- | :--- | :--- | :--- |
| `sco_staffing` | SCO reports, through the Wayback Machine | `scrapers/staffing/extract_sco_staffing.py`; PDFs in `sources/cdcr_staffing/` | Feb 2026 |
| `sco_staffing_avg` | `sco_staffing.csv` | `scrapers/staffing/build_sco_staffing_avg.py` | 2025 |

## References

California State Controller's Office. (2021–2026). *Active State Employees by Department*. Retrieved through the Internet Archive Wayback Machine.
