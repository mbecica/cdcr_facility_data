"""Write the raw heat-log tables from the scan's working files.

Input: the scan's working files in notes/heat_log_scan/ (not published): readings.csv, adjudications.csv,
transcripts/, date_fixes.csv, unit_string_notes.csv, unit_string_page_fixes.csv, outdoor_cells.csv,
multi_value_cells.csv and the threshold-gate lists in gate/; for the outdoor logs (CDCR 2030 Outside
Temperature Record, CIW Watch Commander checklists) notes/outdoor_scan/full/final_cells.csv and
final_pages.csv (written by notes/outdoor_scan/finalize.py) and final_activations.csv (activations.py):
Stage 1 activation/deactivation times from the printed Stage 1 line and the margin notes; for the A/C Down Logs,
notes/heat_log_scan/ac_events/final_ac_events.csv: A/C down and back-up times from the form's A/C Down Time and
A/C Up Time fields and its notes. The published starting point is the output of
this script; the location builder (scrapers/heat/heat_plan_2024/locations/) and scrapers/heat/heat_plan_2024/build_heat_log_clean.py read
only the published files.
Output: OUT/{log_type}/raw/{cdcr_code}.csv, pages.csv and coverage.csv per log type, and
OUT/activations/raw/outside_logs.csv and OUT/ac_outage/events.csv
(OUT defaults to data/heat/heat_plan_2024).

Raw means as transcribed and adjudicated, nothing cleaned. Rows left out:
struck cells and every cell on a struck day (never published), and copies the
scan's build already dropped (struck copies with an unstruck twin, days dated in
another scanned month's package, byte-identical rescans).

    python3 scrapers/heat/heat_plan_2024/build_heat_log_raw.py [OUT_DIR]
"""
import csv
import datetime as dt
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SCAN = REPO / "notes" / "heat_log_scan"
OUTDOOR = REPO / "notes" / "outdoor_scan" / "full"

# Package names keep the prison code as CDCR wrote it (e.g. SQRC_MSR_0524); cdcr_code is the
# repo's code from data/institutions.csv, with alias_codes mapped to it (SQRC -> SQ).
ALIAS = {a.strip(): r["cdcr_code"] for r in csv.DictReader(open(REPO / "data" / "institutions.csv", newline=""))
         for a in r["alias_codes"].split(";") if a.strip()}


def code(c):
    return ALIAS.get(c, c)

# A/C outage logs: CMF "A/C Down Log" (Attachment C-2) pages and the CIW CTC
# room lines written during a central A/C failure (layouts.md).
AC_PAGES = {("CMF_MSR_0724", p) for p in (27, 28, 29, 30, 119, 120, 121, 122, 123, 158, 159, 160)}
AC_ROWS = {("CIW_MSR_0824", 106)}  # only the room lines (unit names a room)

# Outside readings written on inside-log sheets (Specific Location "Outside"), checked on the
# page images (outdoor_cells.csv): published as log type "outdoor", never as indoor readings.

FORM = {"2031": "cdcr_2031"}  # other form codes are published as they are

READ_BASIS = {
    "second read agrees": "two_reads_agree",
    "pair agrees": "two_reads_agree",
    "pair agrees, one unsure": "two_reads_agree",
    "Claude read, pair agrees": "two_reads_agree",
    "Claude read, one reader agrees": "two_reads_agree",
    "pair agrees, Claude checked": "two_reads_agree",
    "pair disputed, Claude decided": "dispute_decided",
    "Claude read": "single_read",
    "single read": "single_read",
    "adjudicated": "adjudicated",
    "adjudicated by context": "adjudicated_by_context",
}

# value_label: which of several values written for one place and time this row is.
# CRC zone logs label two thermometers on the page (WALL/HAND, each sometimes twice);
# where a cell holds two values the page doesn't explain (WSP CTC "72/72"), the
# transcript splits them into "(first value)"/"(second value)" lines -> value_1/value_2.
# Choosing between them is left to the cleaned layer.
# Two reads gave the same number but a reader marked it unsure ("74?"): published as clear
# with read_basis two_reads_agree_after_doubt, below 88 only; cells at
# 88 and above keep the ? unless the threshold gate found the tens digit certain (gate_ok_cells).
AGREED = {"second read agrees", "pair agrees", "pair agrees, one unsure", "Claude read, pair agrees",
          "pair agrees, Claude checked"}
