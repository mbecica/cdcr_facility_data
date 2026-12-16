"""Checks to run after every lookup / levels / locations rebuild.

python3 scrapers/heat/heat_plan_2024/locations/check_locations.py   -> prints each check; exit 1 if any fails.
1. keys: every key in the place tables, indoor/ and ac_outage/locations.csv, footprint_places.csv and the cooling table points at a row that exists.
2. rows: the two locations.csv files have exactly one row per indoor/raw and ac_outage/raw page string; readings = the string's cells with a temperature.
3. lookup parity: a string the lookup links to a unit is never published without a unit (the SQRC bug).
4. golden strings: known cases keep their known answer.
5. status_events.csv: keys, values and quotes are filled in; no heat-log page is dated after its unit, facility or prison closed.
"""
import collections
import csv
import datetime
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(HERE))))
XW = os.path.join(REPO, 'data', 'buildings', 'locations')
OUT = os.path.join(REPO, '.cache', 'heat_log_locations')
HEAT = os.path.join(REPO, 'data', 'heat', 'heat_plan_2024')
LAYERS = ('indoor', 'ac_outage')
sys.path.insert(0, os.path.join(REPO, 'scrapers', 'lib'))
from institution_codes import load_codes  # noqa: E402
from partial_dates import bounds  # noqa: E402
FAIL = []
if not os.path.exists(os.path.join(OUT, 'location_lookup.csv')):
    sys.exit(f'No lookup in {os.path.relpath(OUT, REPO)}. Run build_lookup.py, then build_locations.py, first.')


def rd(p):
    with open(p, newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))


def check(name, bad, show=5):
    print(('ok   ' if not bad else 'FAIL ') + name + ('' if not bad else f': {len(bad)}, e.g. {bad[:show]}'))
    if bad:
        FAIL.append(name)


fac = {r['facility_key'] for r in rd(os.path.join(XW, 'facilities.csv'))}
units = {r['unit_key'] for r in rd(os.path.join(XW, 'housing_units.csv'))}
places = {r['place_key'] for r in rd(os.path.join(XW, 'places.csv'))}
parts = rd(os.path.join(XW, 'place_parts.csv'))
sets = rd(os.path.join(XW, 'place_sets.csv'))
links = rd(os.path.join(XW, 'unit_links.csv'))
setkeys = {r['set_key'] for r in sets}
partkeys = {r['part_key'] for r in parts}
targets = places | setkeys | partkeys

# 1. keys
check('housing_units.facility_key in facilities', [r['unit_key'] for r in rd(os.path.join(XW, 'housing_units.csv'))
                                                   if r['facility_key'] and r['facility_key'] not in fac])
check('places.facility_key in facilities', [r['place_key'] for r in rd(os.path.join(XW, 'places.csv'))
                                            if r['facility_key'] and r['facility_key'] not in fac])
check('place_parts.place_key in places', [r['part_key'] for r in parts if r['place_key'] not in places])
check('place_sets.place_key in places', [(r['set_key'], r['place_key']) for r in sets if r['place_key'] not in places])
check('unit_links.unit_key in housing_units', [r['unit_key'] for r in links if r['unit_key'] not in units])
check('unit_links.target_key exists', [(r['unit_key'], r['target_key']) for r in links if r['target_key'] not in targets])

fpp = os.path.join(XW, 'footprint_places.csv')  # (scrapers/buildings/heights/build_footprint_places.py)
fps_ = os.path.join(XW, 'footprint_sets.csv')     # same builder: one row per place set, candidate footprints ';'-separated
if os.path.exists(fpp):
    fps = {r['footprint_id'] for r in rd(os.path.join(REPO, 'data', 'buildings', 'building_heights.csv'))}
    fp = rd(fpp)
    check('footprint_places keys exist (rerun build_footprint_places.py if not)',
          [(r['footprint_id'], r['place_key']) for r in fp if r['footprint_id'] not in fps or r['place_key'] not in places])
    check('footprint_places: one row per place_key', [k for k, n in collections.Counter(r['place_key'] for r in fp).items() if n > 1])
    if os.path.exists(fps_):
        fs = rd(fps_)
        check('footprint_sets keys exist', [(r['set_key'], f) for r in fs for f in [''] + r['footprint_ids'].split(';')
                                            if (not f and r['set_key'] not in setkeys) or (f and f not in fps)])
        check('footprint_sets: one row per set_key', [k for k, n in collections.Counter(r['set_key'] for r in fs).items() if n > 1])

cool = rd(os.path.join(REPO, 'data', 'heat', 'cooling', 'housing_cooling_equipment_2024.csv'))  # scrapers/buildings/link_cooling_places.py
check('cooling place_key in places (rerun link_cooling_places.py if not)',
      [(r['cdcr_code'], r['building'], r.get('place_key')) for r in cool if r.get('place_key') not in places])

loc = [r for l in LAYERS for r in rd(os.path.join(HEAT, l, 'locations.csv'))]
cil = rd(os.path.join(XW, 'cooling_id_links.csv'))
check('cooling_id_links keys in places or parts', [(r['cdcr_code'], r['cooling_building_id'], k) for r in cil
                                          for k in [r['cooling_place_key']] + r['candidate_place_keys'].split(';')
                                          if k not in places and k not in partkeys])
