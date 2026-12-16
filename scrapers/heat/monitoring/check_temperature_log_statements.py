"""Checks for data/heat/monitoring/temperature_log_statements.csv, temperature_log_statement_units.csv and spot_readings/.

python3 scrapers/heat/monitoring/check_temperature_log_statements.py   -> prints each check; exit 1 if any fails.
Run after any edit to these tables and after any rebuild of data/buildings/locations/.
1. statements: statement_id format, unique, in file order (ids are never renumbered; new rows append);
   cdcr_code known (closed prisons allowed); vocabularies for category, log_type, subcategories;
   policy_response rows have no subcategories; restates points at other existing statements, sorted, no 2-cycles.
2. units: statement_id exists; target_key exists in its target_table and matches cdcr_code; vocabularies
   for target_table, relation, unit_basis, date_basis; real YYYY-MM-DD dates with date_from <= date_to;
   one row per (statement_id, target_key, date_from); one_of_these comes in groups of 2+.
3. the hand-tag notes file, if present, matches the subcategories column.
4. spot_readings: raw rows point at an existing statement with the same report and prison; vocabularies;
   real dates and HHMM times; temperatures are numbers; locations.csv has one row per raw location and its
   keys exist; clean.csv is what scrapers/heat/monitoring/build_spot_readings.py writes from raw.
"""
import collections
import csv
import datetime
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
MON = os.path.join(REPO, 'data', 'heat', 'monitoring')
XW = os.path.join(REPO, 'data', 'buildings', 'locations')
TAGS = os.path.join(REPO, 'notes', 'temperature_log_statements_source', 'subcategories_dec12.txt')
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, 'scrapers', 'lib'))
from institution_codes import load_codes  # noqa: E402

CATEGORY = {'method', 'thermometer', 'placement', 'missing_entries', 'not_read_at_time', 'records_disagree', 'policy_response'}
LOG_TYPE = {'indoor', 'outdoor', 'both', 'summary', 'sensor'}
SUBCATEGORY = {
    'thermometer_location', 'thermometer_count', 'thermometer_type', 'thermometer_condition', 'thermometer_accuracy',
    'accuracy_check', 'legal_monitor_reading', 'cell_vs_dayroom', 'ac_housing',
    'reading_frequency', 'reading_selection', 'recorder', 'log_form', 'log_review', 'staff_knowledge',
    'missing_readings', 'record_missing', 'signoff', 'batch_filled', 'not_measured',
    'alert_count_mismatch', 'alert_times'}
TARGET_TABLE = {'housing_units': 'unit_key', 'facilities': 'facility_key', 'places': 'place_key'}
RELATION = {'named', 'one_of_these', 'all_of_these'}
UNIT_BASIS = {'written', 'inferred_program', 'inferred_name', 'inferred_only_record'}
DATE_BASIS = {'written', 'inferred_site_visit', 'inferred_report_period', 'inferred_season'}
FAIL = []


def rd(p):
    with open(p, newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))


def check(name, bad, show=5):
    print(('ok   ' if not bad else 'FAIL ') + name + ('' if not bad else f': {len(bad)}, e.g. {bad[:show]}'))
    if bad:
        FAIL.append(name)


def day(s):
    try:
        return datetime.date.fromisoformat(s) if re.fullmatch(r'\d{4}-\d{2}-\d{2}', s) else None
    except ValueError:
        return None


codes = set(load_codes())
st = rd(os.path.join(MON, 'temperature_log_statements.csv'))
ids = [r['statement_id'] for r in st]
byid = {r['statement_id']: r for r in st}

# 1. statements
check('statement_id format TLS-NNN', [i for i in ids if not re.fullmatch(r'TLS-\d{3,}', i)])
check('statement_id unique', [i for i, n in collections.Counter(ids).items() if n > 1])
pairs = [(i, int(i[4:])) for i in ids if re.fullmatch(r'TLS-\d{3,}', i)]
check('statement_id in file order', [pairs[k][0] for k in range(1, len(pairs)) if pairs[k][1] <= pairs[k - 1][1]])
check('cdcr_code known (ALL, or blank only for UNNAMED)',
      [(r['statement_id'], r['cdcr_code']) for r in st
       if not (r['cdcr_code'] == 'ALL' or (r['cdcr_code'] == '' and r['unit_as_stated'] == 'UNNAMED')
               or (r['cdcr_code'] and all(c in codes for c in r['cdcr_code'].split(';'))))])
check('multi-prison cdcr_code matches unit_as_stated', [r['statement_id'] for r in st
                                                       if ';' in r['cdcr_code'] and r['cdcr_code'] != r['unit_as_stated']])
check('category vocabulary', [(r['statement_id'], r['category']) for r in st if r['category'] not in CATEGORY])
check('log_type vocabulary', [(r['statement_id'], r['log_type']) for r in st if r['log_type'] not in LOG_TYPE])
tags = {r['statement_id']: r['subcategories'].split(';') if r['subcategories'] else [] for r in st}
check('subcategories vocabulary', [(i, t) for i, L in tags.items() for t in L if t not in SUBCATEGORY])
check('subcategories sorted, no repeats', [i for i, L in tags.items() if L != sorted(set(L))])
check('policy_response rows untagged, all others tagged',
      [i for i, L in tags.items() if (byid[i]['category'] == 'policy_response') == bool(L)])