DOUBT_MAX = 88

THERMOMETER = {"WALL": "wall", "WALL2": "wall_2", "HAND": "hand", "HAND2": "hand_2"}
VALUE_SUFFIX = re.compile(r"\s*\((first|second) value\)\s*$", re.I)

COLUMNS = ["package", "page", "cdcr_code", "housing_unit_as_written", "form", "day",
           "date_as_written", "date", "date_source", "time", "value_label",
           "temp_as_written", "temp_f", "status", "alt_f", "read_basis"]
# outdoor logs name a thermometer location, not a housing unit
UNIT_COL = {"outdoor": "location_as_written"}


def columns(lt):
    return [UNIT_COL.get(lt, c) if c == "housing_unit_as_written" else c for c in COLUMNS]


def package(source_file):
    return re.sub(r"(_Redacted)?(_R)?\.pdf$", "", source_file)


def num(v):
    """70.0 -> 70 (alt_f has no as-written form)."""
    f = float(v)
    return str(int(f)) if f == int(f) else v


def temp_out(row):
    t = row["temp_f"]
    if t == "":
        return ""
    w = row["temp_as_written"]
    # keep the writer's decimals (72.0 written as 72.0); drop the build's .0 otherwise
    if re.search(r"\d\.\d", w):
        return t
    f = float(t)
    return str(int(f)) if f == int(f) else t


def outdoor_cells():
    """(package, page, date, time) -> row of outdoor_cells.csv."""
    p = SCAN / "outdoor_cells.csv"
    if not p.exists():
        return {}
    with open(p, newline="") as f:
        return {(r["package"], int(r["page"]), r["date"], r["time"]): r for r in csv.DictReader(f)}


def unit_fixes():
    """Unit strings that carry a reader's note -> the text as written (unit_string_notes.csv)."""
    with open(SCAN / "unit_string_notes.csv", newline="") as f:
        return {(r["cdcr_code"], r["unit_as_transcribed"]): r["housing_unit_as_written"] for r in csv.DictReader(f)}


def unit_page_fixes():
    """Pages whose unit string was misread, checked against the page image (unit_string_page_fixes.csv)."""
    p = SCAN / "unit_string_page_fixes.csv"
    if not p.exists():
        return {}
    with open(p, newline="") as f:
        return {(r["source_file"], int(r["page"]), r["unit_as_transcribed"]): r["housing_unit_as_written"]
                for r in csv.DictReader(f)}


def multi_value_cells():
    """Cells holding several values the page doesn't explain (multi_value_cells.csv, checked on the
    page image): (package, page, day, time) -> values in written order. Each value becomes a row."""
    p = SCAN / "multi_value_cells.csv"
    if not p.exists():
        return {}
    with open(p, newline="") as f:
        return {(r["package"], int(r["page"]), r["day"], r["time"]): r["values_in_order"].split(";")
                for r in csv.DictReader(f)}


def value_cell(v):
    """One written value -> (temp_f, status): '74' clear, '74?' unsure, '7?' (a digit missing) illegible."""
    v = v.strip()
    m = re.fullmatch(r"(\d\d+(?:\.\d+)?)(\?)?", v)
    if not m:
        return "", "illegible"
    f = float(m.group(1))
    temp = m.group(1) if "." in m.group(1) else str(int(f))
    return temp, "unsure" if m.group(2) else "clear"


# Threshold-gate lists (notes/heat_log_scan/gate/*.csv) find a cell by package, page, day, time
# and value_label; `unit_transcribed` (the unit as in readings.csv, before unit-string fixes)
# is filled only where several units share a page and that isn't enough.
# They never key on published unit strings.
def gate_key(pkg, page, o, r, cells):
    k = (pkg, str(page), o["day"], o["time"], o["value_label"])
    for u in ("", r["housing_unit_as_written"]):
        if k + (u,) in cells:
            return k + (u,)
    return None


def gate_ok_cells():
    """Agreed cells at 88+ whose tens digit a third, blind read found certain (threshold gate,
    gate/after_doubt_ok.csv): published like the <88 ones."""
    p = SCAN / "gate" / "after_doubt_ok.csv"
    if not p.exists():
        return set()
    with open(p, newline="") as f:
        return {(r["package"], r["page"], r["day"], r["time"], r["value_label"], r["unit_transcribed"])
                for r in csv.DictReader(f)}