ctt = rd(os.path.join(XW, 'cooling_types.csv'))
ucode = {r['unit_key']: r['cdcr_code'] for r in rd(os.path.join(XW, 'housing_units.csv'))}
pcode = {r['place_key']: r['cdcr_code'] for r in rd(os.path.join(XW, 'places.csv'))}
pcode.update({r['part_key']: pcode.get(r['place_key']) for r in parts})
ulink = collections.defaultdict(set)
for r in links:
    ulink[r['unit_key']].add(r['target_key'])


def cool_key_bad(r):
    """A cooling row names exactly one of place_key (a place or part) or unit_key (a housing unit), and its
    cdcr_code is that key's institution."""
    if bool(r['place_key']) == bool(r['unit_key']):
        return True
    if r['unit_key']:
        return ucode.get(r['unit_key']) != r['cdcr_code']
    return pcode.get(r['place_key']) != r['cdcr_code']


check('cooling_types: one of place_key (place or part) or unit_key, with its cdcr_code; values known',
      [(r['cdcr_code'], r['place_key'] or r['unit_key']) for r in ctt if cool_key_bad(r)
       or r['cooling_type'] not in ('evaporative', 'mechanical', 'ventilation only')
       or r['relation'] not in ('fills gap', 'replaces table type')])
check('cooling_types: one row per key and source', [k for k, n in collections.Counter(
      (r['place_key'], r['unit_key'], r['source'], r['applies_from']) for r in ctt).items() if n > 1])
check('cooling_types unit rows: unit links to one place set and nothing else; undated; replaces table type',
      [(r['cdcr_code'], r['unit_key']) for r in ctt if r['unit_key'] and (
          len(ulink[r['unit_key']]) != 1 or not ulink[r['unit_key']] <= setkeys
          or r['applies_from'] or r['applies_to'] or r['relation'] != 'replaces table type')])
pct = rd(os.path.join(XW, 'place_cooling_types.csv'))  # scrapers/buildings/link_cooling_places.py
check('place_cooling_types: one of place_key (place or part) or unit_key, with its cdcr_code; values known '
      '(rerun link_cooling_places.py if not)',
      [(r['cdcr_code'], r['place_key'] or r['unit_key']) for r in pct if cool_key_bad(r)
       or r['cooling_type'] not in ('evaporative', 'mechanical', 'ventilation only')
       or r['type_from'] not in ('cooling_table', 'cooling_id_links', 'cooling_types')
       or (r['unit_key'] and r['type_from'] != 'cooling_types')])
check('place_cooling_types: one row per key, type and window', [k for k, n in collections.Counter(
      (r['place_key'], r['unit_key'], r['cooling_type'], r['applies_from']) for r in pct).items() if n > 1])
check('locations.facility_key in facilities', [(r['package'], r['page']) for r in loc if r['facility_key'] and r['facility_key'] not in fac])
check('locations.unit_key in housing_units', [(r['package'], r['page'], r['unit_key']) for r in loc if r['unit_key'] and r['unit_key'] not in units])
check('locations.place_key parts exist', [(r['package'], r['page'], k) for r in loc for k in r['place_key'].split(';')
                                          if k and k not in targets])

check('locations.part_key in place_parts, on its place', [(r['package'], r['page'], r['part_key']) for r in loc for pk, pt in
      zip(r['place_key'].split(';'), r['part_key'].split(';')) if r['part_key'] and (pt not in partkeys or not pt.startswith(pk + ':'))])

# 2. rows
raw = collections.Counter()
rawcode = {}  # the code in raw (SQ for SQRC packages)
rawdates = collections.defaultdict(set)  # page string -> dates of its readings (for check 5)
for l in LAYERS:
    for f in sorted(os.listdir(os.path.join(HEAT, l, 'raw'))):
        if f.endswith('.csv'):
            for r in rd(os.path.join(HEAT, l, 'raw', f)):
                raw[(r['package'], r['page'], r['housing_unit_as_written'])] += r['temp_f'] != ''
                rawcode[(r['package'], r['page'], r['housing_unit_as_written'])] = r['cdcr_code']
                if r['temp_f'] != '' and r['date']:
                    rawdates[(r['package'], r['page'], r['housing_unit_as_written'])].add(r['date'])
keys = collections.Counter((r['package'], r['page'], r['housing_unit_as_written']) for r in loc)
check('locations: one row per key', [k for k, n in keys.items() if n > 1])
check('locations: every raw page string has a row', [k for k in raw if k not in keys])
check('locations: no row without raw readings', [k for k in keys if k not in raw])
check('locations: readings match raw', [(k, r['readings'], raw[k]) for r in loc
                                         for k in [(r['package'], r['page'], r['housing_unit_as_written'])]
                                         if int(r['readings']) != raw.get(k, 0)])

