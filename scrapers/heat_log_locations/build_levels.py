"""Level per heat-log page. Plain python3.

Reads the lookup outputs (location_lookup.csv, page_overrides*.csv), the crosswalk
(unit_links.csv level, places.csv floor area) and level_building_rules.csv, and writes
(working files in .cache/heat_log_locations/)
  levels_by_page.csv  one row per page and location string: unit, section, spot, level, level_source, level_basis
  level_report.md     coverage by prison and source, the carry-over test, conflicts

Readings get their level by joining on (package, page, housing_unit_as_written).

level_source, first that applies:
  written     the page's string writes a level ("2ND TIER", "T2", "3rd Floor", "Single Floor",
              "lower tier"); "top/upper tier" = the unit's most written level above 1, or the
              story count when every housing footprint at the prison has the same one
  unit        the unit name carries the floor (CMF H-1 = H wing floor 1; crosswalk unit_links level)
  building    the unit's building is single-story (level_building_rules.csv, building_heights.csv)
  same unit   every page of the unit (and section, when the page has one) that writes a level writes
              the same one, on at least MIN_PAGES pages; only for pages whose spot is blank or a tier
              or a spot type that the levelled pages also write (a control booth or dayroom page is
              not carried a tier's level)
level_key (published as level_source in indoor/locations.csv): the same written/inferred keys as the rule files
  written             the level is written on the page ("2ND TIER", "Single Floor", "lower tier")
  inferred_same_unit  "top/upper tier" read as the unit's most written level, or a 'same unit' carry
  inferred_heights    "top/upper tier" read from the prison's uniform story count, or a 'building' level
  inferred_name       a 'unit' level (the floor is in the unit name)
  researcher_review   a level_page_overrides.csv row
level_building_rules.csv basis: inferred_heights (as many single-story footprints as units sharing that
floor area; the standard Level I dorm floor area; every housing footprint at the prison is 1 story; a named
1-story footprint) or written (pages write upper tiers, so the unit is kept off the floor-area rule).
Nothing else fills a level. Conflicts are reported, never settled here.
level_page_overrides.csv (researcher calls on single pages) is applied last; a blank level there clears the page.
"""
import collections
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_lookup as B  # noqa: E402

REPO = os.path.dirname(os.path.dirname(HERE))
XW = os.path.join(REPO, 'data', 'buildings', 'locations')
OUT = os.path.join(REPO, '.cache', 'heat_log_locations')
MIN_PAGES = 2
CARRY_SPOTS = {'', 'tier'}  # plus any spot type the unit's levelled pages write


ORD = re.compile(r'\b([1-4])\s*-?\s*(?:ST|ND|RD|TH)\b|\bT([1-4])\b|\b(?:TIER|FLOOR|FLR|LEVEL)\s*-?\s*([1-4])\b')


def levels_in(s):
    return [next(g for g in m.groups() if g) for m in ORD.finditer(s.upper())]


CCI_SEC_RULES = [  # CCI section letters written in ways cci_rule() doesn't parse
    (re.compile(r'\b[A-C]\s+([A-C])\s+SEC(?:TION)?\b'), True),     # "B3 B C SECTION": letter next to SECTION
    (re.compile(r'\b([A-C])\s*-?\s*DAY\s?ROOM\b'), False),        # "A-DAY ROOM", "A / B DAYROOM"
    (re.compile(r'\bDAY\s?ROOM\s+([A-C])\s*$'), False),            # "A HU7 / DAYRoom B"
    (re.compile(r'\b([A-C])\s+SEC(?:TION)?\s*$'), False),           # "A3 Section A A SECTION"
    (re.compile(r'^\s*B\s*/?\s*([A-C])\s*(?:H\.?\s*U|$)'), False),  # B2 weekly sheets "B A HU2", "B / C H.U2", "B B"
]

CCI_SEC_WORD = re.compile(r'\bSEC(?:TION)?\.?\s*-?\s*([A-C])\b')  # e.g. CCI_MSR_0824 pp448-449

