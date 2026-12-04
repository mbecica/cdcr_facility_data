"""Write the cleaned indoor and A/C outage heat-log readings and the cleaned outdoor activations, locations and readings from the published raw tables.

Input: data/heat/heat_plan_2024/indoor/raw/{cdcr_code}.csv and indoor/locations.csv (and the same two in ac_outage/,
the logs kept while the air conditioning was down), plus two
manual review inputs in scrapers/heat_log_clean/:
- drops.csv: page-days whose readings are left out (package, page, housing_unit_as_written, date, reason).
  reason is one of
    other_month_package  the day is also on a sheet in the package for the date's own month
    sheet_change_day     the day is also on the next or previous sheet; the sheet whose printed week
                         holds the day is kept
    repeated_day         the same readings are repeated on a later sheet
    overlapping_sheet    two sheets for one unit cover the same week; each day is kept from one sheet
- value_fixes.csv: readings whose written value is a clear writing slip (temp_f_raw -> temp_f).
Output: OUT/indoor/clean/{cdcr_code}.csv (layer indoor) or OUT/ac_outage/clean/{cdcr_code}.csv (layer ac-outage);
OUT defaults to data/heat/heat_plan_2024. Both folders get the same rules from the same rule files; a run applies
the rule rows for its own folder's pages and stops on a rule row whose page is in neither folder.

Rules:
- Only cells with a reading; blank, illegible and redacted cells are left out.
- Every value in a multi-value cell stays as its own row with value_label, as in raw.
- A cell repeated on the same page (same string, date, time, value_label and temp_f) is kept once.
- Location columns come from indoor/locations.csv, with their basis columns (unit_source,
  place_relation, place_basis, level_source) so inferred values can be told from written ones.
- Two records for the same place and hour are both kept (e.g. CCI's weekly CDCR 2031 sheet and its
  hourly sheets, or two real logs for one section); `form` and `location_note` tell them apart.
- Doubtful readings keep their published value; `doubtful` = yes where raw status is unsure or
  ambiguous. raw keeps status, alt_f and read_basis.

A/C events (ac_events(), run with the ac-outage layer; input ac_outage/events.csv and ac_outage/locations.csv,
output OUT/ac_outage/clean/events.csv, one row per location, event (ac_down, ac_up), date and time):
- Each written statement (the form's A/C Down Time or A/C Up Time field, or a note) names the units it covers;
  a location is the unit and its written name ("G1" = "G-1"; CIW's CTC rooms 1310, 1318, 1320 apart, as in the readings);
  statements of the same location, event, date and time are one event (pages lists every page that gives it).
- A statement with a time but no date takes the date of a dated statement of the same unit, event and time in
  the package (CMF's Down Time field "1800" on the 7/6 and 7/7 sheets is G3's 7/5/24 1800, written in the notes);
  date_basis = inferred_same_time. A statement with no date and no time (a note that the A/C is working) is the
  event another statement on the same page gives for that unit. A note with no date and no time on a sheet
  whose readings are all on one day takes that day, time blank (CIW Aug p106, 8/3/24); date_basis =
  inferred_page_date. A statement that still has no date is left out and printed; raw keeps it.
- A unit with a back-up event and no down event before it (since its previous event) goes down at its first
  A/C Down Log reading after that previous event: the form says temperatures are recorded hourly once an A/C goes
  down. date_basis = inferred_first_reading (CMF G1 and G2: first readings 7/6/24 1000; the sheets' undated
  Down Time "1800" is G3's 7/5 start).
- Location columns from ac_outage/locations.csv for the statement's page and unit; a note naming a unit the page
  has no row for (CMF Jul p119, a G3 sheet, notes G1 and G2) takes the row of the same unit on another page.
  package, page and housing_unit_as_written are the statement that gives the date (a page that lists the unit first).
- doubtful = yes when every statement of the event is unsure or ambiguous.

Outdoor activations (outdoor_activations(); input outdoor/activations.csv, output OUT/outdoor/clean/activations.csv):
- Left out: thermometer calibration notes (32 F ice-water checks) and the rows listed in
  outdoor_activation_drops.csv (time_cell_overwrite: a time written over the printed hour, already a raw reading).
- Midnight: a deactivation before 0600 written in the same note or Stage 1 line as a later activation or reading
  moves to the next date (e.g. "on 0715 | off 0030", "89@2320 Deact@0020"). Separate notes keep their date.
- event_basis: written, or inferred_temp_note for a note that is only a temperature and time ("90° @ 1430").
  A bare 89-89.9 note becomes a deactivation when an alert is open (activation in the past 24 hours, no
  deactivation since) and no written deactivation is within 3 hours; a bare 90-90.9 note with no open alert
  becomes an activation. Other readings stay event = reading.
- One row per event: other_month_package (the day is also in the package for its own month, which is kept),
  same_event_two_sources (Stage 1 line and a note give the same event and time: one row, source joined, temp
  from whichever has it), repeated_event (same prison, date, event and time). Differing times are all kept.
- doubtful = yes where raw status is unsure or ambiguous.

Outdoor locations (outdoor_locations(); input outdoor/raw/, scrapers/heat_log_clean/outdoor_location_names.csv,
outdoor_sites.csv and indoor/locations.csv; output outdoor/locations.csv, one row per package, page and location_as_written, as in
indoor/locations.csv):
- location: the written name with spelling, case and abbreviations made uniform ("CMPX 2" -> "Complex II",
  "TWR 7" -> "Tower 7", "Centrol" -> "Central Control"); blank when nothing is written.
- site_key ({cdcr_code}-OUT-{site}): one thermometer site. site_basis says how the row got it:
  written               the page names the site (after the spelling clean-up)
  inferred_short_name   a shorter form of the prison's usual name ("Control" at VSP, "Complex II" at ASP, which
                        also writes "Complex II (Central Control)"); the prison has no other site with that word
  inferred_from_pages   nothing written; the site written on the nearest pages of the same package (both
                        neighbours agree), else the one site every written page of the package names, else blank
  inside_sheet          CCI's "Outside" rows on inside-log sheets: no site; unit_key and facility_key come from
                        indoor/locations.csv
  Names that may be one site but are never tied together on a page stay apart (CMC Watch Office / East Watch
  Office). MCSP's Main Control and Central Control are one log (the names fill each other's gaps in the same
  runs). CEN keeps two logs, Central Control and Complex Control (same hours, different readings).
- place_key, facility_key, place_relation, place_basis: where the site is in the prison, one row per site in
  scrapers/heat_log_clean/outdoor_sites.csv (outdoor readings are not joined to building attributes, so the region
  of the prison is enough). place_relation: at building, on roof of building, near building (the building
  the site is likely in or beside, by its kind; the region, not the spot), at one of group (a record covering
  several towers), in facility (no building record; the facility the name gives), near facility (no
  building record; the facility the site likely serves, by the prison's plan). place_basis:
  written               the place record (or facility) carries the name written on the log
  inferred_name         a near name (Central Operations for Central Control, the boiler room of the Central facility)
  inferred_only_record  the only record of that kind at the prison
  researcher_review     settled by the researcher
  Blank where no record or facility matches the name. Inside-sheet rows keep their unit and facility instead.

Outdoor readings (outdoor_readings(); input outdoor/raw/, outdoor/locations.csv and one manual review input in
scrapers/heat_log_clean/; output outdoor/clean/{cdcr_code}.csv, one row per reading):
- outdoor_drops.csv: readings left out, one reading (time given) or a whole page-day (time blank). reason:
    writing_slip       a digit missing or extra, such as "7" in a column of 70s; the value meant can't be known
    overlapping_sheet  the day is on two sheets of one thermometer; the researcher kept it from the other sheet
- Only cells with a reading. Location columns from outdoor/locations.csv; the thermometer is the site_key (or, for
  CCI's "Outside" rows on inside-log sheets, the unit_key).
- date_slip_page_order: a day-column whose written date is also on another column of the same thermometer and form in
  the package, and whose neighbouring columns in page order are the days before and after a day no column has, is that
  day (CHCF Aug p7 "8/13", between 8/11 and p8's 8/13, is 8/12). Printed when run.
- Evening rows: a form printed from the evening before (KVSP: 2200, 2300, 2400, then 0100; CIW's Watch Commander
  checklist: 2300, 2400, then 0100) is dated by its 0100-2100 rows; the rows before 0100 move to the day before.
- other_month_package: a reading in another month's package is left out when the package for the date's own month has
  the same thermometer, day and hour (tested on the column's date, before the evening move).
- The same day on two pages of one thermometer and form: a page that agrees with an earlier page on every hour they
  share (a copied sheet, or sheets that overlap at the change of sheet) adds only its other hours (repeated_reading);
  a page that differs from it is kept whole, as in indoor (two records for one hour).
- doubtful = yes where raw status is unsure or ambiguous; raw keeps status, alt_f and read_basis.

Usage (builds only the layer named; the others are left as they are):
    python3 scrapers/build_heat_log_clean.py indoor [OUT_DIR]
    python3 scrapers/build_heat_log_clean.py ac-outage [OUT_DIR]
    python3 scrapers/build_heat_log_clean.py outdoor-activations [OUT_DIR]
    python3 scrapers/build_heat_log_clean.py outdoor-locations [OUT_DIR]
    python3 scrapers/build_heat_log_clean.py outdoor-readings [OUT_DIR]
"""
import csv
import re
import sys
from collections import Counter, defaultdict

