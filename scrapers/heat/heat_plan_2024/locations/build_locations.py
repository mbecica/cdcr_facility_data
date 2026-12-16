"""Structured location per heat-log reading. Plain python3.

Run: python3 scrapers/heat/heat_plan_2024/locations/build_lookup.py, then this script.

Runs build_levels.py (which resolves each page string's unit: hand rows, then the CCI review
decisions, then the string's own link, then the page rules), then adds what the location lookup and
the crosswalk say about that unit or place, and writes (working files in .cache/heat_log_locations/)
  locations_by_page.csv  one row per (package, page, housing_unit_as_written); raw CSV rows join on those three;
                         readings = the string's cells with a temperature in the raw CSVs (0 when none has one: the
                         row is kept for the join but adds nothing to any share)
  data/heat/heat_plan_2024/indoor/locations.csv  the same table, published
  locations_report.md    coverage by prison and the headline shares (level, cells, place type)

Columns:
  cdcr_code               institution code (SQRC -> SQ, as indoor/raw maps it); package keeps SQRC_MSR_ as written
  facility_key            the unit's facility (housing_units.csv), else the facility the string names
  unit_key                housing unit (crosswalk/housing_units.csv)
  unit_source             how the unit is known: written (the page's string, or a typed cover sheet or other sheet
                          in the package, names it) | inferred_name (another spelling) | inferred_page_order (the
                          page's place in the package or weekly series)
  place_key               crosswalk place (places.csv) or set of identical places (place_sets.csv);
                          ';'-separated when the unit links to several; blank when it has none
  part_key                the part of the place the unit is (place_parts.csv part_key), when the link is to a part
  place_relation          same as building | part of building | part of group | one of these buildings |
                          one of several buildings | several places (links with different relations) |
                          unit not linked to a place | non-housing place
  place_basis             how the place link is known, the same keys as unit_source: housing units take
                          unit_links.csv basis (';'-separated like place_key when the links differ); non-housing
                          places: written (the place's name or building letter is written) | inferred_name
                          (part of the name, or a record whose name names the use) | inferred_numbering (a CMC
                          room code names the building) | inferred_only_record | inferred_page_order
  section, place_type, place_written
                          as in location_lookup.csv (section from a page override when it gives one)
  room_type, room_type_source, room_written, spot_written
                          the room the reading was in and the place inside it, from location_lookup.csv:
                          room_type dayroom/common area | cell | dorm | other room | office | control booth | hallway;
                          room_type_source written | inferred_numbering (how the prison numbers its rooms) | a hand
                          row's basis; spot_written the landmark or fixture as written ("ABOVE PODIUM", "NEAR CELL#216",
                          "SWAMP COOLER", "VARIES"). Tiers and floors are in level.
  level, level_source     from levels_by_page.csv level_key (written | inferred_name | inferred_heights |
                          inferred_same_unit | researcher_review)
  location_note           the researcher's note on a page's location (page_notes.csv), e.g. two sheets for one section and day
"""
import collections
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_lookup as B  # noqa: E402
import build_levels as LV  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(HERE))))

# Section, side or zone written in the string itself (strings on one page that differ only by it must not
# share a location). Used only when the unit is known and the lookup gives no section,
# except that a final "X side" replaces a section read from "A & B". A final letter is not taken when it ends
# a list or range ("A, B, C", "C A B", "A-H", "A/B") or follows "Fac."; a bare "C A" counts only when C is the
# unit's facility letter, and a bare letter that is the unit's facility letter is not a section.
SIDE_END = re.compile(r"\b'?([A-H])'?\s*-?\s*SIDE$")
ZONE = re.compile(r'\bZONE\s*-?\s*(\d)\b')
LETTER_END = re.compile(r'(?:^|[\s/,-])([A-H])$')
LIST_END = re.compile(r'\b[A-H]\s*(?:[,/&-]\s*|\s+)[A-H]$')
FAC_END = re.compile(r'\bFAC(?:ILITY|\.)?\s*[A-H]$')
PAIR = re.compile(r'^([A-H]) ([A-H])$')


TIER_TAIL = re.compile(r'\s*/\s*(1ST|2ND|3RD) TIER$')

def written_section(s, facility_key):
    """-> (section, replaces): the section the string writes, and whether it replaces one read from 'A & B'.
    A tier after the section ("B3 / C / 2nd tier", circled tiers) is looked past
    when the letter before it is A-E."""
    sec, rep = _written_section(s, facility_key)
    t = TIER_TAIL.sub('', ' '.join(s.upper().split()))
    if not sec and t != ' '.join(s.upper().split()):
        sec2, rep2 = _written_section(t, facility_key)
        if sec2 in ('A', 'B', 'C', 'D', 'E'): return sec2, rep2
    return sec, rep