def cci_written_section(s, section, unit):
    """Section from the CCI string when the unit grammar left it blank (or, for "B3 B C SECTION", read the
    facility letter as the section). A letter equal to the unit's facility counts only when the facility is
    also written before it ("A HU7 / DAYRoom A"); a lone "C DAYROOM" on a Facility C unit may be the facility."""
    u, fac = s.upper(), unit.split('-')[-1][:1]
    m = CCI_SEC_WORD.search(u)  # "Sec A", "SEC. B": the word names it a section, so even the facility letter counts
    if m and not section:
        return m.group(1)
    for rx, overrides in CCI_SEC_RULES:
        m = rx.search(u)
        if m and (overrides or not section):
            if m.group(1) == fac and not re.search(rf'\b{fac}\b', u[:m.start(1)]):
                continue
            return m.group(1)
    return section


def rd(p):
    return list(csv.DictReader(open(p, newline='', encoding='utf-8')))


def page_overrides():
    """Linked-layer unit calls per page, by authority: hand rows, then the CCI review decisions,
    then the generated page rules (page_overrides.csv: only on pages whose own string reaches no unit).
    A row whose housing_unit_as_written names one of the page's strings applies to that string; any
    other row (one string, or 'a | b | c' for a whole page) applies to every string on the page."""
    hand, review, rule = (collections.defaultdict(list) for _ in range(3))
    for r in rd(os.path.join(HERE, 'page_overrides_hand.csv')):
        hand[(r['package'], int(r['page']))].append(r)
    for r in rd(os.path.join(HERE, 'cci_review_decisions.csv')):
        if r['unit_key'] not in ('', '?'):
            review[(r['package'], int(r['page']))].append(dict(r, housing_unit_as_written=''))
    for r in rd(os.path.join(OUT, 'page_overrides.csv')):
        rule[(r['package'], int(r['page']))].append(r)

    def pick(rows, s):
        exact = [r for r in rows if r['housing_unit_as_written'] == s]
        if exact:
            return exact[0]
        return rows[0] if len({r['housing_unit_as_written'] for r in rows}) == 1 else None
    return hand, review, rule, pick


RAW = os.path.join(REPO, 'data', 'heat', 'heat_plan_2024', 'indoor', 'raw')


def active_indoor():
    """(package, page, housing_unit_as_written) of every row in indoor/raw/*.csv."""
    keys = set()
    for f in sorted(os.listdir(RAW)):
        if f.endswith('.csv'):
            for r in csv.DictReader(open(os.path.join(RAW, f), newline='', encoding='utf-8')):
                keys.add((r['package'], int(r['page']), r['housing_unit_as_written']))
    return keys


def level_key(p):
    """The published written/inferred key for a page's level (level_source stays the internal step name:
    'written' pages, including "top/upper" ones, are the evidence for the same-unit carry)."""
    src, why = p['level_source'], p['level_basis']
    if src == 'written':
        if 'the upper level written for' in why:
            return 'inferred_same_unit'
        if 'every housing footprint at' in why:
            return 'inferred_heights'
        return 'written'
    return {'unit': 'inferred_name', 'building': 'inferred_heights', 'same unit': 'inferred_same_unit',
            'page override': 'researcher_review', '': ''}[src]