def third_read_cells():
    """Single-read or adjudicated cells at 88+ where the threshold gate's blind read gave the
    same full value (gate/third_read_agrees.csv): published
    without the ?, status clear, read_basis unchanged."""
    p = SCAN / "gate" / "third_read_agrees.csv"
    if not p.exists():
        return set()
    with open(p, newline="") as f:
        return {(r["package"], r["page"], r["day"], r["time"], r["value_label"], r["unit_transcribed"])
                for r in csv.DictReader(f)}


def confirmed_cells():
    """Rows of third_read_agrees.csv from the QA grid read (answer starts "QA Nov 16 grid"): two blind
    readers gave the same full value with the tens digit certain, so the cell is published as
    two_reads_agree. Earlier gate rows keep their read_basis."""
    p = SCAN / "gate" / "third_read_agrees.csv"
    if not p.exists():
        return set()
    with open(p, newline="") as f:
        return {(r["package"], r["page"], r["day"], r["time"], r["value_label"], r["unit_transcribed"])
                for r in csv.DictReader(f) if r["answer"].startswith("QA Nov 16 grid")}


def value_alt_cells():
    """Cells at 88+ where the threshold gate's blind read had the same tens digit but another
    units digit, with no Stage II/III line between them
    (gate/value_alt.csv): published without the ?, status ambiguous, the
    gate's reading in alt_f, read_basis unchanged."""
    p = SCAN / "gate" / "value_alt.csv"
    if not p.exists():
        return {}
    with open(p, newline="") as f:
        return {(r["package"], r["page"], r["day"], r["time"], r["value_label"], r["unit_transcribed"]): r["alt_f"]
                for r in csv.DictReader(f)}


def researcher_cells():
    """Cells whose last adjudication row is the researcher's own decision."""
    last = {}
    with open(SCAN / "adjudications.csv", newline="") as f:
        for a in csv.DictReader(f):
            if a["time"] in ("date", "unit"):
                continue
            last[(a["pkg"], a["page"], a["day"], a["time"], a.get("unit") or "")] = a["reason"]
    return {k for k, r in last.items() if r.startswith("user")}


def skip_pages():
    """Pages the scan read and set aside: (package, page) -> reason."""
    out = {}
    for t in sorted((SCAN / "transcripts").glob("*.txt")):
        pkg = t.name.split("__")[0]
        for line in t.open():
            m = re.match(r"@p (\d+) \|.*\| skip (.*)", line.strip()) or re.match(r"@p (\d+) \| skip (.*)", line.strip())
            if m:
                out[(pkg, int(m.group(1)))] = m.group(2).strip()
    return out


def skip_kind(reason):
    # Readers phrased these several ways: "duplicate scan of p12", "duplicate of p57",
    # "duplicate: second scan of the same sheet as p22", "duplicate: earlier copy of p36".
    m = re.match(r"duplicate\b\D*?p(\d+)", reason)
    if m:
        return "duplicate_scan", m.group(1)
    return "no_inside_readings", ""


