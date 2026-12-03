"""Link CDCR's Aug 2024 cooling table to places, then write each place's cooling type.

Run after extract_housing_cooling_types.py (which rewrites the cooling table without place_key).

1. Adds place_key to data/heat/cooling/housing_cooling_equipment_2024.csv: the place in
   data/buildings/locations/places.csv that the CDCR building ID names (the key CODE-building when it exists,
   else the one place whose number or alias is the building ID). `building` stays as written. Exits if a
   building matches no place or more than one.
2. Writes data/buildings/locations/place_cooling_types.csv: one row per place (or part), cooling type and date
   window, from three tables in order:
     cooling_table     the Aug 2024 table, by place_key
     cooling_id_links  a candidate place of a cooling ID takes that ID's types when the table gives it none
     cooling_types     types from other sources; `fills gap` applies only where the first two give no type,
                       `replaces table type` replaces the table's type before the ID links read it
   A cooling_types row with applies_from/applies_to holds only inside that window.

building_types(start, end) gives the same result for one date range, for scripts that type dated records.
"""
import collections
import csv
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COOL = os.path.join(ROOT, 'data', 'heat', 'cooling', 'housing_cooling_equipment_2024.csv')
LOC = os.path.join(ROOT, 'data', 'buildings', 'locations')
PLACES = os.path.join(LOC, 'places.csv')
OUT = os.path.join(LOC, 'place_cooling_types.csv')
OUT_COLS = ['cdcr_code', 'place_key', 'cooling_type', 'type_from', 'applies_from', 'applies_to']
FROM = {'table': 'cooling_table', 'id link': 'cooling_id_links', 'other source': 'cooling_types'}


def read(path):
    with open(path, newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))


def write(path, cols, rows):
    with open(path, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def add_place_keys():
    """Step 1: place_key on every cooling-table row."""
    byname = collections.defaultdict(set)
    rows_places = read(PLACES)
    places = {r['place_key'] for r in rows_places}
    for r in rows_places:
        for n in [r['place']] + [a for a in r['aliases'].split(';') if a]:
            byname[(r['cdcr_code'], n.strip().upper())].add(r['place_key'])
    rows = read(COOL)
    cols = [c for c in rows[0] if c != 'place_key']
    cols.insert(cols.index('building') + 1, 'place_key')
    bad = []
    for r in rows:
        key = f"{r['cdcr_code']}-{r['building']}"
        hits = {key} if key in places else byname.get((r['cdcr_code'], r['building'].strip().upper()), set())
        if len(hits) != 1:
            bad.append((r['cdcr_code'], r['building'], sorted(hits)))
            continue
        r['place_key'] = next(iter(hits))
    if bad:
        sys.exit(f'{len(bad)} rows without exactly one place, e.g. {bad[:5]}')
    write(COOL, cols, rows)
    print(f'{COOL}: {len(rows)} rows, {len({r["place_key"] for r in rows})} places')


def _applies(r, start, end):
    """'yes' when cooling_types row r holds for every day in [start, end] (ISO dates), 'no' when for none,
    'partly' when the range crosses the row's window edge. Undated rows always hold; with no range given,
    dated rows hold for none."""
    if start and end and start > end:
        raise ValueError(f'date range runs backwards: {start}..{end}')
    f, t = r['applies_from'], r['applies_to']
    if not (f or t):
        return 'yes'
    if not start or (t and start > t) or (f and end < f):
        return 'no'
    return 'partly' if (f and start < f) or (t and end > t) else 'yes'


class Types(dict):
    """building_types() result; `.partly` = keys whose dated row only partly covers the range asked."""
    partly = frozenset()


def building_types(start=None, end=None):
    """place or part key -> (set of cooling types, origin: 'table' | 'id link' | 'other source'),
    for a record dated start..end (dated cooling_types rows apply only inside their window)."""
    own = collections.defaultdict(set)
    for r in read(COOL):
        own[r['place_key']].add(r['cooling_type'])
    rows = [(r, _applies(r, start, end or start)) for r in read(os.path.join(LOC, 'cooling_types.csv'))]
    other = [r for r, a in rows if a == 'yes']
    repl = collections.defaultdict(set)
    for r in other:  # before the ID links read the cooling place's types
        if r['relation'] == 'replaces table type':
            repl[r['place_key']].add(r['cooling_type'])
    own.update(repl)
    out = {k: (v, 'other source' if k in repl else 'table') for k, v in own.items()}
    via = collections.defaultdict(set)
    for r in read(os.path.join(LOC, 'cooling_id_links.csv')):
        for k in r['candidate_place_keys'].split(';'):
            if k:
                via[k] |= own.get(r['cooling_place_key'], set())
    for k, v in via.items():
        if k not in out and v:
            out[k] = (v, 'id link')
    gap = collections.defaultdict(set)
    for r in other:
        if r['relation'] == 'fills gap' and r['place_key'] not in out:
            gap[r['place_key']].add(r['cooling_type'])
    out.update({k: (v, 'other source') for k, v in gap.items()})
    res = Types(out)
    res.partly = frozenset(r['place_key'] for r, a in rows if a == 'partly' and r['place_key'] not in out)
    return res


def write_place_types():
    """Step 2: place_cooling_types.csv. Undated types first; a dated cooling_types row adds a row for its window
    where the undated tables give the place no type."""
    undated = building_types()
    code = {r['place_key']: r['cdcr_code'] for r in read(PLACES)}
    rows = []
    for k, (types, origin) in undated.items():
        for t in sorted(types):
            rows.append({'cdcr_code': code.get(k.split(':')[0], ''), 'place_key': k, 'cooling_type': t,
                         'type_from': FROM[origin],
                         'applies_from': '', 'applies_to': ''})
    for r in read(os.path.join(LOC, 'cooling_types.csv')):
        if not (r['applies_from'] or r['applies_to']):
            continue
        if r['relation'] != 'fills gap':
            sys.exit(f"dated '{r['relation']}' row for {r['place_key']}: not handled")
        if r['place_key'] not in undated:
            rows.append({'cdcr_code': r['cdcr_code'], 'place_key': r['place_key'], 'cooling_type': r['cooling_type'],
                         'type_from': 'cooling_types', 'applies_from': r['applies_from'], 'applies_to': r['applies_to']})
    missing = [r['place_key'] for r in rows if not r['cdcr_code']]
    if missing:
        sys.exit(f'{len(missing)} keys not in places.csv, e.g. {missing[:5]}')
    rows.sort(key=lambda r: (r['cdcr_code'], r['place_key'], r['applies_from'], r['cooling_type']))
    write(OUT, OUT_COLS, rows)
    print(f'{OUT}: {len(rows)} rows, {len({r["place_key"] for r in rows})} places')


def main():
    add_place_keys()
    write_place_types()


if __name__ == '__main__':
    main()