def pages():
    """One row per (package, page, housing_unit_as_written): most pages carry one string, but
    487 carry several (PVSP/LAC/CMF row sheets, CCI one-section-per-reading sheets, NKSP A/B sides)."""
    L = {(r['cdcr_code'], r['form'], r['housing_unit_as_written']): r for r in rd(os.path.join(OUT, 'location_lookup.csv'))}
    hand, review, rule, pick = page_overrides()
    active = active_indoor()  # published indoor page strings: no set-aside, outdoor or A/C-outage pages
    P = {}
    for r in B.read_readings():
        k = (r['package'], int(r['page']), r['housing_unit_as_written'])
        if (re.sub(r'(_Redacted)?(_R)?\.pdf$', '', k[0]), k[1], k[2]) not in active:
            continue
        p = P.setdefault(k, dict(package=k[0], page=k[1], cdcr_code=B.CODE_MAP.get(r['cdcr_code'], r['cdcr_code']),
                                 code_as_entered=r['cdcr_code'], form=r['form'], housing_unit_as_written=k[2], readings=0))
        p['readings'] += 1
    for k, p in P.items():
        # the lookup keys strings on the code as entered (SQRC for SQ's May/June packages), not the mapped code
        lk = L.get((p['code_as_entered'], p['form'], p['housing_unit_as_written'])) or {}
        pk = k[:2]
        unit, usrc = lk.get('unit_key', ''), 'string' if lk.get('unit_key') else ''
        ptype = lk.get('place_type', '')
        section = lk.get('section', '')
        h, rv, ru = pick(hand[pk], k[2]), pick(review[pk], k[2]), pick(rule[pk], k[2])
        o, src = ((h, 'page (hand)') if h and h.get('unit_key') else (rv, 'page (review)') if rv
                  else (None, '') if unit else (ru, 'page (rule)') if ru and ru.get('unit_key') else (None, ''))
        # unit_basis (published as unit_source): written, or how the unit was inferred
        if lk.get('link_source') == 'override':
            ubasis = lk.get('note', '')
        elif lk.get('rule') == 'CCI 4A/4B = A/B':  # 4A/4B = Facility A/B from the same unit blocks in the packages
            ubasis = 'inferred_page_order'
        else:
            ubasis = 'written' if unit else ''
        if o:
            unit, usrc = o['unit_key'], src
            ubasis = (o.get('basis', '') if src != 'page (rule)'
                      else 'written' if o.get('rule') == 'cover sheet' else 'inferred_page_order')
            ptype = o.get('place_type') or 'housing'
            section = o.get('section') or section
        if p['cdcr_code'] == 'CCI' and unit:
            section = cci_written_section(k[2], section, unit)
        p.update(unit_key=unit, unit_from=usrc, unit_basis=ubasis if unit else '', place_type=ptype, section=section,
                 location_type=lk.get('location_type', ''), level_written=lk.get('level_written', ''),
                 level_word=re.sub(r'\s+', ' ', lk.get('level_word', '')).strip(), hand=h, lookup=lk)
    return list(P.values())


def building_rules():
    places = {r['place_key']: r for r in rd(os.path.join(XW, 'places.csv'))}
    links = collections.defaultdict(list)
    unit_level = {}
    for r in rd(os.path.join(XW, 'unit_links.csv')):
        links[r['unit_key']].append(r)
        if r['level']:
            unit_level[r['unit_key']] = r['level']
    rules = rd(os.path.join(HERE, 'level_building_rules.csv'))

    def single(unit):
        code = unit.split('-')[0]
        ls = links.get(unit, [])
        sq = places.get(ls[0]['target_key'], {}).get('sqft', '') if len(ls) == 1 and ls[0]['target_table'] == 'places' else ''
        for r in rules:
            if r['cdcr_code'] not in ('*', code):
                continue
            if (r['match'] == 'prison' or (r['match'] == 'place_sqft' and sq and sq == r['value'])
                    or (r['match'] == 'unit' and unit in r['value'].split(';'))):
                return r if r['stories'] == '1' else None  # stories "none": unit taken off the rules
        return None
    return single, unit_level


def housing_stories():
    """max stories, and the one story count when every housing footprint at the prison shares it"""
    s = collections.defaultdict(set)
    for b in rd(os.path.join(REPO, 'data', 'buildings', 'building_heights.csv')):
        if b['is_housing'] == 'yes' and b['stories'].isdigit():
            s[b['cdcr_code']].add(int(b['stories']))
    return {c: max(v) for c, v in s.items()}, {c: next(iter(v)) for c, v in s.items() if len(v) == 1}


