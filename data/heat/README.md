# Heat

This folder has data on heat and cooling in CDCR prisons, gathered from several sources. The `cooling/` tables digitize tables CDCR published, in its Air Cooling report and a *Plata* court exhibit, and collect cooling conditions described in court filings. The `monitoring/` tables collect Heat Plan findings and counts from *Coleman* monitoring reports and Receiver audits, and statements in those reports, *Plata* filings and an OIG audit about how temperatures were measured and recorded. `heat_plan_2024/` transcribes CDCR's 2024 Heat Plan records, released to Reuters. The 2024 records have their own README in [`heat_plan_2024/`](heat_plan_2024/).

## Files

| File | Description | Coverage | Source |
| :--- | :--- | :--- | :--- |
| `cooling/air_cooling_infrastructure_dec2025.csv` | Housing units by cooling type. One row is an institution. | Dec 2025 | CDCR Air Cooling Pilot Supplemental Report, Jan 2026, Table 2 |
| `cooling/air_cooling_housing_units_dec2025.csv` | Housing units by design type. One row is an institution. | Dec 2025 | CDCR Air Cooling Pilot Supplemental Report, Table 1 |
| `cooling/CDCR_indoor_78f_days_2025.csv` | Days with indoor temperatures above 78°F. One row is an institution. | May–Oct 2025 | CDCR Air Cooling Pilot Supplemental Report, Table 1 |
| `cooling/housing_cooling_equipment_2024.csv` | Cooling and ventilation equipment in housing buildings. One row is a piece of equipment. | Aug 2024 | CDCR table filed as *Plata* ECF 3952-1, Exhibit E |
| `cooling/cooling_observations.csv` | Cooling as stated or observed in housing units, health care units and program spaces. One row is a space. | 2024 tours, stated in 2025–2026 filings | *Coleman* ECF 8558, *Plata* ECF 4013 |
| `monitoring/coleman_heat_plan_findings.csv` | Compliance findings on the Heat Plan. One row is a report, institution and Heat Plan area. | Heat seasons 2015–2025, audits to May 2026 | *Coleman* monitoring reports and Receiver audits |
| `monitoring/coleman_heat_plan_counts.csv` | Counts of heat alerts, illnesses and training. One row is a report, institution, period and measure. | Oct 2015–May 2026 | *Coleman* monitoring reports, CDCR and *Plata* ECF 4013 |
| `monitoring/temperature_log_statements.csv` | Statements about how temperatures were measured or recorded: how logs are kept, and problems found with thermometers, their placement and the entries. One row is a statement in one document; a finding repeated in a later filing is a second row. | 2018–2026 reports, mostly on the 2024 heat season | *Coleman* monitoring reports and filings, Receiver CQIT audits, *Plata* filings, OIG audit 24-02 |
| `monitoring/temperature_log_statement_units.csv` | The housing units, buildings and facilities each statement names, and the dates it covers. One row is a statement, place and date span. | 2016–2025, mostly 2024 | `temperature_log_statements.csv`, `data/buildings/locations/` |
| `monitoring/spot_readings/raw.csv` | Temperatures taken or reported outside CDCR's logs, by court monitors, plaintiffs' counsel or class members, as the filings behind `temperature_log_statements.csv` quote them. One row is a reading as a filing gives it. | Jul–Aug 2024 | *Coleman* ECF 8558 and 8558-1 |
| `monitoring/spot_readings/locations.csv` | The housing unit or building each reading's place links to. One row is a report, page and place as written. | Jul–Aug 2024 | `spot_readings/raw.csv`, `data/buildings/locations/` |
| `monitoring/spot_readings/clean.csv` | The readings in the columns of the indoor heat-plan log's clean tables, to set beside CDCR's log for the same unit, date and time. One row is a reading. | Jul–Aug 2024 | `spot_readings/raw.csv` and `locations.csv` |
| `heat_plan_2024/` | CDCR's 2024 Heat Plan records; see its README. | May–Oct 2024 | Reuters packages of CDCR's 2024 Heat Plan records |

The Air Cooling report tables are transcribed as printed; `../verification_flags.csv` lists values that conflict with the report's totals or other sources.

## Fields

