# Buildings

This folder builds a structured model of CDCR's institutions: their facilities, housing units and buildings, each building's footprint and cooling, and the capital projects and condition ratings reported for each institution. It is a cumulative inventory of recent history; sources are from 2018 to 2026 (see [Data datestamps](#data-datestamps)). This data model is useful for connecting per-building attributes, infrastructure and infrastructure quality and project history, in order to analyze the effects of building on the conditions of confinement (such as climate exposures like heat). Whether the buildings are occupied is not included in this folder.

The purpose of this dataset is not to perfectly represent the real world and all of the buildings at CDCR institutions, so while some relationships have clear citations and connections, others are vaguer, such as "this housing unit is in one of five near-identical buildings in this facility." This looser relationship still allows for measuring the effect of those buildings, but does not go so far as to place the housing unit exactly on a map. Links come from sources and from a small set of inference rules; samples of each rule result and ~190 link decisions were manually reviewed by the researcher. The sections below describe how the objects are linked.

## Methods

### Overview

![The building data model, with counts of rows in each table](figures/data_model.png)

Figure 1. The building data model, with counts of rows in each table.

A facility is a section of an institution, such as a yard, a complex or a minimum support facility. Housing units are administrative; some institutions have one housing unit per place, some are parts of a place, some are a group of places. Every building or structure is a place, and a place can have attributes such as structure type, use and cooling type. Sources name housing units far more often than buildings, so each unit is linked to the place, part or set of places it occupies. Footprints and cooling types attach to places.

Rooms are not included in this model. [Heat-log pages](../heat/heat_plan_2024/) may say which room a reading was taken in (a dayroom, a control booth, a cell) or the spot in it ("above dayroom TV"); that data is saved with the reading in `data/heat/heat_plan_2024/`.

### Data datestamps

The model is an estimate of the current infrastructure, with data that is sourced from 2018-2026. SPI: October 2026, CDCR's cooling table: August 2024, heat logs: May to October 2024, and the MPARs, PREA audits, court filings and CDCR webpages: 2018 to 2026. Where reports disagree on a count of housing units, the newest is used.

`cooling_types.csv` has date fields: `applies_from` and `applies_to` records when a building's cooling infrastructure changes.

The source tables also have date fields. Each row of `mpar_projects.csv` has its report year, the start and end month of the project's phase and, once finished, the month it was completed; `mpar_envelope_last_completed.csv` has the year of the last roof or envelope project; SPI and `places.csv` have the year built; and each row of `building_mentions.csv` has the date of its source (`as_of`).

### Openings and closures

`locations/status_events.csv` lists 67 openings, closures and reopenings of institutions, facilities, housing units and places at 35 institutions. It includes facilities and units that closed before 2024. Dates are as precise as the source (`2021`, `2024-07`, `2022-11-07`); `date_as_written` keeps the source's wording. Where sources disagree, the row uses the most precise date and `note` names the other sources.

### Places

`places.csv` lists 3,617 places at 32 institutions: 3,561 buildings and 56 other structures. 3,333 are structure records from the Department of General Services' [Statewide Property Inventory](https://services8.arcgis.com/a4GMqC2tQHvYiVtK/arcgis/rest/services/SPIPublicMapViewer/FeatureServer/1) (SPI); the other 284 are buildings that MPARs, quarterly reports, PREA audits, court filings or CDCR pages name but SPI lacks or numbers differently (`building_mentions.csv`). OpenStreetMap names add aliases.

Most places are not housing. 2,988 have no housing unit linked to them: guard towers, offices, classrooms, kitchens, health buildings, warehouses and plants. `use` records what sources other than SPI say a place is for (744 places); SPI's own structure type stays in `spi_structure_type`.

574 places have a facility (`facility_as_written`), most often taken from the SPI name (433, such as "D Yard"), otherwise from an MPAR, a court filing or a quarterly report. `facility_key` names the matching row of `facilities.csv` (501); a facility no table row matches keeps only its written form.

`place_parts.csv` lists 215 wings, sides, sections and posts of places, and `place_sets.csv` groups 230 places into 25 sets.

### Housing units and facilities

`housing_units.csv` lists 785 housing units at 32 institutions. Units come from PREA audits, *Coleman* Receiver CQIT audits, the CDCR Facility Locator, SPI and the MPARs. A unit named only in CDCR's 2024 indoor temperature logs (`data/heat/heat_plan_2024/`) also gets a row, with the log page as its source. The `names` column keeps every way sources write a unit (A-1, A1, AFB1), so a unit is found however a source writes it.

`facilities.csv` lists 162 facilities: the yards, complexes and minimum support facilities that sources name. A unit's facility is `written` when a source names the unit together with its facility (256 units). Otherwise it is inferred from the facility letter in the unit's name (319), from units numbered in blocks by facility (73), or from SPI's Level I housing (13); 19 were decided by researcher review. 105 units have no facility, often institution-wide units such as a treatment center or restricted housing unit that no source places in a yard. 680 of the 785 units have a facility.

### Linking housing units to places

779 of the 785 housing units link to a place. A unit links to one of three kinds of target:

- **A place** (`places.csv`): a building or structure, or an SPI record that covers several buildings.
- **A part of a place** (`place_parts.csv`, 215): a wing, side, section or post, such as a wing of CMF's Main Building.
- **A set of places** (`place_sets.csv`, 25 sets): places of one design, where sources say which yard a unit is in but not which of its identical buildings. At CRC, one set has the 32 dormitory buildings that any of its numbered dorms could be in.

Each link records how the unit relates to its target and how the link is known.

| Relation | Links |
| :--- | ---: |
| Same as building | 482 |
| Part of building (a wing, side or floor) | 90 |
| One of these buildings (a set) | 118 |
| Part of group (an SPI record covering several buildings) | 80 |
| One of several buildings | 28 |

| Basis | Links |
| :--- | ---: |
| `written`: a source names the unit with the place | 572 |
| `inferred_name`: the unit's name or number matches the record | 105 |
| `inferred_count`: unit counts fit only one design or set of buildings | 88 |
| `inferred_only_record`: the only record the unit could be in | 26 |
| `researcher_review`: sources conflict; decided by the researcher | 6 |
| `inferred_page_order`: the unit's temperature log sheets take another unit's place in the weekly run of pages | 1 |

Links are made only where a source pairs the unit and the place, or one of the inferred bases above applies. Six units have no links, at CMF, SCC, CIW and FOL.

![CMC heat-log header naming Building 6](figures/link_written_heat_log.png)

Figure 2. A `written` link. The header names the building: "Fac. C, Building 6" (CMC, May 2024, p35).

![CIM project in the 2025 MPAR naming Buildings 204.7 and 204.8 as Unit 4](figures/link_written_mpar.png)

Figure 3. A `written` link from a capital project. The title names both buildings and the unit: "Facility B, Building 204.7 and 204.8, Unit 4, Housing Unit" (CIM, 2025 MPAR, p77). Unit B4 links to each building as one of several buildings.

### Matching places to footprints

272 places have a footprint in `building_heights.csv`, and through it a story count and roof height: 236 of the 629 places with housing units, and 36 others. SPI gives no locations for buildings (one point per institution), so places are tied to footprints in two ways.

- **OpenStreetMap names** (`footprint_places.csv`): 76 places on 44 footprints at CMC, CMF, COR and SQ, where an OSM building name is the SPI building code (`written`) or carries its letter, number or name (`inferred_name`).
- **Count matching** (`footprint_sets.csv`, 23 sets): SPI housing records built the same year, of the same structure type and within 3% in floor area form a group. A group matches the footprints of one housing design at the institution when the counts are equal, SPI's floor area fits the footprint area times its stories (0.60–1.15 for one story, 1.10–1.60 for two), and no other group competes for the same footprints. The set says the buildings are those footprints, not which building is which footprint.

![SOL footprints in a count-matched set over the 2024 aerial image](figures/footprint_sets_sol.png)

Figure 4. A count-matched set at SOL. SPI lists five identical dormitory housing buildings (Buildings 16–19 and 24, built 1997, 13,244 sq ft each); the institution has five footprints of the one-story dorm design (orange). The set links the five records to the five footprints, not one to one. NAIP 2024.

### Cooling types

584 of the 629 places with housing units have a cooling type. Cooling types come from three tables, applied in order:

1. **CDCR's Aug 2024 cooling table** (`data/heat/cooling/housing_cooling_equipment_2024.csv`, filed in *Plata*): cooling equipment for 563 housing building IDs at 31 institutions. Where CDCR's ID is the SPI building number, the place takes the table's type directly (Figure 5, orange).
2. **Cooling ID links** (`cooling_id_links.csv`, 94 IDs): CDCR IDs that match no SPI number, linked to the place or places they may be. Most are set links: for example, at SOL, 16 ventilation-only IDs, such as 301 and 303, are matched to 16 housing buildings, without saying which is which (Figure 5, dashed box). A place takes the type of the IDs linked to it.
3. **Other sources** (`cooling_types.csv`, 81 buildings): types from *Coleman* heat reports, CDCR's Dec 2025 air-cooling counts, bid documents and the heat logs, for places the first two give no type. A statement about a whole institution ("every WSP housing unit uses evaporative cooling") is written as one row per place. A dated row applies only between its dates: for example, CIM's Facility A dorms changed to air conditioning one at a time during summer 2024.

![CDCR's cooling table with SOL building IDs 16 to 24 and 301 to 303 boxed](figures/cooling_table_ids.png)

Figure 5. Building IDs for SOL in CDCR's Aug 2024 cooling table (*Plata* ECF 3952-1, p72). Orange: IDs that are SPI building numbers, the dorms in Figure 4 (Buildings 16–19 and 24). Dashed box: IDs that match no SPI number, linked to buildings as a set.

`scrapers/buildings/link_cooling_places.py` applies the three tables and writes the result to `place_cooling_types.csv`: one row per place or housing unit, cooling type and date window, with the table each type came from. It covers 704 places (718 keys, counting parts separately): the 584 above and 120 places in the cooling table that no housing unit links to.

A place with types from more than one ID, or a set whose IDs differ, is counted as several types. Units with no place get no type.

| Type from | Places with housing units |
| :--- | ---: |
| Aug 2024 cooling table | 441 |
| Cooling ID links | 74 |
| Other sources | 69 |
| No type | 45 |

Housing buildings with no type of cooling are still being worked on.

## Files

### Source data

Tables taken from one outside source each, by download, extraction or transcription.

| File | One row is | Coverage | Source |
| :--- | :--- | :--- | :--- |
| `building_heights.csv` | A standing building or shade canopy inside a CDCR institution boundary: footprint geometry metrics, LiDAR roof heights, building category, and story count | 34 institutions (2,011 footprints; LiDAR 2014–2023, NAIP 2024) | USGS 3DEP LiDAR, FEMA USA Structures, Overture Maps, USDA NAIP |
| `building_footprints.geojson` | GeoJSON polygon feature matching `building_heights.csv` 1:1 on `footprint_id` | 34 institutions (2,011 polygons) | FEMA USA Structures, Overture Maps, LiDAR/NAIP patches |
| `mpar_projects.csv` | A capital project in one year's report: status, phase, funding or cost, scope, justification | Reports 2022–2025 | Master Plan Annual Reports (MPAR) |
| `mpar_envelope_last_completed.csv` | An institution: most recent roofing or envelope project | Reports 2020–2025 | MPAR |
| `infrastructure_plan_profiles_2026.csv` | An institution: square footage, acres, design capacity by bed type, security levels, treatment plants, deactivations | April 2026 | Infrastructure Master Plan, Appendix 1 |
| `condition_assessment_2026.csv` | An institution and system: condition rating of 45 systems | May 2026 | Infrastructure Master Plan, Appendix 2, p. 2 |
| `condition_assessment_rank_2026.csv` | An institution: overall rank, 1 (worst) to 31 (best) | May 2026 | Same, p. 1 |
| `spi_cdcr_structures.csv` | A CDCR structure in the state property inventory, with its identifiers as entered | Oct 6, 2026 | DGS Statewide Property Inventory (SPI) |
| `building_mentions.csv` | A place a source names a building or housing unit | Various | MPARs, Capital Outlay Quarterly Reports, PREA audits, CDCR web pages, court filings |

### Location tables (`locations/`)

The data model built from the source data: facilities, housing units and places, the links between them, and each place's footprint and cooling type.

| File | One row is | Coverage | Source |
| :--- | :--- | :--- | :--- |
| `locations/facilities.csv` | A facility, yard or complex within an institution | 162 facilities, 32 institutions | PREA audits, *Coleman* Receiver CQIT audits, CDCR Facility Locator, heat-log headers |
| `locations/housing_units.csv` | A housing unit | 785 units, 32 institutions | Same, plus SPI, MPARs and the 2024 heat logs |
| `locations/places.csv` | A building or other structure | 3,617 places, 32 institutions | SPI, `building_mentions.csv`, OpenStreetMap, heat-log headers |
| `locations/place_parts.csv` | A wing, side, section or post of a place | 215 parts | Heat-log headers, PREA audits, SPI |
| `locations/place_sets.csv` | A place in a set of buildings that a unit could be in | 25 sets, 230 places, 14 institutions | SPI, `building_heights.csv`, CDCR's Jan 2026 air-cooling report |
| `locations/unit_links.csv` | A link from a housing unit to a place, part or set | 798 links | The sources above |
| `locations/footprint_places.csv` | A place matched to a footprint in `building_heights.csv` | 76 places, 44 footprints (CMC, CMF, COR, SQ) | OpenStreetMap building names |
| `locations/footprint_sets.csv` | A place set and its candidate footprints in `building_heights.csv` | 23 sets | `building_heights.csv`, `place_sets.csv` |
| `locations/cooling_id_links.csv` | A building ID in CDCR's Aug 2024 cooling table linked to the place or places it may be | 94 IDs, 11 institutions | The cooling table (`data/heat/cooling/`), SPI, court filings, MPARs, Cal eProcure bid documents, heat logs |
| `locations/cooling_types.csv` | A building's cooling type from a source other than the Aug 2024 cooling table | 81 buildings and 2 housing units, 18 institutions | CDCR's Jan 2026 air-cooling report, *Coleman* and *Plata* filings, Cal eProcure bid documents, MPARs, heat logs |
| `locations/status_events.csv` | An opening, closure or reopening of an institution, facility, housing unit or place | 67 events, 35 institutions | Infrastructure Master Plan Appendix 1, MPARs, CDCR Facility Locator, PREA audits, *Coleman* filings and CQIT audits, Senate Budget Subcommittee 5 agenda |
| `locations/place_cooling_types.csv` | A place's cooling type, from the cooling table, `cooling_id_links.csv` and `cooling_types.csv` together | 704 places (718 with parts counted separately), 728 rows | The three tables |

## Fields

Condition ratings: **Plus** (expected to exceed 20 years of operation), **Good** (generally well maintained), **Fair** (needs repairs, typical wear and tear), **Poor** (significant disrepair), **Failing** (at risk of failure or unusable), **N/A** (the system doesn't exist at the institution).

`mpar_projects.csv` statuses: complete, active, proposed, future within 5 years, and future in 5–10 years.

In `building_heights.csv` (and `building_footprints.geojson` feature properties):

| Column | Meaning |
| :--- | :--- |
| `cdcr_code` | Institution code joining `data/institutions.csv`. |
| `footprint_id` | Unique per-building identifier (`{cdcr_code}-fp-{n}` from USA Structures, `-ovt-{n}` from Overture patch, `-lid-{n}` from LiDAR/NAIP patch). |
| `usa_structures_build_id`, `overture_id` | Upstream source feature IDs where matched; blank otherwise. |
| `lat`, `lon` | Polygon centroid in WGS84. |
| `footprint_sqft`, `solidity` | Polygon footprint area in sq ft and area / convex-hull solidity ratio (`0–1`). |
| `footprint_source` | Geometry provenance (`usa_structures`, `overture_patch`, `lidar_naip_patch`). |
| `building_category` | Broad functional group: `housing`, `program_admin_medical`, `support_warehouse_pia`, `guard_tower_utility`, or `canopy`. |
| `is_housing`, `housing_prototype` | Whether the structure houses incarcerated people (`yes`/`no`) and architectural prototype tag (e.g., `270_housing_unit`, `180_housing_unit`, `level1_dorm_standard`, `cross_pod_dorm_1story`, or `non_housing`). |
| `stories`, `stories_range` | Point story count and plausible min–max tier range (`1`, `1-2`, `2`, `2-3`, `3`, `1-3`, `3-6`, `5`, `6`); blank when indeterminate (`canopy`, or built after the LiDAR). Counts occupied levels: interior cell tiers count as stories where a source or the heat logs document them, because tiers of 9–10 ft can fit three under a 26–30 ft roof. LiDAR measures only the exterior roof. |
| `story_confidence`, `story_method` | Story confidence (`high`, `medium`, `indeterminate`) and derivation method. |
| `roof_p10_ft`–`roof_p98_ft`, `roof_spread_ft` | LiDAR roof height percentiles above ground (`ft`) and the `p90 - p25` spread; blank where LiDAR height is unavailable. Ground is the median of ground returns 3–15 m outside the outline; roof returns are those inside the outline eroded 1 m, 1.8–45 m above ground. |
| `multi_tier_flag`, `sub_tier_heights_ft` | Whether the roof spread is 4.5 ft or more (`yes`/`no`), and the roof levels found in the same roof returns, each with its share of returns (e.g. `16.8ft(77%);27.6ft(17%)`). |
| `ground_slope_ft` | Elevation spread (`p90 - p10`, ft) of the ground returns 3–15 m outside the outline. |
| `height_source`, `lidar_project`, `lidar_year` | `usgs_3dep_ept:<collection>`, or `none` with no LiDAR height; the USGS 3DEP collection; and its year (`2014–2023`). |

`condition_assessment_2026.csv`: `institution` is the code as printed (`FSP`, `SQRC`); `cdcr_code` is the code in `data/institutions.csv` (`FOL`, `SQ`), blank for `CTC`.

Keys in `locations/`: `facility_key` is `{cdcr_code}-{facility}`, `unit_key` is `{cdcr_code}-{unit}`, `place_key` is `{cdcr_code}-{building}` (the building number), `{cdcr_code}-spi{n}` (an SPI structure with no usable number), `{cdcr_code}-{name}` (a building sources name but don't number) or `{cdcr_code}-ph-{n}` (a building a source counts without naming), `part_key` is `{place_key}:{part}`, and `set_key` is `{cdcr_code}-set-{name}`. `source`, `page` and `quote` give the source of a row and its words; `;` separates several values.

`locations/facilities.csv`:

| Column | Meaning |
| :--- | :--- |
| `facility` | The facility's letter or name (`A`, `MSF`, `East`). |
| `within` | `facility_key` of the facility or complex that contains this one. |
| `names` | Names sources use for the facility. |
| `sources`, `quotes` | Sources and quoted text naming the facility; `\|\|` separates quotes. |

`locations/status_events.csv`:

| Column | Meaning |
| :--- | :--- |
| `level` | `institution`, `facility`, `unit`, `place` or `part`. |
| `key` | The `cdcr_code`, `facility_key`, `unit_key`, `place_key` or `part_key` of the thing that opened or closed. |
| `event` | `opened`, `closed` or `reopened`. |
| `date` | `YYYY`, `YYYY-MM` or `YYYY-MM-DD`, as precise as the source. |
| `date_as_written` | The date in the source's words. |
| `note` | Other sources for the same event, or conflicting dates. |

`locations/housing_units.csv`:

| Column | Meaning |
| :--- | :--- |
| `unit` | The unit's name. |
| `names` | Names sources write for the unit. |
| `facility_key` | The unit's facility; blank where no source places it. |
| `facility_basis` | How the facility is known. Written: `written` (a source names the unit with its facility). Inferred: `inferred_name` (the facility letter is in the unit's name, e.g. A-1), `inferred_numbering` (units are numbered in blocks by facility, read from other units in the block), `inferred_level` (SPI calls it Level I housing and the locator calls the MSF the Level I facility). `researcher_review`: decided by the researcher; see `note`. Blank when no source places the unit in a facility. |
| `facility_source`, `facility_page`, `facility_quote` | Source of the facility. |
| `program` | Program or mission as stated, with the source's date. |
| `from_building_key` | Key of a building-inventory record that is this unit rather than a building. |

`locations/places.csv`:

| Column | Meaning |
| :--- | :--- |
| `place`, `place_name` | Building number and name as sources write them. |
| `kind` | `building` or `other structure`. |
| `aliases` | Other IDs sources use for the place. |
| `placeholder` | `yes` for a building a source counts without naming. |
| `facility_as_written`, `facility_source` | The facility as a source writes it, and its source. |
| `facility_key` | The facility `facility_as_written` names; blank when it names none. |
| `record_covers` | `several buildings` when one record covers several buildings or units. |
| `use`, `program`, `beds`, `year_built` | Every value sources state; programs and beds carry the source's date. `use` comes from sources other than SPI. |
| `sqft`, `spi_structure_type` | Size and structure type in SPI. |
| `spi_structure_number`, `spi_agency_structure_no`, `spi_real_property_number` | SPI identifiers as entered. |
| `conflicts` | Columns where sources disagree. |
| `n_sources`, `sources` | Sources naming the place. |

`locations/place_parts.csv`:

| Column | Meaning |
| :--- | :--- |
| `part_type`, `part` | `wing`, `side`, `section` or `post`, and its letter or name. |
| `names` | Names sources write for the part. |
| `basis` | How the part is known. Written: `written` (a source names the part). Inferred: `inferred_name` (read from unit names, e.g. COR 4A1L and 4A1R), `inferred_only_record` (the wing is written, and the one large SPI record is the only one it could be in). `researcher_review`: decided by the researcher; see `note`. |
| `from_building_key` | Key of a building-inventory record that is this part. |

`locations/place_sets.csv`: one row per place in a set of buildings that a unit could be in, most often buildings of one design. `basis` is `written` when SPI describes the buildings identically and its name gives the yard or design, or `inferred_count` when SPI's records differ by up to 3% in floor area and the institution has as many footprints of the design as records in the set, or (CRC) when CDCR's count of the institution's housing units matches SPI's dormitory records.

`locations/unit_links.csv`:

| Column | Meaning |
| :--- | :--- |
| `target_key`, `target_table` | The place, part or set the unit links to, and its table (`places`, `place_parts`, `place_sets`). |
| `level` | The floor of the building the unit occupies, where a source gives it. |
| `relation` | `same as building` (the unit is the building), `part of building` (a wing, side or floor of it), `part of group` (the target record covers several buildings, the unit's among them), `one of these buildings` (the unit is in one building of the set), or `one of several buildings` (one of several places). |
| `basis` | How the link is known. Written: `written` (a source names the unit with the building, group, yard or design). Inferred: `inferred_name` (the unit's name, abbreviation or number matches the record's; no source writes them together), `inferred_count` (each yard's unit count fits only one design or set of buildings), `inferred_only_record` (the only record the unit could be in), `inferred_page_order` (the unit's log sheets take another unit's place in the weekly run of pages). `researcher_review`: the sources conflict and the researcher decided; see `note`. |

`locations/footprint_places.csv`:

| Column | Meaning |
| :--- | :--- |
| `footprint_id` | The footprint in `building_heights.csv`. |
| `relation` | `same as building` or `footprint covers several places`. |
| `basis` | `written` (the OSM name is the SPI building code, e.g. 3A01) or `inferred_name` (the OSM name carries the SPI building letter or number, or matches the SPI name). |
| `source`, `source_name`, `place_name` | The OpenStreetMap way, its name, and the place's name. |

`locations/footprint_sets.csv`:

| Column | Meaning |
| :--- | :--- |
| `n_places`, `n_candidate_footprints` | Places in the set and footprints of the same prototype at the institution. |
| `shared_with_sets` | Another set with the same candidate footprints. |
| `housing_prototype`, `stories`, `stories_range` | As in `building_heights.csv`, shared by the candidates. |
| `roof_p50_ft_min`, `roof_p50_ft_max`, `footprint_sqft_min`, `footprint_sqft_max` | Range across the candidates. |
| `footprint_ids` | The candidate footprints. |
| `basis` | `inferred_count`: the prison has as many footprints of this housing design as places in the set(s); see `n_candidate_footprints`, `n_places`, `shared_with_sets`. |

`locations/cooling_id_links.csv`: one row per building ID in `data/heat/cooling/housing_cooling_equipment_2024.csv` that the table's own ID doesn't tie to a place.

| Column | Meaning |
| :--- | :--- |
| `cooling_building_id`, `cooling_place_key` | The building ID as CDCR prints it, and the key it has in the cooling table. |
| `candidate_place_keys` | The place or places the ID may be. |
| `relation` | `same as building` (the ID is the place), `part of group` (the place is an SPI record covering several buildings, the ID's among them), or `one of these buildings` (the ID is one of the candidates; the IDs and candidates are matched as a set, not one to one). |
| `basis` | Written: `written` (a source names the ID with the building). Inferred: `inferred_count` (the prison's unlinked IDs of a type match its unlinked buildings in number), `inferred_name` (the equipment description or a source's name matches the building's), `inferred_numbering` (the ID falls inside the SPI record's number range), `inferred_only_record` (the only building it could be), `inferred_readings` (the heat-log temperatures pick out the cooled buildings: they stay cooler than the institution's other buildings on the same days and hours). |

`locations/cooling_types.csv`: one row per building or part given a cooling type by a source other than the Aug 2024 cooling table. A statement about a whole institution or facility is written as one row per building it covers. A statement about a housing unit linked to a set of buildings is written as one row for that unit.

| Column | Meaning |
| :--- | :--- |
| `place_key` | The place, or the part (`{place_key}:{part}`), the type applies to; blank for a unit row. |
| `unit_key` | The housing unit the type applies to, for a unit linked only to a set of buildings; blank otherwise. Its type replaces the set's types for that unit. |
| `cooling_type` | `evaporative`, `mechanical` or `ventilation only`, as in the cooling table. |
| `relation` | `fills gap` (applies only where the cooling table and `cooling_id_links.csv` give the building no type) or `replaces table type` (the table's equipment serves only a small part of the building, such as one window unit; see `note`). |
| `applies_from`, `applies_to` | First and last date the type applies, for a building whose cooling changed in 2024; blank when it applied all year. |
| `basis` | As in `cooling_id_links.csv`. |

`locations/place_cooling_types.csv`: one row per place (or part) or housing unit, cooling type and date window. A place with several types has a row for each.

| Column | Meaning |
| :--- | :--- |
| `place_key` | The place, or the part (`{place_key}:{part}`); blank for a unit row. |
| `unit_key` | The housing unit, for a `cooling_types.csv` unit row; blank otherwise. Join a reading on `unit_key` first, and on `place_key` (rows where it is not blank) when its unit has no row. |
| `cooling_type` | `evaporative`, `mechanical` or `ventilation only`. |
| `type_from` | The table the type comes from, the first that gives one: `cooling_table` (`data/heat/cooling/housing_cooling_equipment_2024.csv`, by `place_key`), `cooling_id_links` (the place is a candidate of a cooling ID; it takes the ID's types), or `cooling_types` (a `fills gap` row, or a `replaces table type` row). |
| `applies_from`, `applies_to` | As in `cooling_types.csv`; blank when the type applied all year. |

## Provenance

| Table | Source | Script and inputs | Covered through |
| :--- | :--- | :--- | :--- |
| `building_heights`, `building_footprints` | [USGS 3DEP EPT](https://registry.opendata.aws/usgs-lidar/), [FEMA USA Structures](https://disasters.geoplatform.gov/), [Overture Maps](https://overturemaps.org/), [USDA NAIP](https://naip-usdaonline.hub.arcgis.com/) | `scrapers/buildings/heights/`, with the hand decisions in the same folder; RAPT prison boundaries, SPI cross-checks; downloads (about 2 GB) go to `.cache/building_heights/` | 2023 LiDAR / 2024 NAIP |
| `mpar_projects` | [Master Plan Annual Reports](https://www.cdcr.ca.gov/fpcm/) | `scrapers/buildings/extract_mpar_projects.py`; PDFs in `sources/cdcr_facilities_planning/` | 2025 report |
| `mpar_envelope_last_completed` | Same | Transcribed by hand | 2025 report |
| `infrastructure_plan_profiles_2026`, `condition_assessment_2026`, `condition_assessment_rank_2026` | [Infrastructure Master Plan](https://www.cdcr.ca.gov/fpcm/cdcr-infrastructure-master-plan/) | Transcribed by hand | May 2026 |
| `spi_cdcr_structures` | [SPI](https://services8.arcgis.com/a4GMqC2tQHvYiVtK/arcgis/rest/services/SPIPublicMapViewer/FeatureServer/1) | `scrapers/buildings/fetch_spi_structures.py` | Oct 6, 2026 |
| `building_mentions` | The sources under Files; PDFs and saved pages in `sources/prea/`, `sources/cdcr_web/`, `sources/heat_cooling/` | Transcribed by hand, plus equipment rows from `scrapers/heat/cooling/extract_housing_cooling_types.py` | Oct 2026 |
| `locations/places` | SPI, `building_mentions`, [OpenStreetMap](https://www.openstreetmap.org/) | `scrapers/buildings/build_places.py`; `sources/openstreetmap/osm_cdcr_buildings.csv`. Three places named only in heat-log headers (Dec 2026) come from their `building_mentions` rows | Dec 2026 |
| `locations/facilities`, `housing_units`, `place_parts`, `place_sets`, `unit_links` | The sources under Files | Compiled by hand; `place_sets` count-matched sets from `building_heights` | Dec 2026 |
| `locations/cooling_id_links`, `cooling_types` | The sources under Files | Compiled by hand | Dec 2026 |
| `locations/place_cooling_types` | `data/heat/cooling/housing_cooling_equipment_2024.csv`, `cooling_id_links`, `cooling_types` | `scrapers/buildings/link_cooling_places.py` (also adds `place_key` to the cooling table) | Dec 2026 |
| `locations/footprint_places`, `footprint_sets` | OpenStreetMap, `building_heights`, `place_sets` | `scrapers/buildings/heights/build_footprint_places.py` | Nov 2026 |

## References

California Department of Corrections and Rehabilitation, Facilities Planning, Construction and Management. (2020–2025). *Master Plan Annual Report*.

California Department of Corrections and Rehabilitation, Facility Planning, Construction and Management. (2026, May). *Infrastructure Master Plan* and Appendices 1–3. https://www.cdcr.ca.gov/fpcm/cdcr-infrastructure-master-plan/

California Department of Corrections and Rehabilitation. (2018–2026). *PREA Audit Reports*. https://www.cdcr.ca.gov/prea/prea/reports-audits/ (2016–2019 reports: https://www.cdcr.ca.gov/wp-content/uploads/sites/186/2019/06/{code}-{year}-prea-report.pdf)

California Department of Corrections and Rehabilitation. (2026). *Facility Locator* [Institution web pages]. https://www.cdcr.ca.gov/facility-locator/

Department of General Services, Real Estate Services Division. (2026). *Statewide Property Inventory* [Structure layer, SPI Public Map Viewer]. https://services8.arcgis.com/a4GMqC2tQHvYiVtK/arcgis/rest/services/SPIPublicMapViewer/FeatureServer/1

Federal Emergency Management Agency (FEMA) & Oak Ridge National Laboratory. *USA Structures* [Building footprints] & *Prison Boundaries* (HIFLD / RAPT). https://disasters.geoplatform.gov/

Overture Maps Foundation. *Overture Maps Building Theme*. https://overturemaps.org/

U.S. Department of Agriculture, Farm Production and Conservation Business Center. (2024). *National Agriculture Imagery Program (NAIP)*. https://naip-usdaonline.hub.arcgis.com/

U.S. Geological Survey. (2014–2023). *3D Elevation Program (3DEP) Entwine Point Tiles*. https://registry.opendata.aws/usgs-lidar/