def main(out_dir):
    out = Path(out_dir)
    user = researcher_cells()
    gate_ok = gate_ok_cells()
    third_ok = third_read_cells()
    confirmed = confirmed_cells()
    value_alt = value_alt_cells()
    ufix = unit_fixes()
    pfix = unit_page_fixes()
    multi = multi_value_cells()
    printed = defaultdict(set)  # (package, page, date, day as published) -> printed weekdays
    with open(SCAN / "date_fixes.csv", newline="") as f:
        for fx in csv.DictReader(f):
            if fx.get("day_fixed"):
                printed[(fx["pkg"], fx["page"], fx["date"], fx["day_fixed"])].add(fx["day"])
    outdoor = outdoor_cells()
    outdoor_used = set()
    page_day = {}  # (package, page, date) -> the weekday as the page's rows give it
    rows_by = defaultdict(list)          # (log_type, cdcr) -> rows
    pages = defaultdict(lambda: {"units": Counter(), "forms": Counter(), "dates": set(), "n": 0, "cells": 0})
    dropped = Counter()
    for r in csv.DictReader(open(SCAN / "readings.csv", newline="")):
        pkg = package(r["source_file"])
        page = int(r["page"])
        if r["status"] == "struck" or r["day_struck"] == "yes":
            dropped["struck"] += 1
            continue
        unit = pfix.get((r["source_file"], page, r["housing_unit_as_written"]))
        if unit is None:
            unit = ufix.get((r["cdcr_code"], r["housing_unit_as_written"]), r["housing_unit_as_written"])
        label = ""
        m = VALUE_SUFFIX.search(unit)
        if m:
            unit = unit[:m.start()]
            label = "value_1" if m.group(1).lower() == "first" else "value_2"
        page_day.setdefault((pkg, page, r["date"]), r["day"])
        lt = "indoor"
        ok = outdoor.get((pkg, page, r["date"], r["time"]))
        if ok and r["temp_f"] != "" and float(r["temp_f"]) == float(ok["temp_as_written"]):
            lt = "outdoor"
            outdoor_used.add((pkg, page, r["date"], r["time"]))
        if (pkg, page) in AC_PAGES or ((pkg, page) in AC_ROWS and "room" in r["housing_unit_as_written"].lower()):
            lt = "ac_outage"
        t = r["time"]
        if t in THERMOMETER:
            label, t = THERMOMETER[t], ""
        basis = READ_BASIS.get(r["check"], r["check"])
        # adjudications use the printed weekday; a relabelled block has its written weekday in `day`
        for d in {r["day"]} | printed.get((pkg, r["page"], r["date"], r["day"]), set()):
            for u in ("", r["housing_unit_as_written"]):  # adjudications name a unit only on override lines
                if (pkg, r["page"], d, r["time"], u) in user:
                    basis = "researcher_review"
        o = {
            "package": pkg, "page": page, "cdcr_code": code(r["cdcr_code"]),
            "housing_unit_as_written": unit,
            "form": FORM.get(r["form"], r["form"]), "day": r["day"],
            "date_as_written": r["date_as_written"], "date": r["date"],
            "date_source": r["date_check"] or ("written" if r["date"] else ""),
            "time": t, "value_label": label,
            "temp_as_written": r["temp_as_written"], "temp_f": temp_out(r),
            "status": r["status"], "alt_f": num(r["alt_f"]) if r["alt_f"] else "",
            "read_basis": basis if r["temp_f"] != "" else "",
        }
        if (r["status"] == "unsure" and r["check"] in AGREED and basis == "two_reads_agree"
                and o["temp_f"] != "" and (float(o["temp_f"]) < DOUBT_MAX or gate_key(pkg, page, o, r, gate_ok))):
            o.update(status="clear", temp_as_written=o["temp_as_written"].replace("?", ""),
                     read_basis="two_reads_agree_after_doubt")
        elif r["status"] == "unsure" and gate_key(pkg, page, o, r, third_ok):
            o.update(status="clear", temp_as_written=o["temp_as_written"].replace("?", ""))
        elif r["status"] == "unsure" and gate_key(pkg, page, o, r, value_alt):
            o.update(status="ambiguous", temp_as_written=o["temp_as_written"].replace("?", ""),
                     alt_f=num(value_alt[gate_key(pkg, page, o, r, value_alt)]))
        if o["read_basis"] == "single_read" and gate_key(pkg, page, o, r, confirmed):
            o.update(read_basis="two_reads_agree")
        vals = multi.get((pkg, page, r["day"], r["time"])) if not r["housing_unit_as_written"].endswith("value)") else None
        if vals:
            for i, v in enumerate(vals, 1):
                temp, status = value_cell(v)
                rows_by[(lt, o["cdcr_code"])].append(dict(o, value_label=f"value_{i}", temp_as_written=v.strip(),
                                                          temp_f=temp, status=status, alt_f="",
                                                          read_basis="single_read" if temp else ""))
        else:
            rows_by[(lt, o["cdcr_code"])].append(o)
        p = pages[(lt, pkg, page)]
        p["units"][unit] += 1
        p["forms"][o["form"]] += 1
        p["cells"] += 1
        if r["temp_f"] != "":
            p["n"] += 1
        if r["date"]:
            p["dates"].add(r["date"])

    # outside readings that were never transcribed as cells: added from outdoor_cells.csv,
    # with the page's unit string and form (the readers noted each value; checked on the image)
    for (pkg, page, date, t), x in outdoor.items():
        if (pkg, page, date, t) in outdoor_used:
            continue
        src = pages.get(("indoor", pkg, page))
        if not src:
            raise SystemExit(f"outdoor cell on a page with no indoor rows: {pkg} p{page}")
        unit = src["units"].most_common(1)[0][0]
        o = {"package": pkg, "page": page, "cdcr_code": code(pkg.split("_")[0]), "housing_unit_as_written": unit,
             "form": src["forms"].most_common(1)[0][0], "day": page_day.get((pkg, page, date)) or dt.date.fromisoformat(date).strftime("%a"),
             "date_as_written": x["date_as_written"], "date": date, "date_source": "written", "time": t,
             "value_label": "", "temp_as_written": x["temp_as_written"], "temp_f": num(x["temp_as_written"]),
             "status": "clear", "alt_f": "", "read_basis": "two_reads_agree"}
        rows_by[("outdoor", o["cdcr_code"])].append(o)
        q = pages[("outdoor", pkg, page)]
        q["units"][unit] += 1
        q["forms"][o["form"]] += 1
        q["cells"] += 1
        q["n"] += 1
        q["dates"].add(date)

    outdoor_skips = outdoor_scan(rows_by, pages)
    if (OUTDOOR / "final_activations.csv").exists():
        (out / "activations" / "raw").mkdir(parents=True, exist_ok=True)
        with open(OUTDOOR / "final_activations.csv", newline="") as f:
            acts = list(csv.DictReader(f))
        for a in acts:
            a["cdcr_code"] = code(a["cdcr_code"])
        with open(out / "activations" / "raw" / "outside_logs.csv", "w", newline="") as f:
            w = csv.DictWriter(f, list(acts[0]))
            w.writeheader()
            w.writerows(acts)
    ac_events = SCAN / "ac_events" / "final_ac_events.csv"
    if ac_events.exists():
        with open(ac_events, newline="") as f:
            evs = list(csv.DictReader(f))
        (out / "ac_outage").mkdir(parents=True, exist_ok=True)
        with open(out / "ac_outage" / "events.csv", "w", newline="") as f:
            w = csv.DictWriter(f, list(evs[0]))
            w.writeheader()
            w.writerows(evs)

    for (lt, cdcr), rows in sorted(rows_by.items()):
        d = out / lt / "raw"
        d.mkdir(parents=True, exist_ok=True)
        if lt == "outdoor":  # keep the page's block and hour order (CIW checklists start at 2300)
            rows.sort(key=lambda o: (o["package"], o["page"], o.get("_block", "")))
        else:
            rows.sort(key=lambda o: (o["package"], o["page"], o["date"] or "9", o["housing_unit_as_written"], o["time"]))
        with open(d / f"{cdcr}.csv", "w", newline="") as f:
            w = csv.DictWriter(f, columns(lt), extrasaction="ignore")
            w.writeheader()
            w.writerows({UNIT_COL.get(lt, "housing_unit_as_written"): o["housing_unit_as_written"], **o} for o in rows)

    skips = skip_pages()
    for lt in sorted({k[0] for k in pages}):
        with open(out / lt / "pages.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["package", "page", "cdcr_code", "form",
                        "locations_as_written" if lt == "outdoor" else "housing_units_as_written", "first_date",
                        "last_date", "cells", "readings", "set_aside", "duplicate_of_page"])
            keys = [k for k in pages if k[0] == lt]
            if lt == "indoor":
                keys += [("indoor", pkg, pg) for (pkg, pg) in skips if ("indoor", pkg, pg) not in pages
                         and ("ac_outage", pkg, pg) not in pages]
            if lt == "outdoor":
                keys += [("outdoor", pkg, pg) for (pkg, pg) in outdoor_skips]
            for k in sorted(set(keys), key=lambda k: (k[1], k[2])):
                _, pkg, pg = k
                if k in pages:
                    p = pages[k]
                    ds = sorted(p["dates"])
                    w.writerow([pkg, pg, code(pkg.split("_")[0]), ";".join(p["forms"]), "; ".join(p["units"]),
                                ds[0] if ds else "", ds[-1] if ds else "", p["cells"], p["n"], "", ""])
                elif lt == "outdoor":
                    form, kind, dup = outdoor_skips[(pkg, pg)]
                    w.writerow([pkg, pg, code(pkg.split("_")[0]), form, "", "", "", 0, 0, kind, dup])
                else:
                    kind, dup = skip_kind(skips[(pkg, pg)])
                    w.writerow([pkg, pg, code(pkg.split("_")[0]), "", "", "", "", 0, 0, kind, dup])

    # unit-days are counted in the linked layer (location lookup), not from raw strings:
    # one unit can be written several ways, so raw strings would count it more than once
    cov = defaultdict(lambda: [set(), 0])
    for (lt, cdcr), rows in rows_by.items():
        for o in rows:
            if o["temp_f"] == "":
                continue
            c = cov[(lt, cdcr, o["date"][:7] or "undated")]
            c[0].add((o["package"], o["page"]))
            c[1] += 1
    for lt in sorted({k[0] for k in cov}):
        with open(out / lt / "coverage.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["cdcr_code", "month", "pages", "readings"])
            for k in sorted(k for k in cov if k[0] == lt):
                w.writerow([*k[1:], len(cov[k][0]), cov[k][1]])

    total = sum(len(v) for v in rows_by.values())
    print(f"{total} rows written ({dropped['struck']} struck cells left out)")
    for lt in sorted({k[0] for k in rows_by}):
        n = sum(len(v) for k, v in rows_by.items() if k[0] == lt)
        print(f"  {lt}: {n} rows, {len({k[1] for k in rows_by if k[0] == lt})} prisons")
    print(f"  pages set aside: {len(skips)}")


def outdoor_scan(rows_by, pages):
    """Add the outdoor scan's cells (finalize.py) to rows_by/pages; return the set-aside pages
    {(package, page): (form, set_aside, duplicate_of_page)}."""
    p = OUTDOOR / "final_cells.csv"
    if not p.exists():
        return {}
    skips = {}
    for r in csv.DictReader(open(OUTDOOR / "final_pages.csv", newline="")):
        if r["set_aside"]:
            if r["set_aside"] not in ("duplicate_scan", "no_outside_readings"):
                raise SystemExit(f"outdoor page not settled: {r['package']} p{r['page']} ({r['set_aside']})")
            skips[(r["package"], int(r["page"]))] = (r["form"], r["set_aside"], r["duplicate_of_page"])
    for i, r in enumerate(csv.DictReader(open(p, newline=""))):
        if r["status"] == "OPEN":
            raise SystemExit(f"outdoor cell not settled: {r['package']} p{r['page']} {r['block']} {r['time']}")
        pkg, page = r["package"], int(r["page"])
        o = {"package": pkg, "page": page, "cdcr_code": code(r["cdcr_code"]),
             "housing_unit_as_written": r["location_as_written"], "form": r["form"], "day": "",
             "date_as_written": r["date_as_written"], "date": r["date"], "date_source": r["date_source"],
             "time": r["time"], "value_label": "", "temp_as_written": r["temp_as_written"], "temp_f": r["temp_f"],
             "status": r["status"], "alt_f": r["alt_f"], "read_basis": r["read_basis"], "_block": f"{r['block']}{i:07}"}
        rows_by[("outdoor", o["cdcr_code"])].append(o)
        q = pages[("outdoor", pkg, page)]
        q["units"][r["location_as_written"]] += 1
        q["forms"][r["form"]] += 1
        q["cells"] += 1
        if r["temp_f"] != "":
            q["n"] += 1
        if r["date"]:
            q["dates"].add(r["date"])
    return skips


def check_inputs():
    """Stop with a plain message when the scan's working files aren't here (they are not published)."""
    if not (SCAN / "readings.csv").exists() or not (OUTDOOR / "final_cells.csv").exists():
        sys.exit("build_heat_log_raw.py: the scan's working files (notes/heat_log_scan/,\n"
                 "notes/outdoor_scan/full/) are not in this copy of the\n"
                 "repository; they are not published. The tables this script writes are published in\n"
                 "data/heat/heat_plan_2024/{indoor,outdoor,ac_outage}/ (raw/, pages.csv, coverage.csv), and the later\n"
                 "steps (scrapers/heat/heat_plan_2024/locations/, scrapers/heat/heat_plan_2024/build_heat_log_clean.py) start from those.")


if __name__ == "__main__":
    check_inputs()
    main(sys.argv[1] if len(sys.argv) > 1 else REPO / "data" / "heat" / "heat_plan_2024")