from datetime import date, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LAYERS = ('indoor', 'ac-outage', 'outdoor-activations', 'outdoor-locations', 'outdoor-readings')
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else REPO / 'data/heat/heat_plan_2024'
IND = REPO / 'data/heat/heat_plan_2024/indoor'
OUTD = REPO / 'data/heat/heat_plan_2024/outdoor'
ACD = REPO / 'data/heat/heat_plan_2024/ac_outage'
RULES = Path(__file__).resolve().parent / 'heat_log_clean'

LOC_COLS = ['facility_key', 'unit_key', 'unit_source', 'place_key', 'place_relation', 'place_basis', 'place_type', 'section',
            'level', 'level_source', 'part_key', 'room_type', 'room_type_source', 'spot_written', 'location_note']
COLS = (['package', 'page', 'cdcr_code', 'form', 'housing_unit_as_written'] + LOC_COLS
        + ['day', 'date', 'time', 'value_label', 'temp_f', 'doubtful'])


def rd(p):
    with open(p) as f:
        return list(csv.DictReader(f))


def main(d):
    """Clean the readings in folder d (indoor/ or ac_outage/): raw/ + locations.csv -> clean/."""
    loc = {(r['package'], r['page'], r['housing_unit_as_written']): r for r in rd(d / 'locations.csv')}
    own = {(r['package'], r['page']) for r in rd(d / 'pages.csv')}
    known = {(r['package'], r['page']) for x in (IND, ACD) for r in rd(x / 'pages.csv')}
    drops, fixes = {}, {}
    for r in rd(RULES / 'drops.csv'):
        drops[(r['package'], r['page'], r['housing_unit_as_written'], r['date'])] = r['reason']
    for r in rd(RULES / 'value_fixes.csv'):
        fixes[(r['package'], r['page'], r['housing_unit_as_written'], r['date'], r['time'], r['value_label'])] = r
    stray = [k for k in list(drops) + list(fixes) if k[:2] not in known]
    if stray:
        sys.exit(f'rule rows whose page is in neither indoor/ nor ac_outage/: {stray[:5]}')
    drops = {k: v for k, v in drops.items() if k[:2] in own}
    fixes = {k: v for k, v in fixes.items() if k[:2] in own}
    used_drops, used_fixes, n = set(), set(), Counter()
    out_dir = OUT / d.name / 'clean'
    out_dir.mkdir(parents=True, exist_ok=True)
    for f in sorted((d / 'raw').glob('*.csv')):
        rows, seen = [], set()
        for r in rd(f):
            if r['temp_f'] == '':
                n['no reading'] += 1
                continue
            dk = (r['package'], r['page'], r['housing_unit_as_written'], r['date'])
            if dk in drops:
                used_drops.add(dk)
                n['dropped: ' + drops[dk]] += 1
                continue
            fk = dk + (r['time'], r['value_label'])
            if fk in fixes:
                if r['temp_f'] != fixes[fk]['temp_f_raw']:
                    sys.exit(f'value fix no longer matches raw: {fk} raw {r["temp_f"]}')
                r['temp_f'] = fixes[fk]['temp_f']
                used_fixes.add(fk)
            l = loc.get((r['package'], r['page'], r['housing_unit_as_written']))
            if l is None:
                sys.exit(f'no locations.csv row for {r["package"]} p{r["page"]} {r["housing_unit_as_written"]!r}')
            r.update({c: l[c] for c in LOC_COLS})
            r['doubtful'] = 'yes' if r['status'] in ('unsure', 'ambiguous') else 'no'
            o = {c: r[c] for c in COLS}
            ck = (o['package'], o['page'], o['housing_unit_as_written'], o['date'], o['time'], o['value_label'], o['temp_f'])
            if ck in seen:
                n['dropped: repeated_cell'] += 1
                continue
            seen.add(ck)
            rows.append(o)
        n['kept'] += len(rows)
        with open(out_dir / f.name, 'w', newline='') as fh:
            w = csv.DictWriter(fh, fieldnames=COLS)
            w.writeheader()
            w.writerows(rows)
    missing_d = set(drops) - used_drops
    missing_f = set(fixes) - used_fixes
    if missing_d or missing_f:
        sys.exit(f'rules that matched no raw rows: {len(missing_d)} drops, {len(missing_f)} value fixes')
    for k, v in sorted(n.items()):
        print(f'{k}: {v:,}')


