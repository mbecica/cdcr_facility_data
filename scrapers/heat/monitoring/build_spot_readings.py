"""Write the cleaned spot temperature readings from the raw table.

python3 scrapers/heat/monitoring/build_spot_readings.py

Spot readings are temperatures someone took or reported outside CDCR's routine logs (court monitors, plaintiffs'
counsel, class members), as quoted in the court filings behind temperature_log_statements.csv. The tables follow
the indoor heat-plan log (data/heat/heat_plan_2024/indoor/): raw keeps each reading as each filing gives it,
clean has the indoor clean columns so a reading can be set beside CDCR's log for the same unit, date and time.

Input: data/heat/monitoring/spot_readings/raw.csv and locations.csv (one row per report, page,
housing_unit_as_written and spot_as_written), data/buildings/locations/ (housing_units, unit_links, places), and
scrapers/heat/monitoring/spot_drops.csv (readings repeated in another filing, keyed like raw by report, page,
housing_unit_as_written, spot_as_written, date_from, time and value_label; with reason and kept_in).
Output: data/heat/monitoring/spot_readings/clean.csv.

Rules:
- Weather-website values (instrument weather_website) are left out: they are not readings at the prison.
- Only readings with a single temperature; ranges (temp_f blank) are left out.
- Readings dated only to a span of days (date_from != date_to) are left out: clean needs one day to compare.
- Readings listed in spot_drops.csv are left out; kept_in names the statement whose rows keep them.
- For a reading in a housing unit: facility_key from housing_units; place_key, place_relation and place_basis from
  unit_links (the unit must have exactly one link, to a place or place set). For a reading at a non-housing place:
  place_key and place_basis from locations.csv, facility_key from places, place_relation "non-housing place".
- Weather-website rows have no unit or place in locations.csv.
- doubtful = yes where the source gives two values ("84 or 85"): temp_f keeps the first, raw keeps alt_f.
"""
import csv
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
SR = os.path.join(REPO, 'data', 'heat', 'monitoring', 'spot_readings')
XW = os.path.join(REPO, 'data', 'buildings', 'locations')
DROPS = os.path.join(HERE, 'spot_drops.csv')

LOC_KEY = ('report', 'page', 'housing_unit_as_written', 'spot_as_written')
READING_KEY = LOC_KEY + ('date_from', 'time', 'value_label')
COLS = ['report', 'page', 'statement_id', 'cdcr_code', 'housing_unit_as_written',
        'facility_key', 'unit_key', 'unit_source', 'place_key', 'place_relation', 'place_basis', 'place_type',
        'section', 'room_type', 'room_type_source', 'spot_written', 'location_note',
        'date', 'time', 'value_label', 'temp_f', 'doubtful', 'taken_by', 'reported_by', 'instrument']


def rd(p):
    with open(p, newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))


def build():
    """Return the clean rows and the counts of what was kept and left out; raise ValueError on bad input."""
    loc = {tuple(r[k] for k in LOC_KEY): r for r in rd(os.path.join(SR, 'locations.csv'))}
    units = {r['unit_key']: r for r in rd(os.path.join(XW, 'housing_units.csv'))}
    places = {r['place_key']: r for r in rd(os.path.join(XW, 'places.csv'))}
    links = {}
    for r in rd(os.path.join(XW, 'unit_links.csv')):
        links.setdefault(r['unit_key'], []).append(r)
    drops = {tuple(r[k] for k in READING_KEY): r for r in rd(DROPS)}
    used, out, n = set(), [], Counter()
    for r in rd(os.path.join(SR, 'raw.csv')):
        dk = tuple(r[k] for k in READING_KEY)
        if dk in drops:
            used.add(dk)
            n['left out: ' + drops[dk]['reason']] += 1
            continue
        if r['instrument'] == 'weather_website':
            n['left out: weather website'] += 1
            continue
        if r['temp_f'] == '':
            n['left out: no single temperature'] += 1
            continue
        if r['date_from'] != r['date_to']:
            n['left out: no single day'] += 1
            continue
        lk = tuple(r[k] for k in LOC_KEY)
        if lk not in loc:
            raise ValueError(f'no locations.csv row for {lk}')
        l = loc[lk]
        o = {c: r.get(c, '') for c in COLS}
        o.update({c: l[c] for c in ('unit_key', 'unit_source', 'place_key', 'place_basis', 'place_type', 'section',
                                    'room_type', 'room_type_source', 'spot_written', 'location_note')})
        if l['unit_key']:
            ul = links.get(l['unit_key'], [])
            if len(ul) != 1 or ul[0]['target_table'] not in ('places', 'place_sets'):
                raise ValueError(f'{l["unit_key"]}: spot readings need exactly one unit_links row to a place or '
                                 f'place set (found {[x["target_table"] for x in ul]})')
            o.update(facility_key=units[l['unit_key']]['facility_key'], place_key=ul[0]['target_key'],
                     place_relation=ul[0]['relation'], place_basis=ul[0]['basis'], place_type='housing')
        elif l['place_key']:
            if l['place_key'] not in places:
                raise ValueError(f'{l["place_key"]} not in places.csv')
            o.update(facility_key=places[l['place_key']]['facility_key'], place_relation='non-housing place')
        else:
            raise ValueError(f'no unit_key or place_key for {lk}')
        o['date'] = r['date_from']
        o['doubtful'] = 'yes' if r['alt_f'] else 'no'
        out.append(o)
    unused = set(drops) - used
    if unused:
        raise ValueError(f'spot_drops.csv rows that matched no raw reading: {sorted(unused)[:5]}')
    n['kept'] = len(out)
    return out, n


def main():
    try:
        out, n = build()
    except ValueError as e:
        sys.exit(str(e))
    with open(os.path.join(SR, 'clean.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=COLS, lineterminator='\n')
        w.writeheader()
        w.writerows(out)
    for k, v in sorted(n.items()):
        print(f'{k}: {v}')


if __name__ == '__main__':
    main()
