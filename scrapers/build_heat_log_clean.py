"""Write the cleaned indoor heat-log readings and the cleaned outdoor activations from the published raw tables.

Input: data/heat/heat_plan_2024/indoor/raw/{cdcr_code}.csv and indoor/locations.csv, plus two
manual review inputs in scrapers/heat_log_clean/:
- drops.csv: page-days whose readings are left out (package, page, housing_unit_as_written, date, reason).
  reason is one of
    other_month_package  the day is also on a sheet in the package for the date's own month
    sheet_change_day     the day is also on the next or previous sheet; the sheet whose printed week
                         holds the day is kept
    repeated_day         the same readings are repeated on a later sheet
    overlapping_sheet    two sheets for one unit cover the same week; each day is kept from one sheet
- value_fixes.csv: readings whose written value is a clear writing slip (temp_f_raw -> temp_f).
Output: OUT/indoor/clean/{cdcr_code}.csv (OUT defaults to data/heat/heat_plan_2024).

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

Usage (builds only the layer named; the others are left as they are):
    python3 scrapers/build_heat_log_clean.py indoor [OUT_DIR]
    python3 scrapers/build_heat_log_clean.py outdoor-activations [OUT_DIR]
    python3 scrapers/build_heat_log_clean.py outdoor-locations [OUT_DIR]
"""
import csv
import re
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LAYERS = ('indoor', 'outdoor-activations', 'outdoor-locations')
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else REPO / 'data/heat/heat_plan_2024'
IND = REPO / 'data/heat/heat_plan_2024/indoor'
OUTD = REPO / 'data/heat/heat_plan_2024/outdoor'
RULES = Path(__file__).resolve().parent / 'heat_log_clean'

LOC_COLS = ['facility_key', 'unit_key', 'unit_source', 'place_key', 'place_relation', 'place_basis', 'place_type', 'section',
            'level', 'level_source', 'part_key', 'room_type', 'room_type_source', 'spot_written', 'location_note']
COLS = (['package', 'page', 'cdcr_code', 'form', 'housing_unit_as_written'] + LOC_COLS
        + ['day', 'date', 'time', 'value_label', 'temp_f', 'doubtful'])


def rd(p):
    with open(p) as f:
        return list(csv.DictReader(f))


def main():
    loc = {(r['package'], r['page'], r['housing_unit_as_written']): r
           for r in rd(IND / 'locations.csv')}
    drops = {(r['package'], r['page'], r['housing_unit_as_written'], r['date']): r['reason']
             for r in rd(RULES / 'drops.csv')}
    fixes = {(r['package'], r['page'], r['housing_unit_as_written'], r['date'], r['time'], r['value_label']): r
             for r in rd(RULES / 'value_fixes.csv')}
    used_drops, used_fixes, n = set(), set(), Counter()
    out_dir = OUT / 'indoor/clean'
    out_dir.mkdir(parents=True, exist_ok=True)
    for f in sorted((IND / 'raw').glob('*.csv')):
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

    # another month's package: dropped when that month's own package has readings that day (run on the
    # date as written, before the midnight shift, so a deactivation moved into next month is not dropped)
    have = defaultdict(set)  # (cdcr, date) -> package months with readings that day
    for f in sorted((OUTD / 'raw').glob('*.csv')):
        for c in rd(f):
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


if __name__ == '__main__':
    if len(sys.argv) < 2 or sys.argv[1] not in LAYERS:
        sys.exit(f'usage: build_heat_log_clean.py {{{",".join(LAYERS)}}} [OUT_DIR]')
    {'indoor': main, 'outdoor-activations': outdoor_activations, 'outdoor-locations': outdoor_locations}[sys.argv[1]]()