EV_COLS = (['package', 'page', 'cdcr_code', 'housing_unit_as_written'] + LOC_COLS
           + ['event', 'date', 'time', 'date_basis', 'doubtful', 'pages'])


def ac_events():
    loc = {(r['package'], r['page'], r['housing_unit_as_written']): r for r in rd(ACD / 'locations.csv')}
    norm = lambda s: s.replace('-', '').replace(' ', '').upper()
    by_norm = {}
    for (pkg, _, s), r in sorted(loc.items(), key=lambda kv: (kv[0][0], int(kv[0][1]))):
        by_norm.setdefault((pkg, norm(s)), r)
    st = rd(ACD / 'events.csv')
    for s in st:
        l = loc.get((s['package'], s['page'], s['housing_unit_as_written'])) or by_norm.get((s['package'], norm(s['housing_unit_as_written'])))
        if l is None:
            sys.exit(f'no ac_outage/locations.csv row for {s["package"]} p{s["page"]} {s["housing_unit_as_written"]!r}')
        s['_direct'] = (s['package'], s['page'], s['housing_unit_as_written']) in loc
        s['_loc'], s['_unit'] = l, (l['unit_key'], norm(s['housing_unit_as_written']))  # a room of a unit is its own location
    dated = {(s['package'], s['_unit'], s['event'], s['time']): s['date'] for s in st if s['date'] and s['time']}
    on_page = {(s['package'], s['page'], s['_unit'], s['event']): (s['date'], s['time'])
               for s in st if s['date'] and s['time']}
    raw = [r for f in sorted((ACD / 'raw').glob('*.csv')) for r in rd(f) if r['temp_f'] != '']
    page_days = defaultdict(set)
    for r in raw:
        page_days[(r['package'], r['page'])].add(r['date'])
    ev, left = {}, []
    for s in sorted(st, key=lambda s: (s['package'], int(s['page']))):
        basis = 'written'
        d, t = s['date'], s['time']
        if not d and t:
            d, basis = dated.get((s['package'], s['_unit'], s['event'], t), ''), 'inferred_same_time'
        elif not d and not t:
            d, t = on_page.get((s['package'], s['page'], s['_unit'], s['event'])) or ('', '')
            if not d:  # the page's own undated field: its time matched to a dated event above
                u = [x for x in st if (x['package'], x['page'], x['_unit'], x['event']) == (s['package'], s['page'], s['_unit'], s['event']) and x['time']]
                if u:
                    t = u[0]['time']
                    d = dated.get((s['package'], s['_unit'], s['event'], t), '')
            basis = 'inferred_same_time'
            if not d and len(page_days.get((s['package'], s['page']), ())) == 1:
                d, basis = next(iter(page_days[(s['package'], s['page'])])), 'inferred_page_date'
        if not d:
            left.append(s)
            continue
        k = (s['_unit'], s['event'], d, t)
        e = ev.setdefault(k, dict(first=None, basis=basis, pages=[], doubt=[]))
        rank = lambda x, b: (b == 'written', x['_direct'])  # a written date first, then a page that lists the unit
        if e['first'] is None or rank(s, basis) > rank(e['first'], e['basis']):
            e['first'], e['basis'] = s, basis
        if s['page'] not in e['pages']:
            e['pages'].append(s['page'])
        e['doubt'].append(s['status'] in ('unsure', 'ambiguous'))
    # first-reading rule: an up event with no down event since the unit's previous event
    first = defaultdict(list)  # unit -> its readings in time order
    for r in raw:
        l = loc[(r['package'], r['page'], r['housing_unit_as_written'])]
        first[(l['unit_key'], norm(r['housing_unit_as_written']))].append((r['date'], r['time'], r))
    for unit in first:
        first[unit].sort(key=lambda x: (x[0], x[1]))
    for (unit, event, d, t), e in sorted(ev.items(), key=lambda kv: (kv[0][2], kv[0][3])):
        if event != 'ac_up':
            continue
        before = [(k[2], k[3]) for k in ev if k[0] == unit and (k[2], k[3]) < (d, t)]
        prev = max(before) if before else ('', '')
        if any(k[0] == unit and k[1] == 'ac_down' and prev <= (k[2], k[3]) < (d, t) for k in ev):
            continue
        rs = [x for x in first.get(unit, []) if prev < (x[0], x[1]) < (d, t)]
        if not rs:
            continue
        r = rs[0][2]
        l = loc[(r['package'], r['page'], r['housing_unit_as_written'])]
        ev[(unit, 'ac_down', r['date'], r['time'])] = dict(
            first=dict(r, _loc=l, _direct=True), basis='inferred_first_reading', pages=[r['page']],
            doubt=[False])
    out = []
    for (unit, event, d, t), e in ev.items():
        s = e['first']
        o = dict(package=s['package'], page=s['page'], cdcr_code=s['cdcr_code'], housing_unit_as_written=s['housing_unit_as_written'],
                 event=event, date=d, time=t, date_basis=e['basis'], doubtful='yes' if all(e['doubt']) else 'no',
                 pages=';'.join(sorted(e['pages'], key=int)))
        o.update({c: s['_loc'][c] for c in LOC_COLS})
        out.append(o)
    out.sort(key=lambda o: (o['cdcr_code'], o['date'], o['time'], o['event'], o['unit_key']))
    (OUT / 'ac_outage/clean').mkdir(parents=True, exist_ok=True)
    with open(OUT / 'ac_outage/clean/events.csv', 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=EV_COLS)
        w.writeheader()
        w.writerows(out)
    print(f'A/C events: {len(st)} statements -> {len(out)} events; left out (no dated event to match):')
    for s in left:
        print(f'  {s["package"]} p{s["page"]} {s["housing_unit_as_written"]} {s["event"]} {s["source"]} {s["time_as_written"] or s["text_as_written"]!r}')