def _written_section(s, facility_key):
    s = ' '.join(s.upper().split())
    m = SIDE_END.search(s)
    if m:
        return m.group(1), '&' in s
    m = ZONE.search(s)
    if m:
        return 'ZONE ' + m.group(1), False
    m = PAIR.match(s)
    if m:
        return (m.group(2), False) if facility_key.endswith('-' + m.group(1)) else ('', False)
    bare = s.strip(' /')
    if len(bare) == 1 and facility_key.endswith('-' + bare):  # "B" alone on a B-facility page = the facility
        return '', False
    if LIST_END.search(s) or FAC_END.search(s):
        return '', False
    m = LETTER_END.search(s)
    return (m.group(1), False) if m else ('', False)

# (place_key, part as named) -> part_key; the lookup's link targets carry the part's name, not its key
PART_KEY = {(r['place_key'], r['part']): r['part_key']
            for r in B.read(os.path.join(REPO, 'data', 'buildings', 'locations', 'place_parts.csv'))}

OUT = B.OUT
PUB = {l: os.path.join(REPO, 'data', 'heat', 'heat_plan_2024', l, 'locations.csv') for l in B.LAYERS}

COLS = ['package', 'page', 'cdcr_code', 'form', 'housing_unit_as_written', 'readings',
        'facility_key', 'unit_key', 'unit_source', 'place_key', 'part_key', 'place_relation', 'place_basis',
        'section', 'place_type', 'place_written', 'room_type', 'room_type_source', 'room_written', 'spot_written',
        'level', 'level_source', 'location_note']


def nonhousing_basis(h, lk):
    """Basis of a non-housing place link: the hand page row's, the string override's, or the lookup stage's."""
    if h.get('place_key'):
        return h.get('basis', '')
    src, rule = lk.get('link_source', ''), lk.get('rule', '')
    if src == 'override':
        return lk.get('note', '')
    if src == 'place name':
        return 'written'
    if src == 'inference':  # CMC: a room code names its building by letter; a building letter is the building's own ID
        return 'inferred_numbering' if rule.startswith('room') else 'written'
    if src == 'place name (fuzzy)':
        return 'inferred_name'
    return ''


