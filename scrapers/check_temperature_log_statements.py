"""Checks for data/heat/monitoring/temperature_log_statements.csv and temperature_log_statement_units.csv.

python3 scrapers/check_temperature_log_statements.py   -> prints each check; exit 1 if any fails.
Run after any edit to either table and after any rebuild of data/buildings/locations/.
1. statements: statement_id format, unique, in file order (ids are never renumbered; new rows append);
   cdcr_code known (closed prisons allowed); vocabularies for category, log_type, subcategories;
   policy_response rows have no subcategories; restates points at other existing statements.
2. units: statement_id exists; target_key exists in its target_table and matches cdcr_code; vocabularies
   for target_table, relation, unit_basis, date_basis; real YYYY-MM-DD dates with date_from <= date_to;
   one row per (statement_id, target_key, date_from); one_of_these comes in groups of 2+.
3. the hand-tag notes file, if present, matches the subcategories column.
"""
import collections
import csv
import datetime
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
MON = os.path.join(REPO, 'data', 'heat', 'monitoring')
XW = os.path.join(REPO, 'data', 'buildings', 'locations')
TAGS = os.path.join(REPO, 'notes', 'temperature_log_statements_source', 'subcategories_dec12.txt')
sys.path.insert(0, HERE)
from institution_codes import load_codes  # noqa: E402

CATEGORY = {'method', 'thermometer', 'placement', 'missing_entries', 'not_read_at_time', 'records_disagree', 'policy_response'}
LOG_TYPE = {'indoor', 'outdoor', 'both', 'summary', 'sensor'}
SUBCATEGORY = {
    'thermometer_location', 'thermometer_count', 'thermometer_type', 'thermometer_condition', 'thermometer_accuracy',
    'accuracy_check', 'court_monitor_reading', 'cell_vs_dayroom', 'ac_housing',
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
    hand = {'TLS-' + l.split(' ')[0]: sorted(l.split(' ', 1)[1].split(';')) if ' ' in l else [] for l in lines}
    check('subcategories match the hand-tag notes file (both ways)',
          [i for i in sorted(set(ids) | set(hand)) if hand.get(i, []) != tags.get(i)])
else:
    print('skip hand-tag notes file (not in this clone)')

print(f'\n{len(st)} statements, {len(un)} unit rows; ' + ('all checks passed' if not FAIL else f'{len(FAIL)} failed'))
sys.exit(1 if FAIL else 0)