ACT_COLS = ['cdcr_code', 'date', 'event', 'event_basis', 'alert', 'time', 'temp_f', 'doubtful', 'source', 'package', 'page', 'block']


def _minutes(r):
    d = date.fromisoformat(r['date']).toordinal()
    return d * 1440 + int(r['time'][:2]) * 60 + int(r['time'][2:]) if r['time'] else None


def _bare(text):
    """Only a temperature and/or time: no words outside the reader's (bracketed) remarks."""
    return not re.search(r'[A-Za-z]', re.sub(r'\(.*?\)|\[.*?\]', '', text))


def outdoor_activations():
    rows = rd(OUTD / 'activations.csv')
    man = {(r['package'], r['page'], r['block'], r['event'], r['time_as_written']): r['reason']
           for r in rd(RULES / 'outdoor_activation_drops.csv')}
    n, used = Counter(), set()
    keep = []
    for r in rows:
        k = (r['package'], r['page'], r['block'], r['event'], r['time_as_written'])
        if k in man:
            used.add(k); n['dropped: ' + man[k]] += 1; continue
        if re.search(r'calibrat', r['text_as_written'], re.I):
            n['dropped: calibration_note'] += 1; continue
        keep.append(r)
    if set(man) - used:
        sys.exit(f'outdoor activation drops that matched no raw rows: {sorted(set(man) - used)}')

    # the day-column's date as settled for the readings (date_slip_page_order)
    _, _, raw, blocks = _outdoor_blocks(Counter(), quiet=True)
    redate = {(k[0], k[1], bn, k[3]): b[0]['date'] for bl in blocks.values() for k, b, bn in bl if b[0]['date'] != k[3]}
    for r in keep:
        d = redate.get((r['package'], r['page'], r['block'], r['date']))
        if d:
            r['date'] = d; n['dated with its day-column (page order)'] += 1

    # another month's package: dropped when that month's own package has readings that day (run on the
    # date as written, before the midnight shift, so a deactivation moved into next month is not dropped)
    have = defaultdict(set)  # (cdcr, date) -> package months with readings that day
    for rows in raw.values():
        for c in rows:
            if c['temp_f']:
                have[(c['cdcr_code'], c['date'])].add(c['package'][-4:-2])
    out = []
    for r in keep:
        mm = r['date'][5:7]
        if r['package'][-4:-2] != mm and mm in have[(r['cdcr_code'], r['date'])]:
            n['dropped: other_month_package'] += 1; continue
        out.append(r)
    keep = out

    # midnight: a deactivation earlier in the day than an event written with it belongs to the next date
    note = defaultdict(list)
    for r in keep:
        note[(r['package'], r['page'], r['block'], r['source'], r['text_as_written'])].append(r)
    for g in note.values():
        for r in g:
            if r['event'] == 'deactivated' and r['time'] and r['time'] < '0600' and any(o is not r and o['time'] > r['time'] for o in g if o['time']):
                r['date'] = (date.fromisoformat(r['date']) + timedelta(days=1)).isoformat()
                n['deactivation moved to next date'] += 1
    for r in keep:
        r['event_basis'] = '' if r['event'] == 'reading' else 'inferred_temp_note' if _bare(r['text_as_written']) else 'written'
        r['doubtful'] = 'yes' if r['status'] in ('unsure', 'ambiguous') else 'no'
    keep_all = keep

    # one row per event
    keep, seen = [], {}
    for r in sorted(keep_all, key=lambda r: (r['source'] != 'stage1_line', r['doubtful'] == 'yes', r['package'], int(r['page']), r['block'])):
        if r['event'] == 'reading' or not r['time']:
            keep.append(r); continue
        k = (r['cdcr_code'], r['date'], r['event'], r['time'])
        if k in seen:
            first = seen[k]
            if first['source'] != r['source'] and 'margin_note' not in first['source']:
                first['source'] += '+' + r['source']
                first['temp_f'] = first['temp_f'] or r['temp_f']
                n['dropped: same_event_two_sources'] += 1
            else:
                n['dropped: repeated_event'] += 1
            continue
        seen[k] = r; keep.append(r)

    # bare 89 / 90 notes read against the open alert, in time order per prison
    byp = defaultdict(list)
    for r in keep:
        byp[r['cdcr_code']].append(r)
    for g in byp.values():
        timed = sorted((r for r in g if r['time']), key=lambda r: (_minutes(r), {'activated': 0, 'reading': 1, 'deactivated': 2}[r['event']]))
        wdeact = [_minutes(r) for r in timed if r['event'] == 'deactivated' and r['event_basis'] == 'written']
        open_at = None
        for r in timed:
            m = _minutes(r)
            if open_at is not None and m - open_at > 24 * 60:
                open_at = None
            if r['event'] == 'activated':
                open_at = m
            elif r['event'] == 'deactivated':
                open_at = None
            elif r['temp_f'] and r['alert'] == '':  # a reading note with no alert word (not COR's OSHA 80 F notes)
                t = float(r['temp_f'])
                if 89 <= t < 90 and open_at is not None and not any(abs(d - m) <= 180 for d in wdeact):
                    r['event'], r['event_basis'] = 'deactivated', 'inferred_temp_note'; open_at = None
                    n['inferred deactivated (89 note, alert open)'] += 1
                elif 90 <= t < 91 and open_at is None:
                    r['event'], r['event_basis'] = 'activated', 'inferred_temp_note'; open_at = m
                    n['inferred activated (90 note, no open alert)'] += 1

    keep.sort(key=lambda r: (r['cdcr_code'], r['date'], r['time'] or '9999', r['package'], int(r['page']), r['block'], r['event']))
    (OUT / 'outdoor/clean').mkdir(parents=True, exist_ok=True)
    with open(OUT / 'outdoor/clean/activations.csv', 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=ACT_COLS, extrasaction='ignore')
        w.writeheader(); w.writerows(keep)
    n['kept'] = len(keep)
    n.update(f"kept {r['event']} {r['event_basis'] or '-'}" for r in keep)
    print('outdoor activations:')
    for k, v in sorted(n.items()):
        print(f'  {k}: {v:,}')