def main():
    pages = LV.main()  # also writes levels_by_page.csv and level_report.md
    _, targets, _, _ = B.load_crosswalk()
    notes = {(r['package'], int(r['page'])): r['location_note'] for r in LV.rd(os.path.join(HERE, 'page_notes.csv'))}
    unit_fac = {u['unit_key']: u['facility_key'] for u in LV.rd(os.path.join(B.XW, 'housing_units.csv'))}
    link_basis = collections.defaultdict(list)  # same order as targets (one entry per unit_links row)
    for l in LV.rd(os.path.join(B.XW, 'unit_links.csv')):
        link_basis[l['unit_key']].append(l['basis'])

    out, mism = [], collections.Counter()
    for p in pages:  # one per indoor/raw page string; readings = its raw rows
        lk, h, u = p['lookup'], p['hand'] or {}, p['unit_key']
        row = dict(package=p['package'], page=p['page'], cdcr_code=p['cdcr_code'], form=p['form'],
                   housing_unit_as_written=p['housing_unit_as_written'], readings=p['readings'],
                   unit_key=u, unit_source=p['unit_basis'], section=p['section'], place_type=p['place_type'],
                   place_written=lk.get('place_written', ''), room_type=p['room_type'],
                   room_type_source=lk.get('room_type_source', ''), room_written=lk.get('room_written', ''),
                   spot_written=p['spot_written'],
                   level=p['level'], level_source=p['level_key'],
                   location_note=notes.get((p['package'], p['page']), ''), layer=p['layer'])
        if u:
            row['facility_key'] = unit_fac.get(u, '')
            t = targets.get(u, [])
            lb = link_basis.get(u, [])
            row['place_basis'] = lb[0] if len(set(lb)) == 1 else ';'.join(lb)
            if len(t) == 1:
                row['place_key'], row['part_key'], row['place_relation'] = t[0][0], PART_KEY.get(t[0][:2], ''), t[0][2]
            else:
                row['place_key'] = ';'.join(x[0] for x in t)  # several: every candidate place, as in the lookup
                row['part_key'] = ';'.join(PART_KEY.get(x[:2], '') for x in t) if any(x[1] for x in t) else ''
                # several links: their shared unit_links relation, else 'several places'
                row['place_relation'] = ((t[0][2] if len({x[2] for x in t}) == 1 and t[0][2] else 'several places')
                                         if t else 'unit not linked to a place')
            if p['unit_from'] == 'string' and row['place_key'] != lk.get('place_key', ''):
                mism[(u, row['place_key'], lk.get('place_key', ''))] += row['readings']
        else:
            pk = h.get('place_key') or lk.get('place_key', '')
            row.update(facility_key=lk.get('facility_key', ''), place_key=pk, part_key='',
                       place_relation='non-housing place' if pk else '',
                       place_basis=nonhousing_basis(h, lk) if pk else '')
            if h.get('place_type'):
                row['place_type'] = h['place_type']
            if h.get('location_written') and not row['place_written']:
                row['place_written'] = h['location_written']
        if h.get('room_type') and not row['room_type']:  # hand call (FOL 0524 p66: the dayroom sheet's slot)
            row['room_type'], row['room_type_source'] = h['room_type'], h.get('basis', '')
        if row['unit_key']:
            ws, replaces = written_section(row['housing_unit_as_written'], row['facility_key'])
            if ws and (not row['section'] or replaces):
                row['section'] = ws
        out.append(row)

    unused = set(notes) - {(r['package'], r['page']) for r in out}
    if unused:
        sys.exit(f'page_notes.csv rows match no page: {sorted(unused)}')
    out.sort(key=lambda r: (r['cdcr_code'], r['package'], r['page'], r['housing_unit_as_written']))
    # working copy: every layer, with its layer column; published: one file per raw folder, without it
    for path, rows, cols in [(os.path.join(OUT, 'locations_by_page.csv'), out, COLS + ['layer'])] + [
            (PUB[l], [r for r in out if r['layer'] == l], COLS) for l in B.LAYERS]:
        with open(path, 'w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, cols, extrasaction='ignore')
            w.writeheader()
            w.writerows(rows)
    report(out, mism)


def report(rows, mism):
    pct = lambda a, b: f'{100 * a / b:.1f}%' if b else ''
    total = sum(r['readings'] for r in rows)
    housing = [r for r in rows if r['unit_key'] and r['place_type'] == 'housing']
    hn = sum(r['readings'] for r in housing)
    cols = ['unit', 'place', 'section', 'room type', 'spot', 'level']
    by = collections.defaultdict(collections.Counter)
    for r in rows:
        for c in (r['cdcr_code'], 'ALL'):
            x = by[c]
            x['all'] += r['readings']
            x['unit'] += r['readings'] if r['unit_key'] else 0
            x['place'] += r['readings'] if r['place_key'] else 0
            x['section'] += r['readings'] if r['section'] else 0
            x['room type'] += r['readings'] if r['room_type'] else 0
            x['spot'] += r['readings'] if r['spot_written'] else 0
            x['level'] += r['readings'] if r['level'] else 0
    out = ['# Structured locations (heat-log readings)', '',
           f'Built by build_locations.py. {len(rows):,} page strings ({sum(1 for r in rows if r["readings"]):,} with a reading), {total:,} readings; '
           f'{len(housing):,} housing page strings with a unit ({hn:,} readings, {pct(hn, total)}).', '']

    def table(title, key, rs, n):
        c = collections.Counter()
        for r in rs:
            c[key(r)] += r['readings']
        return [f'## {title}', '', '| value | readings | share |', '| --- | ---: | ---: |'] + \
            [f'| {k or "(blank)"} | {v:,} | {pct(v, n)} |' for k, v in c.most_common()] + ['']
    out += table('Level (housing readings)', lambda r: r['level'] or 'unknown', housing, hn)
    out += table('Level source (housing readings)', lambda r: r['level_source'] or 'none', housing, hn)
    out += table('Room type (housing readings; cell = inside a cell)', lambda r: r['room_type'], housing, hn)
    out += table('Spot written (housing readings)', lambda r: 'written' if r['spot_written'] else '', housing, hn)
    out += table('Unit source (housing readings)', lambda r: r['unit_source'], housing, hn)
    out += table('Place relation (all readings)', lambda r: r['place_relation'], rows, total)
    out += table('Place type (all readings)', lambda r: r['place_type'], rows, total)
    out += ['## Coverage by prison (share of all readings with each field)', '',
            '| prison | readings | ' + ' | '.join(cols) + ' |', '| --- | ---: |' + ' ---: |' * len(cols)]
    for c in sorted(by, key=lambda c: (c == 'ALL', c)):
        x = by[c]
        out.append(f'| {c} | {x["all"]:,} | ' + ' | '.join(pct(x[k], x['all']) for k in cols) + ' |')
    out += ['', f'## Own-string rows whose place differs from location_lookup.csv ({len(mism)}; should be 0)', '']
    out += [f'- {u}: here {a or "(blank)"}, lookup {b or "(blank)"} ({n:,} readings)' for (u, a, b), n in mism.most_common()]
    with open(os.path.join(OUT, 'locations_report.md'), 'w') as f:
        f.write('\n'.join(out) + '\n')
    print(f'{len(rows)} page strings, {total} readings; housing {hn} ({pct(hn, total)}); place mismatches {len(mism)}')


if __name__ == '__main__':
    main()