check('restates points at other existing statements',
      [(r['statement_id'], t) for r in st for t in filter(None, r['restates'].split(';'))
       if t not in byid or t == r['statement_id']])
rs = {r['statement_id']: [t for t in r['restates'].split(';') if t] for r in st}
check('restates sorted, no repeats', [i for i, L in rs.items() if L != sorted(set(L))])
check('restates has no 2-cycles (A -> B -> A)', sorted({tuple(sorted((i, t))) for i, L in rs.items() for t in L if i in rs.get(t, [])}))
check('quote and statement filled', [r['statement_id'] for r in st if not r['quote'].strip() or not r['statement'].strip()])

# 2. units
un = rd(os.path.join(MON, 'temperature_log_statement_units.csv'))
keys = {t: {r[k] for r in rd(os.path.join(XW, t + '.csv'))} for t, k in TARGET_TABLE.items()}
check('units.statement_id in statements', [r['statement_id'] for r in un if r['statement_id'] not in byid])
check('target_table vocabulary', [(r['statement_id'], r['target_table']) for r in un if r['target_table'] not in TARGET_TABLE])
check('target_key exists in target_table',
      [(r['statement_id'], r['target_key']) for r in un if r['target_key'] not in keys.get(r['target_table'], ())])
check('target_key matches cdcr_code', [(r['statement_id'], r['target_key']) for r in un
                                      if r['target_key'].split('-')[0] != r['cdcr_code']])
check('units.cdcr_code is one of the statement\'s', [(r['statement_id'], r['cdcr_code']) for r in un if r['statement_id'] in byid
                                                    and r['cdcr_code'] not in byid[r['statement_id']]['cdcr_code'].split(';')])
check('relation vocabulary', [(r['statement_id'], r['relation']) for r in un if r['relation'] not in RELATION])
check('unit_basis vocabulary', [(r['statement_id'], r['unit_basis']) for r in un if r['unit_basis'] not in UNIT_BASIS])
check('date_basis vocabulary', [(r['statement_id'], r['date_basis']) for r in un if r['date_basis'] not in DATE_BASIS])
check('dates are real YYYY-MM-DD, from <= to',
      [(r['statement_id'], r['date_from'], r['date_to']) for r in un
       if not (day(r['date_from']) and day(r['date_to']) and day(r['date_from']) <= day(r['date_to']))])
check('one row per (statement_id, target_key, date_from)',
      [k for k, n in collections.Counter((r['statement_id'], r['target_key'], r['date_from']) for r in un).items() if n > 1])
grp = collections.Counter((r['statement_id'], r['unit_as_written']) for r in un if r['relation'] == 'one_of_these')
check('one_of_these has 2+ candidates', [k for k, n in grp.items() if n < 2])

# 3. hand-tag notes file (gitignored; skipped in a clone without notes/)
if os.path.exists(TAGS):
    with open(TAGS, encoding='utf-8') as f:
        lines = [l.strip() for l in f.read().splitlines() if l.strip() and not l.startswith('#')]
    check('hand-tag notes file: one line per statement', [k for k, n in collections.Counter(l.split(' ')[0] for l in lines).items() if n > 1])
    hand = {'TLS-' + l.split(' ')[0]: sorted(l.split(' ', 1)[1].split(';')) if ' ' in l else [] for l in lines}
    check('subcategories match the hand-tag notes file (both ways)',
          [i for i in sorted(set(ids) | set(hand)) if hand.get(i, []) != tags.get(i)])
else:
    print('skip hand-tag notes file (not in this clone)')

# 4. spot readings
import build_spot_readings as bsr  # noqa: E402
SRD = os.path.join(MON, 'spot_readings')
raw = rd(os.path.join(SRD, 'raw.csv'))
sloc = rd(os.path.join(SRD, 'locations.csv'))
sdrops = rd(bsr.DROPS)
TAKEN = {'court_monitor', 'plaintiffs_counsel', 'cdcr_staff', 'class_member', 'not_stated'}
INSTRUMENT = {'handheld', 'wall_thermometer', 'thermo_gun', 'resident_thermometer', 'weather_website', 'not_stated'}
VALUE_LABEL = {'', 'hand', 'hand_2', 'wall', 'wall_2'}
ROOM = {'', 'cell', 'dayroom/common area', 'dorm', 'hallway', 'office', 'control booth'}
SOURCE = {'written', 'inferred_name', 'inferred_only_record'}
PLACE_TYPE = {'kitchen', 'dining', 'health care', 'work/industry', 'education', 'program office/admin', 'canteen',
              'chapel', 'visiting', 'gym/recreation', 'other non-housing'}
DROP_REASON = {'copy_in_other_filing'}


def num(v):
    try:
        return 30 <= float(v) <= 150
    except ValueError:
        return False


def pages(spec):
    out = set()
    for part in filter(None, spec.split(';')):
        a, _, b = part.partition('-')
        out |= set(range(int(a), int(b or a) + 1))
    return out