LOCO_COLS = ['package', 'page', 'cdcr_code', 'location_as_written', 'readings', 'location', 'site_key', 'site_basis',
             'unit_key', 'facility_key', 'place_key', 'place_relation', 'place_basis', 'location_note']


def _site_key(cdcr, site):
    return f"{cdcr}-OUT-" + re.sub(r'[^A-Z0-9]+', '-', site.upper()).strip('-') if site else ''


def outdoor_locations():
    names = {(r['cdcr_code'], r['location_as_written']): r for r in rd(RULES / 'outdoor_location_names.csv')}
    ind = {(r['package'], r['page'], r['housing_unit_as_written']): r for r in rd(IND / 'locations.csv')}
    rows = {}
    for f in sorted((OUTD / 'raw').glob('*.csv')):
        for c in rd(f):
            k = (c['package'], c['page'], c['location_as_written'])
            if k not in rows:
                rows[k] = dict(package=c['package'], page=c['page'], cdcr_code=c['cdcr_code'], location_as_written=c['location_as_written'], readings=0)
            rows[k]['readings'] += c['temp_f'] != ''
    n, used = Counter(), set()
    for k, r in rows.items():
        if r['location_as_written'] == '':
            continue
        nm = names.get((r['cdcr_code'], r['location_as_written']))
        if nm is None:
            sys.exit(f'outdoor_location_names.csv has no row for {r["cdcr_code"]} {r["location_as_written"]!r}')
        used.add((r['cdcr_code'], r['location_as_written']))
        r.update(location=nm['location'], site_key=_site_key(r['cdcr_code'], nm['site']), site_basis=nm['site_basis'], location_note=nm['note'])
        if nm['site_basis'] == 'inside_sheet':
            u = ind.get(k)
            if u is None:
                sys.exit(f'no indoor/locations.csv row for inside-sheet outdoor row {k}')
            r.update(location='Outside (inside-log sheet)', unit_key=u['unit_key'], facility_key=u['facility_key'])
    if set(names) - used:
        sys.exit(f'outdoor_location_names.csv rows that matched no raw string: {sorted(set(names) - used)}')
    # blank: the site of the nearest written pages in the same package when both sides agree, else the site
    # every written page in the package names (the package pattern, as in the indoor placement), else none
    bypkg = defaultdict(list)
    for r in rows.values():
        if r.get('site_key'):
            bypkg[r['package']].append((int(r['page']), r['site_key']))
    for r in rows.values():
        if r['location_as_written'] != '':
            continue
        pg = int(r['page'])
        before = [s for p, s in sorted(bypkg[r['package']]) if p < pg][-1:]
        after = [s for p, s in sorted(bypkg[r['package']]) if p > pg][:1]
        allsites = {s for _, s in bypkg[r['package']]}
        if before and after and before == after:
            r.update(location='', site_key=before[0], site_basis='inferred_from_pages',
                     location_note='no location written; same site on the nearest pages of the package')
        elif len(allsites) == 1:
            r.update(location='', site_key=min(allsites), site_basis='inferred_from_pages',
                     location_note='no location written; every written page in the package names this site')
        else:
            why = 'nearest pages name different sites' if before and after else \
                  'no written page on one side and the package names more than one site' if allsites else \
                  'no page in the package names a site'
            r.update(location='', site_key='', site_basis='', location_note='no location written; ' + why)
    sites = {r['site_key']: r for r in rd(RULES / 'outdoor_sites.csv')}
    have = {r['site_key'] for r in rows.values() if r.get('site_key')}
    if have ^ set(sites):
        sys.exit(f'outdoor_sites.csv and the sites in use differ: {sorted(have ^ set(sites))}')
    for r in rows.values():
        st = sites.get(r.get('site_key', ''))
        if st:
            r.update(place_key=st['place_key'], facility_key=st['facility_key'], place_relation=st['place_relation'],
                     place_basis=st['place_basis'])
        n[r['site_basis'] or 'no site'] += 1
        n['place: ' + (r.get('place_relation') or ('unit (inside sheet)' if r.get('unit_key') else 'none'))] += 1
    out = sorted(rows.values(), key=lambda r: (r['package'], int(r['page']), r['location_as_written']))
    (OUT / 'outdoor').mkdir(parents=True, exist_ok=True)
    with open(OUT / 'outdoor/locations.csv', 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=LOCO_COLS, restval='')
        w.writeheader(); w.writerows(out)
    print('outdoor locations:', len(out), 'rows,', len({r['site_key'] for r in out if r.get('site_key')}), 'sites')
    for k, v in sorted(n.items()):
        print(f'  {k}: {v:,}')


