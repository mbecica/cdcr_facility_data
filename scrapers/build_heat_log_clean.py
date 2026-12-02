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

Usage (builds only the layer named; the others are left as they are):
    python3 scrapers/build_heat_log_clean.py indoor [OUT_DIR]
    python3 scrapers/build_heat_log_clean.py outdoor-activations [OUT_DIR]
"""
import csv
import re
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LAYERS = ('indoor', 'outdoor-activations')
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else REPO / 'data/heat/heat_plan_2024'
IND = REPO / 'data/heat/heat_plan_2024/indoor'
OUTD = REPO / 'data/heat/heat_plan_2024/outdoor'
RULES = Path(__file__).resolve().parent / 'heat_log_clean'

LOC_COLS = ['facility_key', 'unit_key', 'unit_source', 'place_key', 'place_relation', 'place_basis', 'place_type', 'section',
            'level', 'level_source', 'part_key', 'room_type', 'room_type_source', 'spot_written', 'location_note']
COLS = (['package', 'page', 'cdcr_code', 'form', 'housing_unit_as_written'] + LOC_COLS
        + ['day', 'date', 'time', 'value_label', 'temp_f', 'doubtful'])


def main():
    loc = {(r['package'], r['page'], r['housing_unit_as_written']): r
           for r in csv.DictReader(open(IND / 'locations.csv'))}
    drops = {(r['package'], r['page'], r['housing_unit_as_written'], r['date']): r['reason']
             for r in csv.DictReader(open(RULES / 'drops.csv'))}
    fixes = {(r['package'], r['page'], r['housing_unit_as_written'], r['date'], r['time'], r['value_label']): r
             for r in csv.DictReader(open(RULES / 'value_fixes.csv'))}
    used_drops, used_fixes, n = set(), set(), Counter()
    out_dir = OUT / 'indoor/clean'
    out_dir.mkdir(parents=True, exist_ok=True)
    for f in sorted((IND / 'raw').glob('*.csv')):
        rows, seen = [], set()
        for r in csv.DictReader(open(f)):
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
    rows = list(csv.DictReader(open(OUTD / 'activations.csv')))
    man = {(r['package'], r['page'], r['block'], r['event'], r['time_as_written']): r['reason']
           for r in csv.DictReader(open(RULES / 'outdoor_activation_drops.csv'))}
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

    # one row per event
    have = defaultdict(set)  # (cdcr, date) -> package months with readings that day
    for f in sorted((OUTD / 'raw').glob('*.csv')):
        for c in csv.DictReader(open(f)):
            if c['temp_f']:
                have[(c['cdcr_code'], c['date'])].add(c['package'][-4:-2])
    out = []
    for r in keep:
        mm = r['date'][5:7]
        if r['package'][-4:-2] != mm and mm in have[(r['cdcr_code'], r['date'])]:
            n['dropped: other_month_package'] += 1; continue
        out.append(r)
    keep, seen = [], {}
    for r in sorted(out, key=lambda r: (r['source'] != 'stage1_line', r['doubtful'] == 'yes', r['package'], int(r['page']), r['block'])):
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


if __name__ == '__main__':
    if len(sys.argv) < 2 or sys.argv[1] not in LAYERS:
        sys.exit(f'usage: build_heat_log_clean.py {{{",".join(LAYERS)}}} [OUT_DIR]')
    {'indoor': main, 'outdoor-activations': outdoor_activations}[sys.argv[1]]()