def main():
    P = pages()
    single, unit_level = building_rules()
    maxst, uniform = housing_stories()
    housing = [p for p in P if p['unit_key'] and p['place_type'] == 'housing']

    # written: numbers, then words
    for p in P:
        p['level'], p['level_source'], p['level_basis'] = '', '', ''
        w = p['level_word']
        several = sorted(set(levels_in(p['housing_unit_as_written'])))
        if len(several) > 1:  # "1st & 2nd Tier", "T1 & T2": one sheet for several levels
            p['level_basis'] = 'several levels written (' + ', '.join(several) + '); no single level'
        elif p['level_written']:
            p['level'], p['level_source'], p['level_basis'] = p['level_written'], 'written', 'level written'
        elif w.startswith(('single', 'lower', 'bottom')):
            p['level'], p['level_source'], p['level_basis'] = '1', 'written', f'"{w}" = level 1'
    by_unit = collections.defaultdict(list)
    for p in housing:
        by_unit[p['unit_key']].append(p)
    for u, ps in by_unit.items():  # "top/upper tier" = highest level written for the unit
        up = collections.Counter(q['level_written'] for q in ps if q['level_written'].isdigit() and int(q['level_written']) >= 2)
        code = u.split('-')[0]
        for p in ps:
            if not p['level'] and p['level_word'].startswith(('top', 'upper')):
                if up:
                    top = up.most_common(1)[0][0]
                    p['level'], p['level_source'] = top, 'written'
                    p['level_basis'] = f'"{p["level_word"]}" = the upper level written for {u} ({top})'
                elif code in uniform and uniform[code] >= 2:
                    p['level'], p['level_source'] = str(uniform[code]), 'written'
                    p['level_basis'] = f'"{p["level_word"]}" = level {uniform[code]}: every housing footprint at {code} has {uniform[code]} stories'
                else:
                    p['level_basis'] = f'"{p["level_word"]}" written; no numbered level for {u}'
    # unit, building
    for p in housing:
        if p['level']:
            continue
        u = p['unit_key']
        if u in unit_level:
            p['level'], p['level_source'], p['level_basis'] = unit_level[u], 'unit', f'{u}: floor in the unit name (unit_links level)'
            continue
        r = single(u)
        if r:
            p['level'], p['level_source'], p['level_basis'] = '1', 'building', f'single-story building: {r["basis"]}'
    # same unit (written levels only are evidence)
    groups = collections.defaultdict(list)
    for p in housing:
        groups[(p['unit_key'], '')].append(p)
        if p['section']:
            groups[(p['unit_key'], p['section'])].append(p)
    carry = 0
    for p in housing:
        if p['level'] or p['level_basis'].startswith('several'):
            continue
        g = groups[(p['unit_key'], p['section'])] if p['section'] and any(q['level_source'] == 'written' for q in groups[(p['unit_key'], p['section'])]) else groups[(p['unit_key'], '')]
        lv = [q for q in g if q['level_source'] == 'written']
        vals = collections.Counter(q['level'] for q in lv)
        if len(lv) < MIN_PAGES or len(vals) != 1:
            continue
        spots = CARRY_SPOTS | {q['location_type'] for q in lv}
        if p['location_type'] not in spots:
            p['level_basis'] = f'not carried: spot "{p["location_type"]}" differs from the levelled pages'
            continue
        lvl = next(iter(vals))
        scope = f'{p["unit_key"]} {p["section"]}'.strip() if g is not groups[(p['unit_key'], '')] else p['unit_key']
        p['level'], p['level_source'] = lvl, 'same unit'
        p['level_basis'] = f'all {len(lv)} pages of {scope} that write a level write {lvl}'
        carry += 1

    # page overrides (researcher calls on single pages; blank level = no level)
    ov = {(r['package'], int(r['page'])): r for r in rd(os.path.join(HERE, 'level_page_overrides.csv'))}
    for p in P:
        r = ov.get((p['package'], p['page']))
        if r:
            p['level'], p['level_source'], p['level_basis'] = r['level'], ('page override' if r['level'] else ''), r['basis']

    # carry-over test: leave each written page out, predict it from the unit's other written pages
    ok = bad = 0
    for u, ps in by_unit.items():
        lv = [q for q in ps if q['level_source'] == 'written']
        for i, p in enumerate(lv):
            c = collections.Counter(q['level'] for j, q in enumerate(lv) if j != i)
            if sum(c.values()) >= MIN_PAGES and len(c) == 1:
                if next(iter(c)) == p['level']:
                    ok += p['readings']
                else:
                    bad += p['readings']

    # conflicts
    minority, above = [], []
    for u, ps in by_unit.items():
        c = collections.Counter()
        for q in ps:
            if q['level_source'] == 'written':
                c[q['level']] += 1
        if len(c) > 1:
            top, n = c.most_common(1)[0]
            if n / sum(c.values()) >= 0.8:
                minority += [(q, top) for q in ps if q['level_source'] == 'written' and q['level'] != top]
        r = single(u)
        for q in ps:
            if q['level_source'] != 'written' or not q['level'].isdigit():
                continue
            cap = 1 if r else maxst.get(q['cdcr_code'], 0)
            if cap and int(q['level']) > cap:
                above.append((q, cap, 'its building is single-story (' + r['basis'] + ')' if r else f'no housing footprint at {q["cdcr_code"]} has more than {cap} stories'))

    for p in P:
        p['level_key'] = level_key(p)
    cols = ['package', 'page', 'cdcr_code', 'form', 'housing_unit_as_written', 'readings', 'unit_key', 'unit_from', 'unit_basis', 'place_type',
            'section', 'location_type', 'level_written', 'level_word', 'level', 'level_source', 'level_key', 'level_basis']
    P.sort(key=lambda p: (p['cdcr_code'], p['package'], p['page'], p['housing_unit_as_written']))
    with open(os.path.join(OUT, 'levels_by_page.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, cols, extrasaction='ignore')
        w.writeheader()
        w.writerows(P)

    # report
    srcs = ['written', 'unit', 'building', 'same unit']
    t = collections.defaultdict(collections.Counter)
    for p in housing:
        t[p['cdcr_code']]['all'] += p['readings']
        t[p['cdcr_code']][p['level_source'] or 'none'] += p['readings']
        t['ALL']['all'] += p['readings']
        t['ALL'][p['level_source'] or 'none'] += p['readings']
    lvl = collections.Counter()
    for p in housing:
        lvl[p['level'] or 'unknown'] += p['readings']
    pct = lambda a, b: f'{100 * a / b:.1f}%' if b else ''
    out = ['# Level per reading (housing readings)', '',
           f'Built by build_levels.py. Housing readings: {t["ALL"]["all"]:,}. Carry-over test (leave one written page out, '
           f'predict from the unit\'s other written pages when they all agree): {pct(ok, ok + bad)} of {ok + bad:,} readings.', '',
           '| level | readings | share |', '| --- | --- | --- |']
    out += [f'| {k} | {v:,} | {pct(v, t["ALL"]["all"])} |' for k, v in sorted(lvl.items())]
    out += ['', '| prison | readings | ' + ' | '.join(srcs) + ' | none |', '| --- ' * (len(srcs) + 3) + '|']
    for code in sorted(t, key=lambda c: (c == 'ALL', c)):
        x = t[code]
        out.append(f'| {code} | {x["all"]:,} | ' + ' | '.join(pct(x[s], x['all']) for s in srcs) + f' | {pct(x["none"], x["all"])} |')
    out += ['', f'## Written level differs from the unit\'s usual level ({len(minority)} pages; kept as written)', '',
            '| prison | file | page | string | level | unit | unit usually |', '| --- | --- | --- | --- | --- | --- | --- |']
    out += [f'| {q["cdcr_code"]} | {q["package"]} | {q["page"]} | {q["housing_unit_as_written"]} | {q["level"]} | {q["unit_key"]} | {top} |'
            for q, top in sorted(minority, key=lambda x: (x[0]['unit_key'], x[0]['package'], x[0]['page']))]
    agg = collections.defaultdict(lambda: [0, 0, ''])
    for q, cap, why in above:
        a = agg[(q['unit_key'], q['level'])]
        a[0] += 1
        a[1] += q['readings']
        a[2] = why
    out += ['', f'## Written level above the building data ({len(above)} pages; kept as written)', '',
            '| unit | level written | pages | readings | why flagged |', '| --- | --- | --- | --- | --- |']
    out += [f'| {u} | {l} | {a[0]} | {a[1]:,} | {a[2]} |' for (u, l), a in sorted(agg.items())]
    open(os.path.join(OUT, 'level_report.md'), 'w', encoding='utf-8').write('\n'.join(out) + '\n')
    print(f'pages {len(P)}, housing {len(housing)}; same-unit fills {carry}; carry-over test {pct(ok, ok + bad)} '
          f'({bad:,} of {ok + bad:,} readings wrong); minority pages {len(minority)}; above-building pages {len(above)}')
    print('ALL', {s: pct(t['ALL'][s], t['ALL']['all']) for s in srcs + ['none']})


if __name__ == '__main__':
    main()