# 3. lookup parity
lk = {(r['cdcr_code'], r['form'], r['housing_unit_as_written']): r for r in rd(os.path.join(OUT, 'location_lookup.csv'))}
check('locations.cdcr_code = raw cdcr_code', [k for r in loc for k in [(r['package'], r['page'], r['housing_unit_as_written'])]
                                              if k in rawcode and rawcode[k] != r['cdcr_code']])
check('lookup unit -> published unit', [(r['package'], r['page'], r['housing_unit_as_written']) for r in loc
                                        if not r['unit_key'] and lk.get((rawcode.get((r['package'], r['page'], r['housing_unit_as_written']), r['cdcr_code']),
                                                                         r['form'],
                                                                         r['housing_unit_as_written']), {}).get('unit_key')])

# 4. golden strings: (package, page, string) -> {column: value}
GOLD = [
    (('SQRC_MSR_0524', '26', 'San Quentin / ALPINE'), dict(cdcr_code='SQ', unit_key='SQ-ALPINE')),
    (('SOL_MSR_0624', '165', 'CSP-SOL / BUILDING 6 / 2ND TIER NEAR CELL#216'), dict(room_type='', room_written='', spot_written='NEAR CELL#216', level='2')),
    (('CCI_MSR_0624', '514', 'A H.U.#3 / B section'), dict(unit_key='CCI-A3', section='B')),
    (('FOL_MSR_0726', '26', 'FSP / FMSF / Dayroom'), dict(facility_key='FOL-MSF', unit_key='FOL-FMSF', room_type='dayroom/common area')),
]
by = {(r['package'], r['page'], r['housing_unit_as_written']): r for r in loc}
bad = []
for k, want in GOLD:
    got = by.get(k)
    if got is None:
        bad.append((k, 'missing'))
    else:
        bad += [(k, c, got[c], v) for c, v in want.items() if got[c] != v]
rt = collections.Counter(r['room_type'] for r in loc)
for t in ('dayroom/common area', 'cell', 'dorm', 'office', 'control booth', 'hallway'):
    if not rt[t]:
        bad.append(('room_type unused', t))
sp = ' '.join(r['spot_written'].upper() for r in loc)
for t in ('SWAMP COOLER', 'VARIES', 'ABOVE PODIUM', 'ABOVE T.V.'):
    if t not in sp:
        bad.append(('spot_written never', t))
if not any(r['level'] == '2' and r['housing_unit_as_written'].upper().startswith('C4 FLR 2') for r in loc if r['cdcr_code'] == 'WSP'):
    bad.append(('WSP "C4 FLR 2 ..." has no level 2',))
check('golden strings', bad)

# 5. status_events (opened/closed/reopened dates as written; one row per transition)
ev = rd(os.path.join(XW, 'status_events.csv'))
code_of = {'institution': {c: c for c in set(load_codes().values())},
           'facility': {r['facility_key']: r['cdcr_code'] for r in rd(os.path.join(XW, 'facilities.csv'))},
           'unit': {r['unit_key']: r['cdcr_code'] for r in rd(os.path.join(XW, 'housing_units.csv'))},
           'place': {r['place_key']: r['cdcr_code'] for r in rd(os.path.join(XW, 'places.csv'))},
           'part': {r['part_key']: r['part_key'].split('-')[0] for r in parts}}
def date_ok(s):
    try:
        return bool(bounds(s))
    except ValueError:
        return False
check('status_events keys exist with their cdcr_code, values known, quote given', [(r['level'], r['key']) for r in ev
      if r['key'] not in code_of.get(r['level'], {}) or code_of[r['level']][r['key']] != r['cdcr_code']
      or r['event'] not in ('opened', 'closed', 'reopened') or not date_ok(r['date']) or not r['quote'] or not r['source']])
seq = collections.defaultdict(list)  # key -> [(first day the event holds, event)]
for r in ev:
    if date_ok(r['date']):
        lo, hi = bounds(r['date'])  # a closing holds from the day after its period, an opening from its first day
        seq[r['key']].append((hi + datetime.timedelta(days=1) if r['event'] == 'closed' else lo, r['event']))
check('status_events: one row per transition (no repeated event in a row)', [k for k, es in seq.items()
      if any(a[1] == b[1] for a, b in zip(sorted(es), sorted(es)[1:]))])
def is_closed(key, day):  # the last event by that day is a closing, or the first event is a later opening
    evs = sorted(seq.get(key, ()))
    past = [e for e in evs if e[0] <= day]
    return (past[-1][1] == 'closed') if past else bool(evs) and evs[0][1] == 'opened'
bad = set()
for r in loc:
    k = (r['package'], r['page'], r['housing_unit_as_written'])
    ents = [r['cdcr_code'], r['facility_key'], r['unit_key']] + r['place_key'].split(';') + r['part_key'].split(';')
    for d in rawdates.get(k, ()):
        day = datetime.date.fromisoformat(d)
        bad |= {(r['package'], e, d) for e in ents if e and e in seq and is_closed(e, day)}
check('no heat-log reading dated while its unit, facility, place or prison was closed', sorted(bad))

print(f'{len(loc)} rows, {sum(int(r["readings"]) for r in loc)} readings')
sys.exit(1 if FAIL else 0)