def hhmm(t):
    return bool(re.fullmatch(r'\d{4}', t)) and ((int(t[:2]) < 24 and int(t[2:]) < 60) or t == '2400')


lk = lambda r: tuple(r[k] for k in bsr.LOC_KEY)  # noqa: E731
rk = lambda r: tuple(r[k] for k in bsr.READING_KEY)  # noqa: E731
instrument_of = collections.defaultdict(set)
for r in raw:
    instrument_of[lk(r)].add(r['instrument'])
check('spot raw: statement_id exists, same report and prison, page within the statement\'s pages',
      [(r['statement_id'], r['page']) for r in raw if r['statement_id'] not in byid
       or byid[r['statement_id']]['report'] != r['report']
       or r['cdcr_code'] not in byid[r['statement_id']]['cdcr_code'].split(';')
       or int(r['page']) not in pages(byid[r['statement_id']]['page'])])
check('spot raw: date_basis vocabulary', [r['statement_id'] for r in raw if r['date_basis'] not in DATE_BASIS])
check('spot raw: dates real, from <= to', [(r['statement_id'], r['date_from']) for r in raw
                                          if not (day(r['date_from']) and day(r['date_to']) and day(r['date_from']) <= day(r['date_to']))])
check('spot raw: time HHMM (0000-2359 or 2400) or blank', [(r['statement_id'], r['time']) for r in raw if r['time'] and not hhmm(r['time'])])
check('spot raw: temp_f, alt_f numbers (30-150) or blank; alt_f only with temp_f',
      [(r['statement_id'], r['temp_as_written']) for r in raw if (r['temp_f'] and not num(r['temp_f']))
       or (r['alt_f'] and not (num(r['alt_f']) and r['temp_f']))])
check('spot raw: taken_by, reported_by, instrument, value_label vocabularies',
      [(r['statement_id'], r['housing_unit_as_written']) for r in raw if r['taken_by'] not in TAKEN
       or r['reported_by'] not in TAKEN or r['instrument'] not in INSTRUMENT or r['value_label'] not in VALUE_LABEL])
check('spot raw: one row per reading (location, date_from, time, value_label)',
      [k for k, c in collections.Counter(map(rk, raw)).items() if c > 1])
check('spot locations: one row per raw location, both ways',
      [k for k, c in collections.Counter(map(lk, sloc)).items() if c > 1] + sorted(set(map(lk, raw)) ^ set(map(lk, sloc))))
check('spot locations: weather-website rows have no unit or place; others exactly one, and it exists',
      [lk(l) for l in sloc if (instrument_of[lk(l)] == {'weather_website'} and (l['unit_key'] or l['place_key']))
       or (instrument_of[lk(l)] != {'weather_website'}
           and not ((l['unit_key'] in keys['housing_units']) ^ (l['place_key'] in keys['places'])))])
cdcr_of = {lk(r): r['cdcr_code'] for r in raw}
check('spot locations: key prefix matches cdcr_code',
      [lk(l) for l in sloc if (l['unit_key'] or l['place_key']) and (l['unit_key'] or l['place_key']).split('-')[0] != cdcr_of.get(lk(l))])
check('spot locations: vocabularies, and each source/type column filled iff its key or value is',
      [lk(l) for l in sloc if l['room_type'] not in ROOM
       or bool(l['unit_source']) != bool(l['unit_key']) or (l['unit_source'] and l['unit_source'] not in SOURCE)
       or bool(l['place_basis']) != bool(l['place_key']) or (l['place_basis'] and l['place_basis'] not in SOURCE)
       or bool(l['place_type']) != bool(l['place_key']) or (l['place_type'] and l['place_type'] not in PLACE_TYPE)
       or bool(l['room_type_source']) != bool(l['room_type'])
       or (l['room_type_source'] and l['room_type_source'] not in {'written', 'inferred_numbering', 'inferred_page_order'})])
check('spot drops: one row per reading, reason vocabulary, kept_in is a statement with kept readings',
      [k for k, c in collections.Counter(map(rk, sdrops)).items() if c > 1]
      + [rk(d) for d in sdrops if d['reason'] not in DROP_REASON or d['kept_in'] not in byid
         or not any(r['statement_id'] == d['kept_in'] for r in raw)])
with open(os.path.join(SRD, 'clean.csv'), newline='', encoding='utf-8') as f:
    clean_cols = next(csv.reader(f), [])
clean_rows = rd(os.path.join(SRD, 'clean.csv'))
try:
    rebuilt, err = bsr.build()[0], ''
except (ValueError, KeyError) as e:
    rebuilt, err = None, f'build_spot_readings.py fails: {e!r}'
check('spot clean: builds, same columns in order, matches a rebuild from raw',
      [err] if err else ([] if clean_cols == bsr.COLS and clean_rows == rebuilt
                         else ['clean.csv is stale: run scrapers/heat/monitoring/build_spot_readings.py']))

print(f'\n{len(st)} statements, {len(un)} unit rows, {len(raw)} raw spot readings; ' + ('all checks passed' if not FAIL else f'{len(FAIL)} failed'))
sys.exit(1 if FAIL else 0)
