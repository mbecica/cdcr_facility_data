# 2024 Heat Plan records

Tables from CDCR's 2024 Heat Plan monthly packages, May–October, were released under the California Public Records Act to Reuters and published with "[Scorching cells](https://www.reuters.com/graphics/USA-TEMPERATURE/PRISONS/jnpwbejwlvw/)" (July 2025, [Reuters methodology](https://talkingbiznews.com/media-news/how-reuters-collected-data-for-a-story/)). There are 189 packages and 28,651 scanned pages. Reuters counted 20,326 pages as indoor temperature records, extracted them with Gemini 2.5 Pro, cleaned them by hand and kept June–August 2024 ([prison-heat-records](https://github.com/reuters-graphics/prison-heat-records)). The story used them to chart daily indoor temperatures at 29 California prisons that summer, many regularly above 80°F.

This dataset covers more of the release: all 189 packages, every month, the monthly summary reports, and indoor and outdoor temperature logs. It also records where each reading was taken, so indoor temperatures can be mapped to buildings.

The data files published here cover: CDCR's monthly heat day summary reports, the handwritten indoor and outdoor temperature readings transcribed from the inside and outside temperature logs (the standard CDCR 2031 and 2030 forms and institutions' own forms), the Stage I activations written on the outside logs, and an index of every page. The indoor tables have 1,096,822 cells from 22,525 pages at 30 institutions, 971,854 of them with a reading. The outdoor tables have 143,554 cells from 3,212 pages at 32 institutions, 135,663 of them with a reading, and 3,403 activation entries.

The temperature logs are published at two levels:

1. Raw readings: the temperature, date and location strings as read from each page.
2. Cleaned readings: duplicates and clear errors removed, and each location linked to a facility, building, unit or room in the building dataset.

## Methods: transcription

The page images were first transcribed by two AI models from different families, Gemini and Claude Sonnet, working independently; a third model, Claude Opus, settled the cells where the two scans differed. Then a random 5% sample of pages plus every reading near the Heat Plan's 90°F and 95°F thresholds were tested by Claude Opus. A person then manually reviewed disputed or priority readings: cells near a stage threshold that the context of surrounding temperatures couldn't determine, dates that didn't fit the calendar or the page's week, and location strings that didn't match the pattern of pages around them. In all, 95% of readings were read by at least two readers. The researcher decided 1,531 temperature readings (0.16%) and 3,380 dates (0.35%), and 7,827 locations (0.81%). Dates and locations had their own checks, described below. The transcription ran from October to December 2026.

### Python libraries and models

AI models read page images prepared by Python 3.13 scripts. Poppler's `pdftoppm` (26.11) rendered each PDF page as an image; Tesseract OCR (5.5.2) turned upside-down pages upright and found the printed times on each grid so day-blocks could be cropped; and Pillow (13.0) and NumPy (2.5) cut and zoomed the crops.

These AI models read the temperatures, dates and locations:

| Role | Model | How it ran |
| :-- | :-- | :-- |
| First reader; blind re-reads of locations | Gemini 4 Argon (`gemini-4-argon-low`) | Antigravity CLI 1.5.12, 3-page image strips per call |
| Second first reader; blind re-reads of locations | Claude Sonnet 5.5 (`claude-sonnet-5-5`) | Claude Code subagents |
| First few reads to train the models, disputes (readings, dates and units), full re-reads, blind second reads, adjudication | Claude Opus 5.5 (`claude-opus-5-5`) | Claude Code subagents run by Claude Code workflows |

### Indoor Temperature readings

Pages were first identified by type in the page index, which sorted them by printed title. Each inside-log page was then transcribed in full by Gemini and by Claude Sonnet, neither seeing the other's output (see Models table above). A cell was accepted when both models gave the same value and marked it clear. Claude Opus decided the remaining cells from crops of the disputed day-blocks (one day's readings on a log sheet); pages where the two models disagreed on most cells or on the page layout were transcribed again in full.

