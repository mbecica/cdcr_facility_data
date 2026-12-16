#!/usr/bin/env python3
"""
Build the building inventory from the state property inventory and building
mentions.

Reads:
  data/buildings/spi_cdcr_structures.csv  every CDCR structure in the DGS Statewide
                                   Property Inventory (scrapers/buildings/fetch_spi_structures.py)
  data/buildings/building_mentions.csv    one row per place another source names a
                                   specific building or housing unit

Used by scrapers/buildings/build_places.py, which calls build() and writes
data/buildings/locations/places.csv; this script no longer writes a table of its own (run it
for a summary).
  Columns of build(): building_key, cdcr_code, building, building_name, aliases,
           placeholder, facility, use, program, beds, year_built, sqft,
           spi_structure_type, spi_structure_number, spi_agency_structure_no,
           spi_real_property_number, conflicts, n_sources, sources,
           facility_cites (source and page of every mention that gives a
           facility, ";"-joined)

Keys:
  - `{cdcr_code}-{building}` for a numbered building. SPI building numbers come
    from `agency_structure_no` with prefixes such as "BLDG." or "SQ-B-" removed,
    or from the structure name ("BLDG 321 - 270 HOUSING"). Five-digit DGS serial
    numbers (e.g. 14598) are not CDCR numbers and are ignored. A structure SPI
    describes as two housing units ("FACILITY A HOUSING BUILDING #1 & 2",
    "A1 AND A2 HOUSING UNITS") is building "A1/A2"; so is a record listing several
    buildings ("492.1, 492.2, 492.3", CTF "NORTH FACILITY SA, SB, SC, SD"). Notes and
    prefixes in agency numbers ("Y1 SEE BLOCK 24", "MOD H1") are dropped, and CMC's
    letter codes ("HOUSING UNIT BLDG. 1 (AA)") become units unless the agency
    number's suffix disagrees. A number shared by several
    SPI structures stays with the one housing structure among them, if there
    is exactly one.
  - `{cdcr_code}-spi{structure_number}` for an SPI structure with no usable
    number, or whose number is shared and can't be assigned.
  - `{cdcr_code}-{name-slug}` for a building other sources name but don't number.
  - `{cdcr_code}-ph-{placeholder_id}` for placeholders: one per building a source
    counts without naming (e.g. "all eight of Facility A's housing units").
    These are this project's identifiers, not CDCR's, and `placeholder` is `yes`.

A mention joins an SPI structure when its building number matches (ignoring
hyphens, spaces and leading zeros), when it matches the housing unit SPI names
on the same row (LAC "3410 | HOUSING UNIT D-5" takes mentions of "D5"), or when
its name matches an SPI structure name that is unique at the institution.
Otherwise mentions merge only when they share a key. The IDs a building was
mentioned under are kept in `aliases`.

`facility`, `use`, `program`, `beds` and `year_built` list every distinct value
the sources state, separated by semicolons. Programs and beds change over time,
so each is followed by the date the source gives it, e.g. "ASU (2018-01)". `use` comes from mentions only; SPI's
own category is in `spi_structure_type`. SPI identifiers are kept as entered:
`spi_structure_number` (DGS's structure ID), `spi_agency_structure_no` (the
agency's number, before prefixes are removed, including DGS serial numbers and
notes), and `spi_real_property_number` (DGS's ID for the property). `conflicts` names the columns where
sources disagree.
"""

import re
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPI = ROOT / 'data' / 'buildings' / 'spi_cdcr_structures.csv'
MENTIONS = ROOT / 'data' / 'buildings' / 'building_mentions.csv'

DGS_SERIAL = re.compile(r"^\d{5}(-[A-Z])?$")
ID = r"\d[A-Z]\d{1,2}[A-Z]?|[A-Z]?\d+[A-Z]{0,2}(?:\.\d+)?"
# Structures holding two housing units, e.g. SAC "FACILITY A HOUSING BUILDING #1 & 2"
# and PBSP "A1 AND A2 HOUSING UNITS", become building "A1/A2".
PAIRS = (
    re.compile(r"FACILITY ([A-Z]) HOUSING BUILDING\s*#\s*(\d+)\s*&\s*(\d+)"),
    re.compile(r"^([A-Z])(\d+) AND [A-Z]?(\d+) HOUSING UNITS"),
)


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def canon(x: str) -> str:
    """Comparison form of a building ID: no hyphens or spaces, no leading zeros."""
    x = re.sub(r"[\s-]", "", x.upper())
    return re.sub(r"(?<!\d)0+(?=\d)", "", x)


