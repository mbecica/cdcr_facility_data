"""Build two tables in data/buildings/locations/:
  footprint_places.csv  one row per place linked to a footprint by its OpenStreetMap name, or by a name on a CDCR site plan
                        (KEY_PLAN; a footprint can hold several places)
  footprint_sets.csv    one row per place set, with its candidate footprints listed in one cell
Needs shapely. Run after build_building_heights.py and build_places.py.
OSM names with no place go to .cache/building_heights/osm_bridge/osm_unmatched.csv for checking.
A set's count of matching footprints equals its count of places, but no source says which footprint is which place, so
the set row gives the values every candidate shares and ranges for the rest. Sets that share candidates name each other
in shared_with_sets; do not add footprints across them."""
import collections
import csv
import json
import re
from pathlib import Path

from shapely.geometry import Point, shape

ROOT = Path(__file__).resolve().parents[3]
LOC = ROOT / 'data' / 'buildings' / 'locations'
FOOTPRINTS = ROOT / 'data' / 'buildings' / 'building_footprints.geojson'
OSM = ROOT / 'sources' / 'openstreetmap' / 'osm_cdcr_buildings.csv'
BRIDGE = ROOT / '.cache' / 'building_heights' / 'osm_bridge'

SQ = {'Adjustment Center / Death Row Unit 2': 'SQ-20', 'East Cell Block': 'SQ-24',
      'North Cell Block / Death Row Unit 1': 'SQ-23', 'South Cell Block': 'SQ-28', 'West Cell Block': 'SQ-30',
      'Gymnasium': 'SQ-33', 'Mattress Manufacturing': 'SQ-39', 'Dining Halls': 'SQ-26'}
# COR OSM names that are SPI names, not building codes (COR's only SPI "Boiler Plant" is 210R).
COR_NAMES = {'Boiler Plant': 'COR-210R'}
# Names CDCR wrote on a drawn site plan, matched to footprints by shape and position (the plan is not to scale or north-up).
# (cdcr_code, footprint_id, place_key, name as written, source)
KEY_PLAN_SRC = 'Cal eProcure 0000001035 Plan Sheet M2.51 Facility Key Plan (2014)'
KEY_PLAN = [('CMF', 'CMF-fp-012', 'CMF-901', 'C DORM', KEY_PLAN_SRC),
            ('CMF', 'CMF-fp-007', 'CMF-902', 'D DORM', KEY_PLAN_SRC),
            ('CMF', 'CMF-fp-001', 'CMF-spi51552', 'MHCB', KEY_PLAN_SRC)]
# (prison, place sets sharing one pool of footprints, housing prototype of the pool)
SET_POOLS = [('CCWF', ['CCWF-set-270'], '270_housing_unit'),
             ('PVSP', ['PVSP-set-270'], '270_housing_unit'),
             ('VSP', ['VSP-set-crosspod'], 'cross_pod_dorm_1story'),
             ('CCWF', ['CCWF-set-crosspod'], 'cross_pod_dorm_1story'),
             ('MCSP', ['MCSP-set-270'], '270_housing_unit'),
             ('NKSP', ['NKSP-set-270'], '270_housing_unit'),
             ('SATF', ['SATF-set-180'], '180_housing_unit'),
             ('SATF', ['SATF-set-270v'], '270_variant_18k'),
             ('SATF', ['SATF-set-xpod'], 'xpod_2story_dorm'),
             ('WSP', ['WSP-set-270'], '270_housing_unit'),
             ('ISP', ['ISP-set-270'], '270_housing_unit'),
             ('WSP', ['WSP-set-L1dorm'], 'level1_dorm_standard'),
             ('SOL', ['SOL-set-L1dorm'], 'level1_dorm_standard'),
             ('VSP', ['VSP-set-270'], '270_housing_unit'),
             ('KVSP', ['KVSP-set-L1dorm'], 'level1_dorm_standard'),
             ('CEN', ['CEN-set-270'], '270_housing_unit'),
             ('HDSP', ['HDSP-set-A', 'HDSP-set-B'], '270_housing_unit'),
             ('HDSP', ['HDSP-set-C', 'HDSP-set-D'], '180_housing_unit'),
             ('KVSP', ['KVSP-set-180'], '180_housing_unit'),
             ('SVSP', ['SVSP-set-270'], '270_housing_unit'),
             ('SVSP', ['SVSP-set-180'], '180_housing_unit')]