Read alone, each model differed from the final value on 2.6–3.1% of cells; where the two agreed, 0.13% of values were later found wrong. A second check then compared the transcription with an independent read: a blind re-read of a random 5% of pages by Claude Opus for May, September and October, and Reuters' extraction of the same pages, made with Gemini 2.5 Pro, for June–August. Every difference was settled against a zoomed image of the cell. The second check changed 1.07% of cells on the random pages and 0.95% of the June–August cells Reuters also read.

CDCR's Heat Plan sets three stages of response: [Stage I when outdoor temperatures exceed 90°F, Stage II when indoor temperatures exceed 90°F and Stage III when they exceed 95°F](https://www.cdcr.ca.gov/family-resources/2022/09/02/cdcr-and-cchcs-extreme-heat-prevention-and-response-efforts). Readings near these thresholds got additional testing. Every reading of 88°F and above was checked again; where a cell could fall on either side of 90 or 95, the readings just before and after it on the same unit and day informed the decision, and a person's manual review decided the rest (527 of the 9,875 readings at or above 90°F); these cells are `adjudicated_by_context` and `researcher_review` in Scan Decision, with examples in Figure 1 below. A lone reading of 90°F or more that sat at least 10° above the readings on either side of it was treated as a misread tens digit: a 94 between an 84 and an 85, for example, was recorded as 84, and the original 94 was saved in the `alt_f` column.

Staff names, initials and signatures weren't transcribed.

### Outdoor temperature readings

Outdoor readings come from the CDCR 2030 Outside Temperature Record, which holds two days of hourly readings per page, and from CIW's Watch Commander heat alert checklists, which record the temperature at Tower I. The 10 readings written as "Outside" on CCI inside-log sheets are published with them. The same two models read every page blind, as with the indoor logs. Claude Opus decided the cells where they differed from a zoomed crop, and gave a fourth read to cells still in doubt.

Read alone, Gemini differed from the final value on 2.4% of readings and Claude Sonnet on 4.3%; where the two agreed, 0.19% of values were later changed. Every reading from 86°F to 93°F was re-read from a zoomed crop, even where the first two readers agreed. Where a cell could be read on either side of 90°F, the researcher decided it when it settled whether the institution reached 90°F that day; the others took the value nearer the readings in the hours before and after (`adjudicated_by_context`), with the other value in `alt_f`.

### Stage I activations

Stage I starts when the outdoor temperature reaches 90°F. Many CDCR 2030 sheets have a printed Stage 1 line for the activation and deactivation times and temperatures, and staff also write activations, deactivations and temperatures in the margins. `outdoor/activations.csv` has 3,403 of these entries from 1,063 pages at 29 institutions: 659 from the printed line and 2,744 from margin notes. Each row is one entry as written: an activation (1,815), a deactivation (1,244), or a temperature with no event (344). The `alert` column names the alert the words give: Stage 1, 2 or 3, CDCR's heat alert with no stage ("UHT"), or COR's notes at its 80°F OSHA threshold.

The first two readers read the Stage 1 line and the margin notes with the rest of the page, and Claude Opus re-read the margin notes from the page image; the researcher decided 11 entries. Entries are recorded as written, with the date of their day-block. They aren't reconciled with the monthly summary reports or with the hourly readings.

### Scan Decision

The `read_basis` column records how each cell's value was decided. The counts below are for the indoor logs in `indoor/raw/` (1,096,822 cells, 971,854 with a reading) and the outdoor logs in `outdoor/raw/` (143,554 cells, 135,663 with a reading); they don't include `ac_outage/`.

| Value | Meaning | Indoor rows | Outdoor rows |
| :-- | :-- | --: | --: |
| `two_reads_agree` | Two independent reads gave the same value | 842,791 | 121,889 |
| `two_reads_agree_after_doubt` | Two reads gave the same value, but a reader marked it unsure (indoor: below 88°F) | 37,437 | 6,663 |
| `dispute_decided` | The first two readers differed; decided by Claude Opus from the image | 26,981 | 4,099 |
| `adjudicated` | A first and second read differed; decided by Claude Opus from a zoomed image | 16,218 | 2,741 |
| `single_read` | Read by one reader only: indoor, mostly the calibration packages, read before the two-reader method; outdoor, cells where the other reader took a line on the form for a strike | 46,337 | 100 |
| `adjudicated_by_context` | Strokes couldn't decide; settled by the neighboring readings | 559 | 101 |
| `researcher_review` | Decided by the researcher from the image | 1,531 | 70 |
| blank | No reading in the cell | 124,968 | 7,891 |