def spi_number(asn: str, name: str) -> str:
    for pat in PAIRS:
        if m := pat.search(name.upper()):
            f, x, y = m.groups()
            return f"{f}{x}/{f}{y}"
    a = re.sub(r"^(KITCHELL-?|MOD)\s*", "", asn.upper().strip())  # "MOD H1" -> H1
    a = re.sub(r"\s*BLDG?\.?$", "", a)
    a = re.sub(r"^(" + ID + r")\s+SEE\b.*$", r"\1", a)  # MCSP "Y1 SEE BLOCK 24" -> Y1
    # Several buildings on one record: "492.1, 492.2, 492.3" -> 492.1/492.2/492.3
    if re.fullmatch(r"(" + ID + r")(\s*,\s*(" + ID + r"))+", a):
        return "/".join(x.strip() for x in a.split(","))
    # ...or listed at the end of the name, CTF "NORTH FACILITY SA, SB, SC, SD"
    if m := re.search(r"\b([A-Z]{2}(?:,\s*[A-Z]{2})+)$", name.upper().strip()):
        return "/".join(x.strip() for x in m.group(1).split(","))
    a = re.sub(r"^(BLDG\.?|BUILDING\s*(NO\.?)?\s*#?|SQ-B-)\s*", "", a).strip()
    a = re.sub(r"^(\d+)\s+([A-Z])$", r"\1\2", a)  # "405 A" -> 405A
    if m := re.match(r"^(" + ID + r")\s{2,}\S", a):  # "507     BID PACKAGE 5" -> 507
        a = m.group(1)
    if a and not DGS_SERIAL.match(a) and re.fullmatch(ID, a):
        return a
    # "<type> BUILDING#N" at the end of a name counts buildings of that type, not
    # a building number (FOL "METAL FABRICATION BUILDING#1", whose #2 and #3 are
    # I04 and I05; SAC "VOCATIONAL EDUCATION LANDSCAPING BLDG#1")
    if re.search(r"\S\s+(?:BLDG\.?|BUILDING)\s*#\s*\d+$", name.upper().strip()):
        return ""
    m = re.search(r"\b(?:BLDG\.?|BUILDING(?:\s+NO\.)?)\s*#?\s*(" + ID + r")\b", name.upper())
    if m:
        return m.group(1)
    m = re.match(r"^([A-Z]-?\d{1,2}) HOUSING UNIT$", name.upper().strip())  # CIW "H-12 HOUSING UNIT"
    return m.group(1).replace("-", "") if m else ""


def spi_units(name: str, building: str, asn: str = "") -> str:
    """Housing units an SPI structure holds: "HOUSING UNIT C-7, C-8" -> C7;C8,
    "HOUSING UNIT 16" -> 16, building "A1/A2" -> A1;A2."""
    if "/" in building:
        return ";".join(canon(u) for u in building.split("/"))
    # CMC "HOUSING UNIT BLDG. 1 (AA)": the letter code in parentheses, unless the
    # agency number's suffix gives a different letter (CMC 14939-M is named "(N)")
    if m := re.search(r"HOUSING UNIT.*\(([A-Z]{1,2})\)$", name.upper().strip()):
        suffix = re.match(r"^\d{5}-([A-Z]{1,2})$", asn.upper().strip())
        if not suffix or suffix.group(1) == m.group(1):
            return m.group(1)
        return ""
    m = re.search(r"HOUSING UNIT\s+([A-Z]-?\d{1,2}(?:\s*,\s*[A-Z]-?\d{1,2})*)\b", name.upper())
    if m:
        return ";".join(canon(u) for u in m.group(1).split(","))
    m = re.search(r"HOUSING UNIT\s+(?:NO\.?\s*)?(\d{1,2})$", name.upper().strip())  # RJD "HOUSING UNIT 16"
    return m.group(1) if m else ""


def joined(values) -> str:
    return ";".join(dict.fromkeys(str(v) for v in values if v not in ("", None)))


def dated(g: pd.DataFrame, col: str) -> str:
    """Values of `col` with the date each source gives them, e.g. "ASU (2018-01);EOP (2019-07)"."""
    g = g[g[col] != ""].sort_values("as_of")
    return joined(f"{v} ({d})" if d else v for v, d in zip(g[col], g["as_of"]))