def rd(p):
    with open(p, newline='') as f:
        return list(csv.DictReader(f))


def write(p, rows):
    with open(p, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def cmc_codes(places):
    """CMC building letter or number -> place keys, from the SPI names and agency numbers."""
    d = collections.defaultdict(set)
    for k, r in places.items():
        if r['cdcr_code'] != 'CMC' or not r['spi_structure_number'] and not r['place_name'].startswith('Dormitory'):
            continue
        n = r['place_name'].upper()
        for m in re.finditer(r'BLDG\.? ([A-Z]{1,2}(?: ?- ?\d|\d)?)\b', n):
            d[m.group(1).replace(' ', '').replace('-', '')].add(k)
        for m in re.finditer(r'\(([A-Z0-9]{1,3})\)', n):
            d[m.group(1)].add(k)
        m = re.match(r'\d+-([A-Z]{1,2}\d?)$', r['spi_agency_structure_no'] or '')
        if m:
            d[m.group(1)].add(k)
    return d


def osm_links(fp, places):
    """-> (footprint_places rows, unmatched OSM names)."""
    cm = cmc_codes(places)
    out, miss = [], []
    for o in rd(OSM):
        c, n = o['cdcr_code'], o['name']
        if not n or c not in ('CMC', 'COR', 'SQ'):
            continue
        code = ''
        if c == 'CMC':
            m = re.search(r'\(([^()]+)\)\s*$', n)
            code = (m.group(1) if m else n if re.fullmatch('[A-Z]{1,2}', n) else '').replace('-', '').replace(' ', '')
            key = {'M': {'CMC-5'}, 'N': {'CMC-6'}}.get(code) or cm.get(code, set())  # SPI number and name disagree; use the name
            basis = 'inferred_name'  # OSM name carries the SPI building letter or number
        elif c == 'COR':
            m = re.fullmatch(r'(\d[ABC])0?(\d)', n)
            k = m and f'COR-{m.group(1)}0{m.group(2)}'
            key = {k} if k in places else set()
            basis = 'written'  # OSM name is the SPI building code
            if not key and n in COR_NAMES:
                key = {COR_NAMES[n]}
                basis = 'inferred_name'  # OSM name and SPI name match
        else:
            k = SQ.get(n)
            key = {k} if k else set()
            basis = 'inferred_name'  # OSM name and SPI name match
        p = Point(float(o['lon']), float(o['lat']))
        hit = [d for d, g in fp if d['cdcr_code'] == c and g.contains(p)]
        note = 'SPI agency number and name disagree on M/N; linked by the SPI name' if c == 'CMC' and code and code in 'MN' else ''
        if c == 'COR' and len(key) == 1 and not hit:  # V-shaped 180 units: the OSM point falls in the notch
            near = sorted(((g.distance(p) * 95000, d) for d, g in fp if d['cdcr_code'] == c), key=lambda x: x[0])
            if near[0][0] <= 15 and near[1][0] > 30 and near[0][1]['is_housing'] == 'yes':
                hit = [near[0][1]]
                note = (f'OSM point is about {near[0][0]:.0f} m outside this V-shaped footprint; '
                        f'next nearest is about {near[1][0]:.0f} m away')
        if len(key) == 1 and len(hit) == 1:
            k = min(key)
            out.append(dict(cdcr_code=c, footprint_id=hit[0]['footprint_id'], place_key=k, relation='same as building',
                            basis=basis, source=f"OSM {o['osm_type']}/{o['osm_id']}", source_name=n,
                            place_name=places[k]['place_name'], note=note))
        else:
            miss.append(dict(cdcr_code=c, osm_id=o['osm_id'], osm_name=n, places=';'.join(sorted(key)),
                             footprints=';'.join(d['footprint_id'] for d in hit),
                             why='no place match' if not key else 'several places (conflict)' if len(key) > 1
                             else 'point not inside one footprint'))
    return out, miss


def key_plan_links(fp, places):
    ids = {d['footprint_id'] for d, _ in fp}
    out = []
    for c, f, k, n, src in KEY_PLAN:
        if f not in ids or k not in places:
            raise SystemExit(f'key-plan link {f} -> {k}: footprint or place missing')
        out.append(dict(cdcr_code=c, footprint_id=f, place_key=k, relation='same as building', basis='written',
                        source=src, source_name=n, place_name=places[k]['place_name'],
                        note='name written on the outline in a CDCR site plan; outline matched by shape and position'))
    return out


def set_rows(fp):
    """One footprint_sets row per place set: values every candidate footprint shares, ranges for the rest."""
    sets = collections.defaultdict(list)
    for r in rd(LOC / 'place_sets.csv'):
        sets[r['set_key']].append(r['place_key'])
    rows = []
    for c, keys, proto in SET_POOLS:
        f = [d['footprint_id'] for d, _ in fp if d['cdcr_code'] == c and d['housing_prototype'] == proto]
        ps = [p for k in keys for p in sets[k]]
        print(keys, proto, len(f), 'footprints', len(ps), 'places')
        if len(f) != len(ps):
            raise SystemExit(f'{keys}: counts differ')
        ds = [d for d, _ in fp if d['footprint_id'] in f]

        def only(col):
            v = {d[col] for d in ds}
            assert len(v) == 1, (keys, col, v)
            return v.pop()

        def rng(col):
            return min(d[col] for d in ds), max(d[col] for d in ds)

        for k in keys:
            (r0, r1), (q0, q1) = rng('roof_p50_ft'), rng('footprint_sqft')
            rngs = {d['stories_range'] for d in ds}
            rows.append(dict(cdcr_code=c, set_key=k, n_places=len(sets[k]), n_candidate_footprints=len(f),
                             shared_with_sets=';'.join(x for x in keys if x != k),
                             housing_prototype=only('housing_prototype'), stories=only('stories'),
                             stories_range=rngs.pop() if len(rngs) == 1 else '',
                             roof_p50_ft_min=r0, roof_p50_ft_max=r1, footprint_sqft_min=q0, footprint_sqft_max=q1,
                             footprint_ids=';'.join(sorted(f)), basis='inferred_count',
                             source='building_heights.csv + place_sets.csv'))
    return rows


def report(out, miss, fp, places):
    h = {d['footprint_id']: d for d, _ in fp}
    for c in sorted({r['cdcr_code'] for r in out} | {r['cdcr_code'] for r in miss}):
        m = [r for r in out if r['cdcr_code'] == c]
        print(c, len(m), 'rows', sum(h[r['footprint_id']]['is_housing'] == 'yes' for r in m), 'on housing footprints;',
              sum(r['cdcr_code'] == c for r in miss), 'unmatched')
    print('CHECK housing place on non-housing footprint, or reverse:')
    for r in out:
        if r['place_key']:
            is_h = 'HOUS' in r['place_name'].upper() or places[r['place_key']]['spi_structure_type'] == 'DORMITORY'
            if is_h != (h[r['footprint_id']]['is_housing'] == 'yes'):
                print('  ', r['footprint_id'], r['source_name'], r['place_key'], r['place_name'],
                      h[r['footprint_id']]['housing_prototype'])
    dup = [k for k, v in collections.Counter(r['place_key'] for r in out if r['place_key']).items() if v > 1]
    print('places on 2+ footprints', dup)
    for r in miss:
        if r['why'] != 'no place match':
            print('  miss', r)
    print('SQ/COR no place:', [r['osm_name'] for r in miss if r['cdcr_code'] != 'CMC' and r['why'] == 'no place match'])


def main():
    with open(FOOTPRINTS) as f:
        fp = [(ft['properties'], shape(ft['geometry'])) for ft in json.load(f)['features']]
    places = {r['place_key']: r for r in rd(LOC / 'places.csv')}
    out, miss = osm_links(fp, places)
    out += key_plan_links(fp, places)
    cnt = collections.Counter(r['footprint_id'] for r in out)
    for r in out:
        if cnt[r['footprint_id']] > 1:
            r['relation'] = 'footprint covers several places'
    sets_out = set_rows(fp)
    BRIDGE.mkdir(parents=True, exist_ok=True)
    write(LOC / 'footprint_places.csv', out)
    write(LOC / 'footprint_sets.csv', sets_out)
    write(BRIDGE / 'osm_unmatched.csv', miss)
    report(out, miss, fp, places)


if __name__ == '__main__':
    main()