![Example day-blocks for four read_basis values](figures/read_basis_examples.png)

Figure 1. Day-blocks from the page images, with the cell in question boxed. (A) `two_reads_agree`: ASP, June 24, 2024. The digits are clear, and both first readers gave the same value for every cell; boxed, 1800, 95°F. (B) `dispute_decided`: LAC, September 10, 2024, 1800. The first two readers gave 80 and 90; Claude Opus re-read a crop of the day-block and decided it as 80°F. (C) `adjudicated_by_context`: RJD, October 31, 2024, 1500. The first digit is looped at the top like a 9 (70 or 90), and the readings before and after it (67 and 69) decided it as 70, with 90 in `alt_f`. (D) `researcher_review`: SCC, August 4, 2024, 2400. The units digit is overwritten (95 or 94), both strokes are equally dark, and previous readings (94 and 96) couldn't settle it; the researcher decided 95°F. Source: Reuters packages ASP_MSR_0624 p. 106, LAC_MSR_0924 p. 69, RJD_MSR_1024 p. 101 and SCC_MSR_0724 p. 114.

### Dates

Each reading's date comes from the log's weekday block and the date written in it, kept in `day` and `date_as_written`. Dates were read in the same pass as the temperatures, by the same readers, and a date the readers disagreed on was decided from the image like a disputed cell. Written dates were checked against the 2024 calendar and the page's week. Missing dates, and dates outside the page's week, were filled from the week (`date_source` = `calendar`); a written date that didn't match its weekday block was settled by rules based on the page and block context, and blocks the writer had relabeled kept their written date. The remaining conflicts were resolved by manual review by the researcher. Every date set by a rule was then re-read blind by Gemini and Claude Sonnet; where the written date had been misread, or where an ambiguous stroke could be read as the date the page's sequence gives, the date is recorded as written.

Of 971,854 readings, 961,720 have a written date, 5,203 a calendar date, 1,551 a date based on context rules and 3,380 a date checked by the researcher (Figure 2). Days from the end of the previous month or the start of the next are kept when no other log page covers them; redacted days have no date.

![Examples of missing, rule, written, calendar, relabeled and researcher-checked dates](figures/dates_examples.png)

Figure 2. Dates as written and as recorded, with the date cells boxed. (A) CMC, October 2024: Tuesday's date is left blank, so it comes from the calendar as October 15 (`calendar`); Wednesday is written 10/15, Tuesday's date, so a fixed rule dates it from its weekday block as October 16 (`rule`); Thursday is written 10/17 (`written`). (B) CTF, May 2024: Thursday is written 5/6/24, a Monday outside the page's week of May 13–19, so the date comes from the calendar as May 16 (`calendar`). (C) WSP, June 2024: the writer crossed out the printed "Tuesday," wrote "wednesday" and corrected the date to 06-26-24; the readings are recorded on June 26, the written date (`user`). (D) SATF, July 2024: Thursday and Friday are both written 7/25/24, Saturday 7/26/24 and Sunday 7/28/24, so Friday and Saturday each run a day behind. Thursday's 7/25 fits its weekday block and Sunday's 7/28 fits its own, so the researcher kept Thursday as July 25 and dated Friday and Saturday by their blocks, July 26 and 27 (`user`). Source: Reuters packages CMC_MSR_1024 p. 150, CTF_MSR_0524 p. 44, WSP_MSR_0624 p. 212 and SATF_MSR_0724 p. 28.

### Locations

Most log pages have location fields, and staff fill them in different ways. The CDCR 2031 has a housing unit box and a Temp. Reading Location field, which staff use for a section, tier, side or room; institutions' own forms (hourly sheets, daily logs, Stage logs, zone logs) use their own location headings (Figure 3).