OUTR_LOC = ['location', 'site_key', 'site_basis', 'unit_key', 'facility_key', 'place_key', 'place_relation', 'place_basis',
            'location_note']
OUTR_COLS = (['package', 'page', 'cdcr_code', 'form', 'location_as_written'] + OUTR_LOC
             + ['date', 'time', 'temp_f', 'doubtful'])


def _outdoor_blocks(n, quiet=False):
    """Raw outdoor cells as day-blocks with their dates settled by date_slip_page_order (the researcher's date calls
    are reads, made in raw).
    Returns (loc, where, raw, blocks); every row gets date_raw (as published) and date (settled). Blocks are
    (key, rows, 'B1'/'B2' in page order on the page), the same numbering as outdoor/activations.csv."""
    loc = {(r['package'], r['page'], r['location_as_written']): r for r in rd(OUTD / 'locations.csv')}

    def where(r):  # the thermometer the reading belongs to: site, else the unit of an inside sheet, else the written name
        l = loc[(r['package'], r['page'], r['location_as_written'])]
        return l['site_key'] or l['unit_key'] or f"{r['cdcr_code']}|{l['location']}"

    raw, blocks = {}, {}
    for f in sorted((OUTD / 'raw').glob('*.csv')):
        raw[f.stem] = rows = rd(f)
        # day-blocks in page order: a new block when the page, location or date changes, or when the block's first
        # printed hour comes round again (two blocks on a page with the same date written)
        bl = blocks[f.stem] = []
        for r in rows:
            if (r['package'], r['page'], r['location_as_written']) not in loc:
                sys.exit(f'no outdoor/locations.csv row for {r["package"]} p{r["page"]} {r["location_as_written"]!r}')
            k = (r['package'], r['page'], r['location_as_written'], r['date'])
            if not bl or bl[-1][0] != k or r['time'] == bl[-1][1][0]['time']:
                on_page = sum(1 for b in bl if b[0][:2] == k[:2])
                bl.append((k, [], f'B{on_page + 1}'))
            bl[-1][1].append(r)
            r['date_raw'] = r['date']

    # a block whose written date is also on another block of the same thermometer in the package, and whose
    # neighbouring blocks in page order are the days before and after a day no block has, is that day
    # (date_slip_page_order: e.g. CHCF Aug p7, "8/13" between 8/11 and p8's 8/13, is 8/12)
    therm = lambda b: (where(b[1][0]), b[1][0]['form'])
    bdate = lambda b: b[1][0]['date']
    dated = {(therm(b), bdate(b)) for bl in blocks.values() for b in bl if bdate(b) and any(r['temp_f'] for r in b[1])}
    for bl in blocks.values():
        seq = defaultdict(list)
        for b in bl:
            if bdate(b) and any(r['temp_f'] for r in b[1]):
                seq[(b[0][0],) + therm(b)].append(b)
        for s in seq.values():
            twice = Counter(bdate(b) for b in s)
            for i in range(1, len(s) - 1):
                b, d = s[i], bdate(s[i])
                prev, nxt = date.fromisoformat(bdate(s[i - 1])), date.fromisoformat(bdate(s[i + 1]))
                mid = (prev + timedelta(days=1)).isoformat()
                if twice[d] > 1 and (nxt - prev).days == 2 and mid != d and (therm(b), mid) not in dated:
                    for r in b[1]:
                        r['date'] = mid
                    dated.add((therm(b), mid))
                    n['block dated by page order (written date on another block)'] += 1
                    quiet or print(f'    date_slip_page_order: {b[0][0]} p{b[0][1]} {b[1][0]["date_as_written"]!r} {d} -> {mid}')

    return loc, where, raw, blocks