def load_spi() -> pd.DataFrame:
    s = pd.read_csv(SPI, dtype=str).fillna("")
    s["building"] = [spi_number(a, n) for a, n in zip(s.agency_structure_no, s.structure_name)]
    # A housing structure whose agency number is just letters (CTF "SV" Fremont Dormitory)
    letters = (s.building == "") & s.structure_type.str.contains("DORMITORY") & s.agency_structure_no.str.fullmatch(r"[A-Z]{1,2}")
    s.loc[letters, "building"] = s.loc[letters, "agency_structure_no"]
    s["unit"] = [spi_units(n, b, a) for n, b, a in zip(s.structure_name, s.building, s.agency_structure_no)]
    # A number shared by several structures stays with the one housing structure
    # among them (CEN 325 is Housing Unit A-5 and also its exercise yards); if
    # none or several are housing, no structure keeps it.
    grp = s[s.building != ""].groupby(["cdcr_code", "building"])
    size = grp.building.transform("size")
    n_dorm = grp.structure_type.transform(lambda t: (t == "DORMITORY").sum())
    drop = (size > 1) & ~((n_dorm == 1) & (s.loc[size.index, "structure_type"] == "DORMITORY"))
    s.loc[drop[drop].index, ["building", "unit"]] = ""
    s["building_key"] = [
        f"{c}-{b}" if b else f"{c}-spi{n}"
        for c, b, n in zip(s.cdcr_code, s.building, s.structure_number)
    ]
    return s


def lookups(s: pd.DataFrame) -> dict:
    """(cdcr_code, comparison form) -> SPI building key, for numbers, units, and unique names."""
    out = {}
    for c, b, k in zip(s.cdcr_code, s.building, s.building_key):
        if b:
            out[(c, canon(b))] = k
    units = s.assign(u=s.unit.str.split(";")).explode("u")
    units = units[units.u.fillna("") != ""]
    counts = units.groupby(["cdcr_code", "u"]).size()
    for c, u, k in zip(units.cdcr_code, units.u, units.building_key):
        if counts[(c, u)] == 1:
            out.setdefault((c, u), k)
    counts = s[s.structure_name != ""].groupby(["cdcr_code", "structure_name"]).size()
    for c, n, k in zip(s.cdcr_code, s.structure_name, s.building_key):
        if n and counts[(c, n)] == 1:
            out.setdefault((c, "NAME:" + slug(n)), k)
    return out


# Mention IDs that are housing-unit names and only collide with an SPI agency number.
# MCSP's SPI letter+digit numbers are a building series (A3, B8, C4 are clothing
# exchanges; B6 "Vocational Landscaping Modular", B7 "B7 - Mental Health"), while
# Coleman's "housing unit B7" and "Facility B6" are units 7 and 6 on Facility B.
NO_SPI_JOIN = {("MCSP", "B6"), ("MCSP", "B7")}

# Mention IDs that name an SPI structure SPI doesn't number that way (user, link
# review Nov 19 2026). HDSP: MPAR "Buildings 351 and 455; Housing and
# Administrative Segregation Unit" = SPI 50401 "Administrative Segregation Housing
# Unit" (no agency number). FOL: MPAR "Building 4" (ASU medication room) = SPI H04
# "Cell Block #4" (Unit 4 is the ASU).
# Cooling-table (CMMS) IDs (cooling-ID review, user Nov 23 2026). COR: CDCR service requests in the 2024 heat
# packages give the Building as the CMMS ID and name the unit: 401B = 4B1L (COR_MSR_0524 p21), 402B = 4B2L/4B2R
# (0524 p52, p80-81; 0924 p101-102), 413A = 4A3L (0624 p120), 414A = 4A4R (0524 p19, p75); 403B, 404B, 411A,
# 412A by the numbering those pairs show (40xB = 4B0x, 41xA = 4A0x; user chose it, no source names them).
# CMC: M = Building 5, N = Building 6 by the SPI name (user; SPI agency numbers say the opposite).
# ASUs (cooling-ID review, user Nov 30 2026): every standard ASU with a type in the cooling table is mechanical
# (CAL 360, CEN 346, SVSP 468, KVSP 360/361), and each of these prisons has one unpaired mechanical ID and an ASU with
# no cooling row: SAC XA52, PVSP 455 (its only unpaired ID), LAC ASU6 (the ID names an ASU), SATF 391 (asset description
# "NEW AD-SEG AIR COND. UNIT").
# PBSP H15 (4 "AIR CONDITIONER" units, the shape of SATF 391 and SAC XA52) = the ASU (user Nov 30).
# LAC 33A = Housing Unit B-5 (SPI 3310), 34A = D-5 (SPI 3410) by the numbering (user Nov 30; both IDs evaporative).
SAME_BUILDING = {("SAC", "XA52"): "SAC-spi50399", ("PVSP", "455"): "PVSP-spi50364", ("LAC", "ASU6"): "LAC-spi50273",
                 ("SATF", "391"): "SATF-spi50368", ("PBSP", "H15"): "PBSP-spi50408", ("LAC", "33A"): "LAC-3310", ("LAC", "34A"): "LAC-3410",
                 ("HDSP", "455"): "HDSP-spi50401", ("FOL", "4"): "FOL-H04",
                 ("COR", "401B"): "COR-4B01", ("COR", "402B"): "COR-4B02",
                 ("COR", "413A"): "COR-4A03", ("COR", "414A"): "COR-4A04",
                 ("COR", "403B"): "COR-4B03", ("COR", "404B"): "COR-4B04",
                 ("COR", "411A"): "COR-4A01", ("COR", "412A"): "COR-4A02",
                 ("CMC", "M"): "CMC-5", ("CMC", "N"): "CMC-6"}