![Where location is written on two CDCR 2031 pages and on an institution's zone log](figures/location_fields.png)

Figure 3. Location fields on three pages. (A) CDCR 2031, ASP, June 2024: the Housing Unit box (1) gives the unit, 120, and the Temp. Reading Location field (2) gives the spot within it, 2nd tier; the two are read together as "120 / 2nd tier". (B) CDCR 2031, NKSP, September 2024: the location is spread over the page. The housing unit, Building 5, is written in the top margin (1); the Housing Unit box has a facility template, FAC "B" – BLD #, with the building number left blank (2); side A is circled below it (3); and the Temp. Reading Location field gives TIER 2 (4). The first reads gave "NKSP FAC 'B' 4 B"; blind re-reads by two models agreed on Building 5, Facility B, side A. (C) An institution's zone log, CRC, June 2024: housing units (dorms) run down the side (1) and zones across the top (2), and each zone has a wall and a hand thermometer (3). A reading's location is its row and column, as in "401 Zone 1"; the thermometer goes in `value_label`. Source: Reuters packages ASP_MSR_0624 p. 106, NKSP_MSR_0924 p. 384 and CRC_MSR_0624 p. 193.

Locations were read in the same pass as the temperatures, by the same two readers; a page where they disagreed on the location went to Claude Opus. Afterwards each institution's location strings were checked against the pages around them, CDCR's typed cover sheets, and one sheet per unit, section and week. Strings that didn't fit were re-read blind by Gemini 4 Argon and Claude Sonnet. Each batch also included unmarked control pages, whose location was already confirmed, to check the readers' accuracy. The researcher decided the rest from manual review. A second pass read the Temp. Reading Location field on every page.

Of 971,854 readings, 845,994 have a location both first readers agreed on. 104,612 have a location read by Claude Opus, 6,516 have a location corrected by blind re-read, 7,827 corrected by the researcher and 6,905 corrected by another check against the image. A row whose location says "Outside" (usually the outdoor reading that started or ended a Stage I alert) is published in `outdoor/`, not `indoor/`, after a check on the image.

## Methods: quality checks

Log writers sometimes void an entry by crossing out a single reading (a struck cell) or drawing a line through a whole day-block (a struck day; Figure 4); any struck values are not recorded. A sample of struck days (306 of 7,869, 3.9%) was re-read to confirm none had a reading the writer meant to keep. The release includes 337 inside-log pages and 105 outside-log pages that are a second scan of a sheet already on another page; `indoor/pages.csv` and `outdoor/pages.csv` mark each as `duplicate_scan`, and the raw files count its readings only once. A day that appears in two packages stays in the raw files and is dropped only from the cleaned tables, as described below.

![Examples of a struck cell and a struck day](figures/struck_examples.png)

Figure 4. Struck entries. (A) Struck cells: SAC, October 19, 2024. The 0600, 0900 and 1200 readings (70.3, 73.2 and 73.2) are struck through, and replacements (73.4, 74.4 and 74.3) are written beside them in the Name column; the replacements are recorded. (B) Struck day: CIM, June 1, 2024, on a May sheet. A line runs through the whole day-block, and the same readings appear on CIM's June sheet for that unit, so the struck copy is not recorded. Source: Reuters packages SAC_MSR_1024 p. 148 and CIM_MSR_0524 p. 31.

High and outlying readings were checked again. Unsure readings of 88°F and above (1,155) had their tens digit re-read blind. Readings of 90°F and above with only one first read (1,150) were compared with every other read of the same cell; the 53 with no other read got two blind reads by Claude Opus, and the researcher decided remaining unresolved cells. Readings below 40°F (21), and 9 cells whose other possible reading was below 40°F, were checked by the researcher against the image: 20 of the 21 were set to the value in the 70s or 80s that the page and the readings around them supported, and one was kept as written.

## Methods: cleaned readings

The cleaned tables in `indoor/clean/` keep 961,392 of the 971,854 raw readings, one row per reading with its location joined from `indoor/locations.csv`. Blank, illegible and redacted cells are left out, and so are 10,460 readings on the page-days listed in `scrapers/heat_log_clean/drops.csv`, where the same day appears twice in the packages. Most of these (10,253) are days at the edge of a month that also appear in the package for the date's own month (`other_month_package`); the rest are days on two consecutive sheets, where the sheet whose printed week includes the day is kept (`sheet_change_day`, 147), readings repeated on a later sheet (`repeated_day`, 51), and days where two sheets for one unit cover the same week (`overlapping_sheet`, 9). A cell repeated on the same page is kept once.

Values are the raw values except where the written value is a clear writing slip, such as digits written in reverse order; each fix is listed in `scrapers/heat_log_clean/value_fixes.csv` (one reading so far). Readings a reader marked unsure, or that could be read two ways, keep their value and are marked `doubtful` = `yes` (28,650 readings, 3.0%); their `status`, `alt_f` and `read_basis` stay in `indoor/raw/`.

Of the cleaned readings, 934,956 (97.3%) are linked to a housing unit and 854,453 (88.9%) to a building or a set of identical buildings. Four columns record how each link was made: `unit_source`, `place_basis` and `level_source` say whether the unit, the building and the floor or tier are `written` or inferred, and from what (each inferred value starts with `inferred_`); `place_relation` says how the unit maps to a building. Some places have two records for the same hour, such as a weekly CDCR 2031 sheet and an hourly sheet for the same section, or two logs kept for one section on the same day; both are kept. How housing units, buildings and levels were identified and linked is described in the README for `data/buildings/locations/`.

## Methods: cleaned outdoor readings

The cleaned tables in `outdoor/clean/` follow the same rules as the indoor ones: days repeated across packages or sheets are kept once, values with a missing digit are left out, and readings a reader marked unsure or ambiguous are `doubtful` = `yes`. They keep 132,629 of the 135,663 raw outdoor readings at 32 institutions, 2,005 (1.5%) of them doubtful, each joined to its location in `outdoor/locations.csv`.

### Outdoor locations

The thermometer locations written on each page were cleaned and grouped into 36 outside thermometer sites, and each site is linked to a building or facility in `data/buildings/locations/`. Outdoor links are looser than indoor ones: the goal was to place each thermometer in the general area of the prison where it was read, not at a specific building.

## Files

| File | One row is | Coverage | Source |
| :-- | :-- | :-- | :-- |
| `heat_plan_monthly_summaries_2024.csv` | A Heat Plan Monthly Summary Report (MH-7711-1): days each stage was initiated, cooling measures, Stage III rounds, heat illness patients | May–Oct 2024 | Reuters packages |
| `heat_plan_log_pages_2024.csv` | A page of a package: its form and its printed header fields | May–Oct 2024 | Same |
| `indoor/raw/{cdcr_code}.csv` | A cell of an inside temperature log: one place, date and time, with the reading as written | May–Oct 2024, plus days at the month edges | Same, transcribed from the page images |
| `indoor/clean/{cdcr_code}.csv` | A reading: one place, date and time, with its linked location | Same | Built from `indoor/raw/` and `indoor/locations.csv` |
| `indoor/locations.csv` | A housing unit or location string as written on an indoor temperature page: its facility, housing unit, building, spot and level | May–Oct 2024 | Reuters packages; `data/buildings/locations/` |
| `indoor/pages.csv` | A page of an inside temperature log: its form, units as written, date range, cell and reading counts | Same | Same |
| `indoor/coverage.csv` | An institution and month: pages and readings | Same | Built from `indoor/raw/` |
| `ac_outage/` | The same raw, pages and coverage tables for logs kept during air-conditioning outages | Jul–Aug 2024 | Same |
| `outdoor/raw/{cdcr_code}.csv` | A cell of an outside temperature log: one thermometer location, date and hour, with the reading as written | May–Oct 2024, plus days at the month edges | Same, transcribed from the page images |
| `outdoor/clean/{cdcr_code}.csv` | A reading: one thermometer site, date and hour, with its linked location | Same | Built from `outdoor/raw/` and `outdoor/locations.csv` |
| `outdoor/locations.csv` | A thermometer location as written on an outside temperature page: its site and the building or facility it's linked to | May–Oct 2024 | Reuters packages; `data/buildings/locations/` |
| `outdoor/pages.csv` | A page of an outside temperature log: its form, locations as written, date range, cell and reading counts | Same | Same |
| `outdoor/coverage.csv` | An institution and month: pages and readings | Same | Built from `outdoor/raw/` |
| `outdoor/activations.csv` | A Stage I activation, deactivation or temperature entry written on an outside temperature log | Same | Same, transcribed from the page images |

## Summary and page index fields

Each Monthly Summary Report value is saved in its `*_as_stated` column. The form asks for the number of days each stage was initiated; a day with alerts in several housing units counts once. In the page index, a page's `form` comes from OCR of its printed title; pages in the indoor transcription, and pages checked by eye, take their form from the page image (`note` = `identified from page image`).

| Column | Meaning |
| :-- | :-- |
| `form` | `mh_7711_1` (monthly summary), `mh_7711_2` (heat incident log), `mh_7711_3` (Stage III rounds log), `cdcr_2030` (outside temperature record), `cdcr_2031` (inside temperature record), `weather_station_export` (weather-station data printout), `other_form`, or `blank_or_unreadable`. |
| `stage_i_days`, `stage_ii_days`, `stage_iii_days`, `heat_illness_patients` | The summary's answer as an integer. `N/A`, `NA`, `None` and a slashed zero are 0; blank where the form left the answer blank or there is no form. |
| `month` | The month the summary reports on; where the form gives no year, the year comes from the file name. |
| `package_month` | The month from the pdfs' file name, checked on the page titles. |
| `ocr_check` | In the summaries, `ocr` where OCR read every answer the same as the page image, `corrected from image` where an answer was taken from the image. |
| `header_check` | In the page index, `unit read from image` where the housing unit was read from the page image, else `ocr`. |
| `source_file`, `page` | The package and page in the Reuters files. |

## Raw reading fields

| Column | Meaning |
| :-- | :-- |
| `package`, `page` | The package and page in the Reuters files. |
| `cdcr_code` | The institution, as in `data/institutions.csv`; `package` keeps the code in Reuters' file name. |
| `housing_unit_as_written` | The unit, section or location as written on the page, not cleaned or linked to the building inventory. |
| `location_as_written` | In `outdoor/raw/`, in place of `housing_unit_as_written`: the thermometer location as written (the form's Thermometer Location line), not cleaned. |
| `form` | `cdcr_2031` for the standard inside temperature record and `cdcr_2030` for the outside one; `ciw_watch_commander_checklist` for CIW's Tower I readings; otherwise the institution's own form (hourly sheets, daily logs, Stage logs, zone logs). |
| `day`, `date_as_written` | The weekday block and the date as written. |
| `date`, `date_source` | The date as a calendar date and where it comes from: `written`, `calendar` (from the page's week where the date was missing or outside it), `rule` (a written date that doesn't match its block, settled by a fixed rule), or `user` (checked by the researcher). |
| `time` | The reading's time, 24-hour; blank where the page gives no time. |
| `value_label` | Blank for one value per cell. Where a cell has several values, which one: `value_1`, `value_2` in written order, or the thermometer the form names (`wall`, `hand`). |
| `temp_as_written`, `temp_f` | The reading as written and as a number in °F. |
| `status` | `clear`, `unsure` (legible but doubtful), `ambiguous` (two readings possible; the other is in `alt_f`), `illegible`, `redacted`, or `blank`. |
| `alt_f` | The other possible reading of an ambiguous cell. |
| `read_basis` | How the reading was settled (see Methods). |

In `indoor/pages.csv`, `set_aside` is `duplicate_scan` (with `duplicate_of_page`) for a second scan of a sheet, or `no_inside_readings` for a page with no inside readings. `outdoor/pages.csv` has the same columns, with `locations_as_written` and `no_outside_readings`.

## Activation fields

| Column | Meaning |
| :-- | :-- |
| `package`, `page`, `cdcr_code` | As in the raw readings. |
| `block` | The day-block the entry is written beside: `B1` (left) or `B2` (right). |
| `date` | The date of that day-block; 4 entries written after midnight beside a block's last row take the next date (researcher). |
| `source` | `stage1_line` (the printed Stage 1 activated/deactivated line) or `margin_note` (a note in the margin or a name column). |
| `event` | `activated`, `deactivated`, or `reading` (a temperature with no event). |
| `alert` | The alert the words name: `stage_1`, `stage_2`, `stage_3`, `heat_alert` (UHT or heat alert with no stage), `osha` (COR's 80°F OSHA threshold); blank when the entry names none, as in "90° @ 1430". |
| `time_as_written`, `time` | The time as written and as 24-hour `HHMM`. A `-` in `time_as_written` stands for a digit cut off at the page edge; `time` is then blank. |
| `temp_as_written`, `temp_f` | The temperature as written and as a number in °F; blank when the entry gives none. |
| `status` | `clear` or `unsure`. |
| `text_as_written` | The whole note or line as read; the readers' remarks are in parentheses or brackets. |
| `read_basis` | As in the raw readings. |

## Cleaned reading fields

| Column | Meaning |
| :-- | :-- |
| `package`, `page`, `cdcr_code`, `form`, `housing_unit_as_written`, `day`, `date`, `time`, `value_label` | As in `indoor/raw/`. |
| `temp_f` | The reading in °F, with the fixes in `scrapers/heat_log_clean/value_fixes.csv`. |
| `doubtful` | `yes` where the raw `status` is `unsure` or `ambiguous`, else `no`. |
| `facility_key`, `unit_key`, `unit_source`, `place_key`, `place_relation`, `place_basis`, `place_type`, `section`, `level`, `level_source`, `part_key`, `location_type`, `room_kind`, `location_note` | As in `indoor/locations.csv`, below. |

## Location fields

`indoor/locations.csv` joins the raw readings on `package`, `page` and `housing_unit_as_written`:

| Column | Meaning |
| :-- | :-- |
| `cdcr_code` | Institution code (`data/institutions.csv`). |
| `form` | The page's form: `cdcr_2031` (CDCR 2031), `local` (an institution's own form), or a named local form. |
| `readings` | Reading cells the string has in the indoor tables. |
| `facility_key` | The unit's facility, else the facility the string names (`data/buildings/locations/facilities.csv`). |
| `unit_key` | The housing unit (`housing_units.csv`). |
| `unit_source` | How the unit is known: `written` (the page's string names it, or a typed cover sheet or another sheet in the package does), `inferred_name` (another spelling or abbreviation of the unit's name) or `inferred_page_order` (the page's place in the package or in the unit's weekly series). |
| `place_key` | The building (`places.csv`) or set of identical buildings (`place_sets.csv`); `;` separates several. |
| `part_key` | The part of the building the unit is (`place_parts.csv`); `;` separates several, in the order of `place_key`. |
| `place_relation` | The unit's link to the place, as `relation` in `unit_links.csv`; `several places` when its links differ, `unit not linked to a place`, or `non-housing place`. |
| `place_basis` | How the place link is known. For a housing unit, `basis` in `unit_links.csv` (`;`-separated in `place_key` order when its links differ). For a non-housing place: `written` (the place's name or building letter is on the page), `inferred_name` (part of the place's name, or a record whose name names the use), `inferred_numbering` (a CMC room code names the building), `inferred_only_record` (the only record left) or `inferred_page_order`. |
| `section` | Section, side, wing or zone (`A`–`H`, `EAST`, `WEST`, `ZONE 1`, `ZONE 2`). |
| `place_type` | `housing`, or a non-housing type: `work/industry`, `education`, `dining`, `program office/admin`, `kitchen`, `chapel`, `canteen`, `health care`, `gym/recreation`, `visiting`, `other non-housing`. |
| `place_written` | The place as written when the string names no housing unit. |
| `location_type` | Where in the unit the reading was taken: `tier`, `dayroom/common area`, `officer podium/desk`, `control booth`, `hallway`, `cell/room`, `office`, `swamp cooler`, or `varies`. |
| `room_written`, `room_kind`, `room_kind_source` | A room as written, whether it's a `cell` or `dorm`, and whether that's `written` or follows the prison's numbering (`inferred_numbering`). |
| `level`, `level_source` | Floor or tier, and how it's known: `written` on the page; `inferred_name` (the unit name carries the floor); `inferred_heights` (a single-story building, or "top tier" where every housing building at the prison has the same story count); `inferred_same_unit` (every page of the unit that writes a level writes this one, or "top tier" read as the unit's highest written level); or `researcher_review`. |
| `location_note` | A note on the page's location, such as two sheets for one section on the same day. |

## Outdoor location and cleaned reading fields

`outdoor/locations.csv` joins `outdoor/raw/` on `package`, `page` and `location_as_written`. The cleaned outdoor tables carry the same location columns, then `date`, `time`, `temp_f` and `doubtful` as in `indoor/clean/`.

| Column | Meaning |
| :-- | :-- |
| `package`, `page`, `cdcr_code`, `location_as_written` | As in `outdoor/raw/`. |
| `readings` | Reading cells the string has on the page. |
| `location` | The written name, made uniform in spelling, case and abbreviation; blank where nothing is written. |
| `site_key` | The thermometer site, `{cdcr_code}-OUT-{site}`. |
| `site_basis` | How the site is known: `written`, `inferred_short_name` (a shorter form of the institution's usual name for the site, with no other site at the institution using that word), `inferred_from_pages` (nothing written; the pages on both sides name the same site, or every written page of the package names one site) or `inside_sheet` (an "Outside" row on a CCI inside-log sheet, with no site). |
| `unit_key`, `facility_key` | For `inside_sheet` rows, the housing unit and facility from `indoor/locations.csv`; for a site, the facility it's in where that's recorded (always for `in facility` and `near facility`). |
| `place_key` | The building the site is linked to (`places.csv`). |
| `place_relation` | `at building`, `on roof of building`, `near building` (the building the site is likely in or beside, by its kind), `at one of group` (a record covering several towers), `in facility` (no building record; the facility the name gives) or `near facility` (no building record; the facility the site likely serves). |
| `place_basis` | How the link is known: `written` (the place record carries the name on the log), `inferred_name` (a near name, such as Central Operations for Central Control), `inferred_only_record` (the only record of that kind at the prison) or `researcher_review`. |
| `location_note` | A note on the location, such as another name the institution writes for the site. |

## Provenance

| Table | Source | Script and inputs | Covered through |
| :-- | :-- | :-- | :-- |
| `heat_plan_monthly_summaries_2024` | [Reuters prison-heat-records](https://github.com/reuters-graphics/prison-heat-records) | `extract_reuters_msr.py`, needs `tesseract`; PDFs in `sources/reuters_heat_records/california/responses/` | Oct 2024 |
| `heat_plan_log_pages_2024` | Same | `index_reuters_heat_pages.py`, needs `tesseract`; units read from page images | Oct 2024 |
| `indoor/raw/`, `indoor/pages`, `indoor/coverage`, `ac_outage/`, `outdoor/raw/`, `outdoor/pages`, `outdoor/coverage`, `outdoor/activations` | Same | `build_heat_log_raw.py`, from the transcription's working files (not in the repo) | Oct 2024 |
| `indoor/locations` | `indoor/raw/` and `data/buildings/locations/` | `scrapers/heat_log_locations/` (`build_lookup.py`, `build_locations.py`); rule files in the same folder | Oct 2024 |
| `indoor/clean/` | `indoor/raw/` and `indoor/locations` | `build_heat_log_clean.py`; `scrapers/heat_log_clean/drops.csv` and `value_fixes.csv` | Oct 2024 |
| `outdoor/locations` | `outdoor/raw/`, `indoor/locations` and `data/buildings/locations/` | `build_heat_log_clean.py outdoor-locations`; `scrapers/heat_log_clean/outdoor_location_names.csv` and `outdoor_sites.csv` | Oct 2024 |
| `outdoor/clean/` | `outdoor/raw/` and `outdoor/locations` | `build_heat_log_clean.py outdoor-readings`; `scrapers/heat_log_clean/outdoor_drops.csv` | Oct 2024 |

## References

Raychaudhuri, D., Farley, C., Hartman, T., & Arranz, A. (2025, July 30). *Scorching cells: How heat threatens lives in America's prisons*. Reuters. https://www.reuters.com/graphics/USA-TEMPERATURE/PRISONS/jnpwbejwlvw/

Reuters. (2025). *prison-heat-records* \[California Department of Corrections and Rehabilitation Heat Plan monthly packages, May–October 2024, released under the California Public Records Act\]. GitHub. https://github.com/reuters-graphics/prison-heat-records