| File | Column | Meaning |
| :--- | :--- | :--- |
| `housing_cooling_equipment_2024.csv` | `building` | CDCR's building ID as printed; many don't match the state property inventory. |
| | `place_key` | The building in `data/buildings/locations/places.csv`. |
| | `type_of_cooling` | As printed: ventilation without cooling (air supplied with no cooling), refrigeration cooling (air passed over chilled coils) or evaporation cooling (air passed over a water-soaked medium). A building can have several rows and more than one type. |
| | `cooling_type` | `mechanical`, `evaporative` or `ventilation only`; `note` gives CDCR's later corrections. |
| | `ocr_check` | `passes agree`, or `passes differed; checked against image`. |
| `cooling_observations.csv` | `cooling_as_stated`, `cooling_type` | The source's words, and `mechanical`, `evaporative` or `none`. |
| | `space` | `housing`, `health_care` (may also be counted as housing in the Air Cooling report), `custody`, `recreation` or `other`. |
| | `basis` | `observed` by monitors, `staff_report`, `patient_report`, or `stated` with no attribution. |
| | `observed` | The tour date or dates. |
| `coleman_heat_plan_findings.csv` | `area` | The Heat Plan area, such as `indoor_temperature_logs` or `local_operating_procedure`. `heat_plan` is a finding on the plan as a whole; `temperature_logs` covers logs the text doesn't call indoor or outdoor; `overall_opening` and `overall_conclusion` open and close an institution summary. |
| | `finding` | `compliant`, `not_compliant`, `unable_to_report`, or the report's own word (`strength`, `concern`, `adequate`). |
| `coleman_heat_plan_counts.csv` | `period_start`, `period_end` | The months the count covers, often only those reviewed before a tour. |
| | `measure`, `group` | What is counted, such as `stage_i_alerts` or `training_completed`, and for whom (`custody`, `nurses`); `group` is blank for all. |
| | `value` | The count; blank where the report describes the event without one. |
| | `recorded_in` | The CDCR record the count comes from, `not_stated`, or `cqit_indicator` (Receiver audit indicator). Where monitors and a Summary Report give different counts for a month, both are rows. |
| | `scope` | `institution`, `statewide`, `PIP`, `MHSDS` or `non-MHSDS` where the report says; else blank. |
| `temperature_log_statements.csv` | `statement_id` | `TLS-` and a number. Ids are never renumbered; new rows get the next number. |
| | `log_type` | `indoor`, `outdoor`, `both`, `summary` (monthly Summary Reports and alert records) or `sensor` (electronic sensors). |
| | `category` | `method` (how logs are kept, or a check that found no problem); a problem with the `thermometer`, its `placement` or which reading is logged, `missing_entries`, `not_read_at_time` (entries or signatures not made when the reading was taken) or `records_disagree` (logs, Summary Reports and alert records); or `policy_response` (CDCR objections, recommendations, electronic sensors). Every category but `method` and `policy_response` reports a problem. |
| | `subcategories` | Topic tags joined with `;`, such as `thermometer_location`, `thermometer_count`, `reading_selection`, `signoff` (the signature, not the temperature) or `batch_filled` (readings written in one sitting). Blank for `policy_response`. |
| | `restates` | The `statement_id`s of other statements this one repeats, quotes, cites or disputes; a shorter or earlier account points at the fuller one. Leave these rows out to count each finding once. |
| | `statement` | The statement in plain words, adding context from the surrounding passage when necessary. |
| | `period_as_stated` | The time the statement covers, as the source gives it. |
| | `cdcr_code` | `ALL` for statewide statements; several codes are joined with `;`; blank where the source doesn't name the prison. `unit_as_stated` keeps the source's code. |
| `temperature_log_statement_units.csv` | `unit_as_written`, `section_as_written` | The place as the statement writes it (a unit, building or facility). Not the same as `unit_as_stated` in the statements table, which is the prison. |
| | `target_key`, `target_table` | The place in `data/buildings/locations/`: `housing_units`, `places` (a building) or `facilities`. |
| | `relation` | `named` (the statement is about this place), `one_of_these` (about one of the statement's rows with this relation, not all of them) or `all_of_these` (a group of units, such as a program's units). |
| | `unit_basis` | `written` (the source names the place), or `inferred_program`, `inferred_name` or `inferred_only_record` when another source or record supplies the match. |
| | `date_from`, `date_to`, `date_basis` | The dates the statement covers. `written` when the source gives them; `inferred_site_visit` for what monitors saw on a visit, dated with the visit days, or from an earlier date the same passage gives (for a log, when it was seen, not the day an entry was missed); `inferred_report_period` for findings over a review period, or bounded by the date of the document that reports them (such as a grievance's filing date); `inferred_season` for a season (summer = May 1 to Aug 31). Days that aren't consecutive are separate rows. |
| All three `monitoring/` files | `report`, `page`, `quote` | The report, its PDF page, and the text each value comes from, checked against the PDF. `cdcr_code` is `ALL` for statewide rows. |

## Provenance

| File | Source | Script and inputs | Covered through |
| :--- | :--- | :--- | :--- |
| `cooling/air_cooling_*.csv`, `cooling/CDCR_indoor_78f_days_2025.csv` | [Air Cooling report](https://www.cdcr.ca.gov/fpcm/wp-content/uploads/sites/184/2026/02/Air_Cooling_Document_for_Legislature.pdf) | Transcribed by hand | Dec 2025 |
| `cooling/housing_cooling_equipment_2024.csv` | [Plata ECF 3952-1](https://storage.courtlistener.com/recap/gov.uscourts.cand.76/gov.uscourts.cand.76.3952.1.pdf) | `scrapers/heat/cooling/extract_housing_cooling_types.py`, needs `tesseract`; PDF in `sources/heat_cooling/`; `scrapers/buildings/link_cooling_places.py` adds `place_key` | Aug 2024 |
| `cooling/cooling_observations.csv` | *Coleman* ECF 8558, *Plata* ECF 4013 | Transcribed by hand | May 2026 |
| `monitoring/coleman_heat_plan_*.csv` | [Coleman docket](https://www.courtlistener.com/docket/4161512/pc-coleman-v-newsom/), [CCHCS reports](https://cchcs.ca.gov/reports/) | `scrapers/heat/monitoring/extract_coleman_heat.py`; PDFs in `sources/heat_cooling/` | May 2026 |
| `monitoring/temperature_log_statements.csv` | Coleman and Plata dockets, CCHCS reports, OIG audit 24-02 | Extracted with AI assistance from the PDFs in `sources/heat_cooling/` (Dec 2026); every quote checked against its PDF page, by script and by hand | Sept 2026 |
| `monitoring/temperature_log_statement_units.csv` | The statements, `data/buildings/locations/` | Linked by hand (Dec 2026); `scrapers/heat/monitoring/check_temperature_log_statements.py` checks both tables | Sept 2026 |
| `monitoring/spot_readings/*.csv` | *Coleman* ECF 8558 and 8558-1 | `raw.csv` and `locations.csv` transcribed from the filings (Dec 2026); `scrapers/heat/monitoring/build_spot_readings.py` builds `clean.csv` | Aug 2024 |

## References

California Department of Corrections and Rehabilitation. (2026, January). *Air Cooling Pilot Program Supplemental Report*. https://www.cdcr.ca.gov/fpcm/wp-content/uploads/sites/184/2026/02/Air_Cooling_Document_for_Legislature.pdf

California Department of Corrections and Rehabilitation. (2025, June). *Climate and the Impact on CDCR: Air Cooling Infrastructure/Needs at Institutions Statewide* [also filed as Exhibit F to Plata ECF 3984-1]. https://www.cdcr.ca.gov/green/wp-content/uploads/sites/176/2025/06/Climate-and-the-Impact-on-CDCR.pdf

Coleman v. Newsom, No. 2:90-cv-0520 KJM SCR (E.D. Cal.). (2018–2024). *Special Master's 27th–30th Round Monitoring Reports* (ECF Nos. 5779, 7074, 7555, 7715, 7716, 7833, 8095, 8359). https://storage.courtlistener.com/recap/gov.uscourts.caed.83056/gov.uscourts.caed.83056.{ECF}.0.pdf

Coleman v. Newsom, No. 2:90-cv-0520 KJM SCR (E.D. Cal.). (2025, December 18). *Special Master's Thirty-First Round Monitoring Report – Part B*, Appendix A: *Institutional Summaries* (ECF No. 8838-1). https://storage.courtlistener.com/recap/gov.uscourts.caed.83056/gov.uscourts.caed.83056.8838.1.pdf

Coleman v. Newsom, No. 2:90-cv-0520 KJM SCR (E.D. Cal.). (2025, February 28). *Special Master's Thirty-First Round Focused Heat Plan Monitoring Report* (ECF No. 8558). https://storage.courtlistener.com/recap/gov.uscourts.caed.83056/gov.uscourts.caed.83056.8558.0.pdf

Coleman v. Newsom, No. 2:90-cv-0520 KJM SCR (E.D. Cal.). (2026). *Continuous Quality Improvement Reports* [Receiver's Compliance Team, Statewide Mental Health Program; CCI, CCWF, CHCF, CIW, CTF, FSP, KVSP, MCSP, NKSP, PBSP, PVSP, RJD, SCC, SOL; review periods Aug 2025 – May 2026]. https://cchcs.ca.gov/reports/

Plata v. Newsom, No. 4:01-cv-01351-JST (N.D. Cal.). (2025, March 10). *Joint Case Management Conference Statement, Exhibits* (ECF No. 3952-1), Exhibit E, Attachment B: *CDCR Housing Unit Cooling Types by Institution* (dated August 22, 2024). https://storage.courtlistener.com/recap/gov.uscourts.cand.76/gov.uscourts.cand.76.3952.1.pdf

Plata v. Newsom, No. 4:01-cv-01351-JST (N.D. Cal.). (2025, June 10). *Joint Case Management Conference Statement [Corrected], Exhibits* (ECF No. 3968-1). https://storage.courtlistener.com/recap/gov.uscourts.cand.76/gov.uscourts.cand.76.3968.1.pdf

Plata v. Newsom, No. 4:01-cv-01351-JST (N.D. Cal.). (2026, May 26). *Joint Case Management Conference Statement* (ECF No. 4013). https://storage.courtlistener.com/recap/gov.uscourts.cand.76/gov.uscourts.cand.76.4013.0.pdf

Plata v. Newsom, No. 4:01-cv-01351-JST (N.D. Cal.). (2026, May 26). *Joint Case Management Conference Statement, Exhibits* (ECF No. 4013-1). https://storage.courtlistener.com/recap/gov.uscourts.cand.76/gov.uscourts.cand.76.4013.1.pdf

Raychaudhuri, D., Farley, C., Hartman, T., & Arranz, A. (2025, July 30). *Scorching cells: How heat threatens lives in America's prisons*. Reuters. https://www.reuters.com/graphics/USA-TEMPERATURE/PRISONS/jnpwbejwlvw/ [CDCR's housing cooling table and CDCR's June 27, 2025 clarification email, as released by Reuters]