def outdoor_readings():
    man = {(r['package'], r['page'], r['location_as_written'], r['date'], r['time']): r
           for r in rd(RULES / 'outdoor_drops.csv')}
    n, used = Counter(), set()
    loc, where, raw, blocks = _outdoor_blocks(n)

    have = defaultdict(set)  # (thermometer, block date, hour) -> package months with a reading then
    for rows in raw.values():
        for r in rows:
            if r['temp_f']:
                have[(where(r), r['date'], r['time'])].add(r['package'][-4:-2])

    out_dir = OUT / 'outdoor/clean'
    out_dir.mkdir(parents=True, exist_ok=True)
    for code, rows in raw.items():
        # evening rows: a block printed from the evening before (KVSP 2200, 2300, 2400, then 0100; CIW's Watch
        # Commander checklist 2300, 2400, then 0100) is dated by its 0100-2100 rows; the rows before 0100 move back a day
        for _, b, _ in blocks[code]:
            for r in b:
                r['date_block'] = r['date']
            times = [r['time'] for r in b]
            if times[0] >= '2200' and '0100' in times and b[0]['date']:
                for r in b[:times.index('0100')]:
                    r['date'] = (date.fromisoformat(r['date']) - timedelta(days=1)).isoformat()
                    n['evening row moved to the day before'] += r['temp_f'] != ''
        keep = []
        for r in rows:
            if r['temp_f'] == '':
                n['no reading'] += 1; continue
            k = (r['package'], r['page'], r['location_as_written'], r['date_raw'], r['time'])
            if k not in man:
                k = k[:4] + ('',)  # a whole page-day
                if k in man:
                    used.add(k); n['dropped: ' + man[k]['reason']] += 1; continue
            if k in man:
                if r['temp_f'] != man[k]['temp_f_raw']:
                    sys.exit(f'outdoor drop no longer matches raw: {k} raw {r["temp_f"]}')
                used.add(k); n['dropped: ' + man[k]['reason']] += 1; continue
            d0 = r['date_block']  # the block's date, before the evening move
            if r['package'][-4:-2] != d0[5:7] and d0[5:7] in have[(where(r), d0, r['time'])]:
                n['dropped: other_month_package'] += 1; continue
            keep.append(r)
        # the same day on two pages of one thermometer and form: a page that agrees with an earlier page on every
        # hour they share is a copy or an overlapping sheet, and its hours already on that page are left out; a page
        # that differs from the earlier page anywhere that day is kept whole (two records, as in indoor)
        day = defaultdict(lambda: defaultdict(dict))  # (thermometer, form, date) -> page -> time -> temp
        for r in keep:
            day[(where(r), r['form'], r['date'])][(r['package'], int(r['page']))][r['time']] = r['temp_f']
        copy_of = {}  # (thermometer, form, date, page) -> earlier pages it agrees with
        for k, pages in day.items():
            order = sorted(pages)
            for i, p in enumerate(order):
                ag = [q for q in order[:i] if all(pages[p][t] == pages[q][t] for t in set(pages[p]) & set(pages[q]))]
                copy_of[k + (p,)] = [pages[q] for q in ag]
                if len(ag) < i:
                    n['page-days kept beside a differing page'] += 1
        rows, keep = keep, []
        for r in rows:
            k = (where(r), r['form'], r['date'], (r['package'], int(r['page'])))
            if any(r['time'] in q for q in copy_of[k]):
                n['dropped: repeated_reading'] += 1; continue
            l = loc[(r['package'], r['page'], r['location_as_written'])]
            r.update({c: l[c] for c in OUTR_LOC})
            r['doubtful'] = 'yes' if r['status'] in ('unsure', 'ambiguous') else 'no'
            keep.append({c: r[c] for c in OUTR_COLS})
        n['kept'] += len(keep)
        n['kept doubtful'] += sum(r['doubtful'] == 'yes' for r in keep)
        n['kept with no site or unit'] += sum(not r['site_key'] and not r['unit_key'] for r in keep)
        with open(out_dir / f'{code}.csv', 'w', newline='') as fh:
            w = csv.DictWriter(fh, fieldnames=OUTR_COLS)
            w.writeheader(); w.writerows(keep)
    if set(man) - used:
        sys.exit(f'outdoor drops that matched no raw rows: {sorted(set(man) - used)}')
    print('outdoor readings:')
    for k, v in sorted(n.items()):
        print(f'  {k}: {v:,}')


if __name__ == '__main__':
    if len(sys.argv) < 2 or sys.argv[1] not in LAYERS:
        sys.exit(f'usage: build_heat_log_clean.py {{{",".join(LAYERS)}}} [OUT_DIR]')
    {'indoor': lambda: main(IND), 'ac-outage': lambda: (main(ACD), ac_events()), 'outdoor-activations': outdoor_activations, 'outdoor-locations': outdoor_locations,
     'outdoor-readings': outdoor_readings}[sys.argv[1]]()