def mention_key(row, look: dict) -> str:
    c = row["cdcr_code"]
    if row["placeholder_id"]:
        return f"{c}-ph-{row['placeholder_id']}"
    if (c, row["building"]) in SAME_BUILDING:
        return SAME_BUILDING[(c, row["building"])]
    if (c, row["building"]) in NO_SPI_JOIN:
        return f"{c}-unit-{row['building']}"
    if row["building"]:
        for part in [row["building"], *row["building"].split("/")]:
            if (c, canon(part)) in look:
                return look[(c, canon(part))]
        return f"{c}-{row['building']}"
    return look.get((c, "NAME:" + slug(row["building_name"])), f"{c}-{slug(row['building_name'])}")


def build() -> pd.DataFrame:
    s = load_spi()
    look = lookups(s)
    m = pd.read_csv(MENTIONS, dtype=str).fillna("")
    m["building_key"] = m.apply(mention_key, axis=1, look=look)
    spi_rows = pd.DataFrame({
        "building_key": s.building_key, "cdcr_code": s.cdcr_code, "building": s.building,
        "building_name": s.structure_name.str.title(), "year_built": s.yr_built,
        "sqft": s.sqft, "spi_structure_type": s.structure_type,
        "spi_structure_number": s.structure_number,
        "spi_agency_structure_no": s.agency_structure_no,
        "spi_real_property_number": s.real_property_number, "source": "SPI",
    })
    allrows = pd.concat([spi_rows, m], ignore_index=True).fillna("")
    rows = []
    for key, g in allrows.groupby("building_key", sort=True):
        spi = g[g.source == "SPI"]
        ment = g[g.source != "SPI"]
        building = spi.building.iloc[0] if len(spi) else ment.building.iloc[0]
        row = {
            "building_key": key,
            "cdcr_code": g.cdcr_code.iloc[0],
            "building": building,
            "building_name": joined(g.building_name),
            "aliases": joined(b for b in ment.building if b and b != building),
            "placeholder": "yes" if ment.placeholder_id.any() else "",
            "facility": joined(ment.facility),
            "facility_cites": joined(f"{fs} p{fp}" if fp else fs for fs, fp, fv in
                                     zip(ment.source, ment.page, ment.facility) if fv),
            "use": joined(ment.use),
            "program": dated(ment, "program"),
            "beds": dated(ment, "beds"),
            "year_built": joined(g.year_built),
            "sqft": joined(spi.sqft),
            "spi_structure_type": joined(spi.spi_structure_type),
            "spi_structure_number": joined(spi.spi_structure_number),
            "spi_agency_structure_no": joined(spi.spi_agency_structure_no),
            "spi_real_property_number": joined(spi.spi_real_property_number),
        }
        row["conflicts"] = ";".join(c for c in ("facility", "use", "year_built") if ";" in row[c])
        row["n_sources"] = g.source.nunique()
        row["sources"] = joined(g.source)
        rows.append(row)
    return pd.DataFrame(rows)


def main():
    out = build()
    linked = out[(out.sources.str.contains("SPI")) & (out.sources != "SPI")]
    print(f"{len(out)} buildings: "
          f"{(out.sources == 'SPI').sum()} SPI only, {len(linked)} SPI plus other sources, "
          f"{(~out.sources.str.contains('SPI')).sum()} other sources only; "
          f"{(out.conflicts != '').sum()} with conflicts")


if __name__ == "__main__":
    main()
