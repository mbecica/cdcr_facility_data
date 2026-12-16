"""Readings lookup: heat-log location strings -> crosswalk units and places.

One row per (cdcr_code, form, housing_unit_as_written) in data/heat/heat_plan_2024/indoor/raw/*.csv and
ac_outage/raw/*.csv (logs kept while the air conditioning was down; same strings, same rules).
The rule files in this folder win over the automatic stages: page rows (page_overrides_hand.csv,
cci_review_decisions.csv) over the string row for that page, and string rows (string_overrides.csv)
over the automatic stages. Raw strings are never changed. Each rule row has a `basis`; `written` is
explicit, every `inferred_` key comes from context (the same keys as data/buildings/locations/):
  written               the location is written on the page, or on another sheet in the same package
  inferred_page_order   the page's place in the package (a unit's run of pages, its empty weekly slot),
                        or other sheets in its weekly series
  inferred_name         another spelling or abbreviation of the unit's or place's name, or a building record
                        (SPI, OpenStreetMap) whose name names the use (CMC "Jacket" -> Laundry, Jacket Factory)
  inferred_only_record  the only building record that could hold it (CMC B diner: the dining record left over)
  inferred_numbering    how the prison numbers its rooms (CMF: a bare 3-digit number is a cell)
  inferred_heights      (level_building_rules.csv) building footprints and floor areas; see build_levels.py
  researcher_review     decided by the researcher from the page image

Automatic stages, first hit wins:
  exact    - the whole string, letters and digits only, equals a unit name
  grammar  - institution prefix and form words stripped, the string split into
             a unit token and the rest; the unit token equals a unit name
             (generic split, then per-prison rules in PRISON_RULES)
A name that matches more than one unit in the prison never links.

Outputs (working files, .cache/heat_log_locations/):
  location_lookup.csv    one row per string, with pages/readings counts
  lookup_misses.csv      unlinked strings by page count
  lookup_nonhousing.csv  strings typed as non-housing places (place_type, place_written)
  lookup_place_links.csv non-housing place keys from fuzzy names or CMC building letters
  page_overrides.csv     page rows set by page-order rules (CCI blocks and cover sheets, NKSP weekly rotation)
  lookup_report.md       share linked, by prison and overall; pages by category
  page_categories.csv    one row per page: what its location reaches

Run: python3 scrapers/heat/heat_plan_2024/locations/build_lookup.py, then build_locations.py
"""
import csv, collections, datetime, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(HERE))))
LAYERS = ('indoor', 'ac_outage')  # data/heat/heat_plan_2024/{layer}/raw/ in, {layer}/locations.csv out
RAWS = {l: os.path.join(REPO, 'data', 'heat', 'heat_plan_2024', l, 'raw') for l in LAYERS}
OUT = os.path.join(REPO, '.cache', 'heat_log_locations')  # working outputs; only {layer}/locations.csv is published
os.makedirs(OUT, exist_ok=True)


def read_readings():
    """Every row of the published indoor/raw/*.csv and ac_outage/raw/*.csv, with `layer` set to its folder."""
    for layer, raw in RAWS.items():
        for f in sorted(os.listdir(raw)):
            if f.endswith('.csv'):
                with open(os.path.join(raw, f), newline='', encoding='utf-8') as fh:
                    for r in csv.DictReader(fh):
                        r['layer'] = layer
                        yield r


REPO_XW = os.path.join(REPO, 'data', 'buildings', 'locations')
XW = os.environ.get('CROSSWALK', REPO_XW)

PREFIXES = {  # institution names written ahead of the unit, beyond the code
    'SAC': ['CSP-SAC', 'CSP SAC', 'CSPSAC', 'CSPSA', 'CSP-SACRAMENTO', 'CSP'],  # CSPSA: 0624 p81
    'WSP': ['WSP-RC', 'WSP RC', 'WSPRC', 'WSP-R/C', 'WSP/RC'], 'LAC': ['CSP-LAC', 'CSP LAC', 'CSPLAC', 'CSP'],
    'COR': ['CSP-COR', 'CSP COR', 'CSP.COR', 'CSP-CORCORAN', 'CORCORAN', 'CSP'],
    'KVSP': ['KERN VALLEY'], 'PVSP': ['PVSD'], 'CIM': ['CIM-FA'],
    'SOL': ['CSP-SOL', 'CSP SOL', 'SOLANO', 'CSP'], 'CEN': ['CSP-CEN'],
    'SQ': ['SQSP', 'SQRC', 'SAN QUENTIN', 'CDCR SQSP', 'SQ'],
    'FOL': ['FOLSOM STATE PRISON', 'FSP'], 'SATF': ['CSATF/SP', 'CSATF SP', 'C/SATF-SP', 'C/SATF SP', 'CSATF'], 'RJD': ['RJDCF'],
    'CRC': ['CRC/NORCO', 'CRC NORCO', 'NORCO'], 'CMC': ['CMC-E', 'CMC-W'],
}

# where the unit token ends and the reading location begins
LOCWORDS = re.compile(r'''(
    \b\d\s*(ST|ND|RD|TH)\b | \bTIERS?\b | \b(FIRST|SECOND|THIRD|FOURTH)\b | \bTEAR\b | \bT\d\b | \bTOP\b | \bUPPER\b | \bLOWER\b |
    \bDAY\s?ROOMS?\b | \bDR\b | \bCONTROL | \bCNTRL | \bCONTRL | \bCONT\b | \bABOVE\b | \bT\.?\s?V\b | \bLEFT\b | \bRIGHT\b |
    \bNEXT\s+TO\b | \bROTUNDA\b | \bLOBBY\b | \bBOTH\b | \bCONTR\b | \bCTRL\b | \bCENTRAL\b |
    \bCO\b | \bBOOTH | \bPODIUM | \bC[AO]P\s+SHOP | \bDESK | \bPANEL | \bOFFICE | \bNURSING | \bOFFICER |
    \b[A-F]\s*-?\s*(SIDE|SEC|SECTION|POD|WING)\b | \b(SIDE|SEC|SECTION|POD|WING)\b |
    \b[A-D](\s*,?\s*&?\s*[A-D]){2,}\b | \bWINGS\b | \bVARIES\b | \bHALL\b | \bFLOOR\b | \bFLR\b | \bFL\s?\d\b | \bFLR\s?\d\b | \bSINGLE\b | \bZONE\b
)''', re.X)
NOISE = [r'\(CIRCLED\)', r'\bCIRCLED\b', r'\?', r'\(SECOND VALUE\)', r'\(CUT OFF\)']
FORMWORDS = [r'HOUSING UNIT', r'TEMP\.? READING LOCATION:?', r'\bH\.?\s?U\.?\s?#?',
             r'\bBLDG\.?', r'\bBLD\.?', r'\bBUIL\.?(?=[\s\d])', r'\bBUILDING\b', r'#',
             r'\bBLOCK\b']  # SAC "C5 Block", "B-7 Block" = the housing building

# reading-location parse of the rest of the string
SECTION = re.compile(r'''\b([A-F])\s*-?\s*(SIDE|SEC|SECTION|POD|WING)\b |
                         \b(SIDE|SEC|SECTION|POD|WING)\s*-?\s*([A-F])\b''', re.X)
LEVEL = [
    (re.compile(r'\b(\d)\s*(ST|ND|RD|TH)\s*(TIER|TEAR|FLOOR|FLR|LEVEL)?\b'), lambda m: m.group(1)),
    (re.compile(r'\b(TIER|FLOOR|FLR|LEVEL)\s*-?\s*(\d)\b'), lambda m: m.group(2)),
    (re.compile(r'\bT(\d)\b'), lambda m: m.group(1)),
    (re.compile(r'\bFLR?\s?(\d)\b'), lambda m: m.group(1)),
    (re.compile(r'\b(FIRST|SECOND|THIRD|FOURTH)\s*(TIER|FLOOR|FLR|LEVEL)\b'),
     lambda m: str(['FIRST', 'SECOND', 'THIRD', 'FOURTH'].index(m.group(1)) + 1)),
]
LEVEL_WORDS = re.compile(r'\b(TOP|UPPER|LOWER|BOTTOM|SINGLE)\s*(TIER|FLOOR)?\b')
# Location inside the unit or place, three ways (the level, from LEVEL above, is the fourth):
# room_type  the kind of room the reading was in, from a room word anywhere in the string (first match wins), a
#            landmark's included ("ABOVE DAYROOM TV" = dayroom); cell, dorm and other room come from room_info(),
#            where a landmark cell ("NEAR CELL#216") is not the room.
# spot_written  the place inside the room as written: a landmark phrase ("ABOVE PODIUM", "NEAR CELL#216",
#            "BEHIND C/O PODIUM") or a fixture ("PODIUM", "OFFICERS AREA", "SWAMP COOLER"), or VARIES.
# Tiers and floors are levels, not rooms or spots.
# a hall with a name before it is a unit (CTF Rainier Hall, CIM Birch Hall), not a hallway
HALLWAY = (r"HALLWAY|CORRIDOR|ROTUNDA|\bHALL'?S\b|\bHALL\s*-?\s*#?\d\b(?!\s*(?:ST|ND|RD|TH)\b)|"
           r'\b(?:LONG|SHORT|NORTH|SOUTH|EAST|WEST|FRONT|BACK|MIDDLE|MAIN|GP|UPPER|LOWER)[\s/-]+HALL\b')
ROOMTYPES = [
    ('control booth', r'CONTROL|CNTRL|\bCONT\b|CONTR\b|CTRL|BOOTH|\bCENTRAL\b|\bCEN\b'),
    ('office', r'OFFICES?\b|\bC[AO]P SHOP'),  # not OFFICER
    ('dayroom/common area', r'DAY\s?ROOM|\bDR\b|COMMON'),
    ('hallway', HALLWAY),
]
_OBJ = r"(?:C\s*/\s*O\b|\b[A-H]\s*/\s*[A-H]\b|\d+\s*/\s*\d+|[^/,()])*"
SPOT = re.compile(
    r"\b(?:ABOVE|NEAR|NEXT\s+TO|BY|BEHIND|IN\s+FRONT\s+OF|OUTSIDE|BETWEEN|UNDER|BELOW|ON\s+(?:THE\s+)?WALL)\b" + _OBJ
    + r"|(?:\b(?:C\s*/\s*O|C\.?O\.?|OFFICER)'?S?'?\s+)?\b(?:PODIUM|DESK|STATION)\b"
    + r"|\b(?:C\s*/\s*O|C\.?O\.?|OFFICER)'?S?'?\s+AREA\b"
    + r"|\b(?:SWAMP|SWAP|WATER)\s+COOLER\b|\bVAR(?:IES|Y)\b", re.I)
# level and room words at the end of a landmark phrase belong to those columns ("NEXT TO TV 2ND TIER", "ABOVE T.V. IN DAYROOM")
SPOT_TAIL = re.compile(r"(?:[\s:-]*\b(?:IN\s+(?:THE\s+)?)?(?:DAY\s?ROOM|\d\s*(?:ST|ND|RD|TH)\b(?:\s*(?:TIER|FLOOR|T)\b)?|TIER\s*-?\s*\d|T\d)\b)+[\s:.-]*$", re.I)


def spot_info(rest):
    """-> (spot_written, rest without the spot phrases). Several spots are joined with '; '."""
    spots, left, i = [], [], 0
    for m in SPOT.finditer(rest):
        t = SPOT_TAIL.sub('', m.group(0)).strip(' -:')
        if t:
            spots.append(re.sub(r'\s+', ' ', t))
        left.append(rest[i:m.start()] + rest[m.start():m.end()][len(SPOT_TAIL.sub('', m.group(0))):])
        i = m.end()
    left.append(rest[i:])
    return '; '.join(spots), ''.join(left)
# Kind of place (place_type) for strings that don't reach a housing unit; first match wins.
# Linked housing units are 'housing'.
PLACETYPES = [
    ('kitchen', r'KITCHEN|BAKERY|CULINARY|PANTRY|\bMK\b|FOOD SERVICE'),
    ('dining', r'DINING|DINER|DINNER|CHOW'),
    ('health care', r'\bCTC\b|INFIRM|INFERM|MEDICAL|CLINIC|\bTTA\b|\bOHU\b|CORRECTIONAL TREATMENT|PHARMACY|DENTAL|\bMHCB\b|\bHOSPITAL'),
    ('chapel', r'CHAPEL|CATHOLIC|PROTESTANT|INTERFAITH|RELIGIOUS'),
    ('education', r'\bED\.?\s+OFFICE|\bGED\b|EDUCATION|\bVOC|SCHOOL|CLASSROOM|LIBRARY|COLLEGE|\bPSCE\b|\bEDUC'),
    ('work/industry', r'\bPIA\b|CALPIA|\bM&R\b|KNIT|\bMILL\b|WORK CENTER|PLANT OPS|LAUNDRY|MAINTENANCE|WAREHOUSE|FABRICS|(?<!COP )(?<!CAP )\bSHOP\b|PRINT PLANT|FACTORY|CLOTHING|\bJKT\b|TOOL ROOM|\bHFM\b|INDUSTR|\bSHOE\b|\bBOOTS?\b|T\.?[\s-]?SHIRT|\bJACKET|\bFABRIC|\bPL\.?\s+OPS\b|WET PROCESSING|TOOL CAGE'),
    ('gym/recreation', r'\bGYM|RECREATION|\bREC\b'),
    ('visiting', r'VISITING|VISITATION|\bVISIT'),
    ('program office/admin', r'PROGRAM OFFICE|ADMINISTRATION|\bADMIN|PROGRAM\b|RECEIVING|DIVISION OFFICE|\bDIV\.?\s+OFFICE|\bR\s*&\s*R\b|WATCH OFFICE'),
    ('canteen', r'CANTEEN|\bCANTE\b'),
    ('other non-housing', r'GATE|SALLY|TOWER|ARMORY|MAILROOM|\bMAIL ROOM'),
]
# place_type from the building's SPI structure type, only when the string names no use
SPI_TYPE = {'DINING/CAFETERIA': 'dining', 'SHOP': 'work/industry', 'CLASSROOM': 'education',
            'OFFICE (INSTITUTIONAL)': 'program office/admin'}
SPOT_ONLY = re.compile(r'^(\d\s*(ST|ND|RD|TH)\b.*|.*\bTIER\b.*|.*\bFLOOR\b.*|DAY\s?ROOM.*|TOP|UPPER|LOWER)$')

# Forms whose rows are sections of one unit, written as a bare letter or "X WING".
# Evidence: PVSP STRH hourly sheets; LAC ASU-1 wing sheets.
FORM_UNITS = {
    ('PVSP', 'strh_sections'): 'PVSP-RHU', ('PVSP', 'local'): 'PVSP-RHU',
    ('LAC', 'lac_asu1'): 'LAC-ASU', ('LAC', 'local'): 'LAC-ASU',
}
FORM_SECTION = re.compile(r'^\s*(?:STRH\s+)?([A-H])(?:\s*-?\s*WING)?\s*$')

CCI_FAC = {'ALPHA': 'A', 'BRAVO': 'B', 'CHARLIE': 'C', 'DELTA': 'D'}
CCI_RX = re.compile(r'''^\s*(?:CCI\b[\s/,.-]*)?(?:FAC(?:ILITY)?\.?\s*[-:,]?\s*)?\(?
    (?P<fac>4A|4B|IV-?A|IV-?B|IV|ALPHA|BRAVO|CHARLIE|[ABC])?\)?[\s/,.-]*
    (?:\(?[ABC]\)?\s*-?\s*\d?[\s/]*)?               # "ALPHA A3 HU#3", "ALPHA (A) H.U.#3": facility repeated
    (?:H\.?\s?/?\s?U\.?\s*[\#:]?|HOUSING\s+UNIT\s*\#?|UNIT\s*\#?)\s*-?\s*(?P<hu>\d)\b
    [\s/,.(-]*(?:(?P<sec>[A-C])\)?\s*[-/]?\s*(?:SEC(?:TION)?\.?)?\b|(?:SEC(?:TION)?\.?\s*-?\s*(?P<sec2>[A-C])\b))?''', re.X)


CCI_PHON = {'ALPHA': 'A', 'BRAVO': 'B', 'CHARLIE': 'C'}


def cci_norm(raw):
    """CCI spellings the grammar reads as HU / facility: "Hv" (HU misread), "RHU 8" / "8-RHU" /
    trailing or leading "RHU" (the 4B HU8 sheets), "H1"/"H-2" (HU 1/2), "4-B" (4B), and a phonetic letter
    after the facility letter as the section ("A Bravo HU3" = facility A, HU 3, section B)."""
    s = raw.upper()
    s = re.sub(r'\bHV\b', 'HU', s)
    s = re.sub(r'\b(4|IV)\s*-\s*([AB])\b', r'\1\2', s)
    s = re.sub(r'^(\s*(?:CCI\s*/?\s*)?)RHU\.?\s+', r'\1', s)
    s = re.sub(r'\bRHU\s*(\d)\b', r'HU \1', s)
    s = re.sub(r'\b(4[AB])\s*-\s*(\d)\s*-\s*RHU\b', r'\1 HU \2', s)
    s = re.sub(r'(HU\s*\d)\s+RHU\b', r'\1', s)
    s = re.sub(r'\b(4[AB])H(\d)\b', r'\1 HU \2', s)
    # H + digit = HU only after 4A/4B, C, or "B " ("CCI C H3", "B H-2 A SECTION"); not "A - H1" (0624 p283-285:
    # one day's A/B/C sheets write A - H1, B - H - I, H-2-C, inside an A5 block)
    s = re.sub(r'^(\s*(?:CCI\s*/?\s*)?(?:C\s*-?\s*|B\s+))H\s*-?\s*(\d)(?!\d)', r'\1HU \2', s)
    s = re.sub(r'^\s*(\d)([ABC])\s+(H\.?U\.?\s*)\1\b', r'\2 HU \1', s)  # "5A HU5" = A5
    s = re.sub(r'(?<=[A-Z0-9])HU', ' HU', s)
    # confirmed strings: "CCI-A / A-HU1", "Bravo B-Section HU4", "A Yard HU3", "4B CCI / 1"
    s = re.sub(r'^\s*CCI\s*-\s*([ABC])\s*/\s*\1\s*-\s*HU', r'CCI \1 HU', s)
    s = re.sub(r'^\s*(ALPHA|BRAVO|CHARLIE)\s+([A-C])\s*-?\s*(SEC(?:TION)?)\s+(H\.?U\.?\s*\d)', r'\1 \4 \2-\3', s)
    s = re.sub(r'^(\s*[ABC])\s+YARD\b', r'\1', s)
    s = re.sub(r'^\s*(4[AB])\s+CCI\s*/\s*(\d)\b', r'\1 HU \2', s)
    # page-top strings: "CCI C FAC HU1"; "FAC-C" (top margin of C 2031 sheets) ahead of the housing unit field
    s = re.sub(r'^(\s*(?:CCI\s*/?\s*)?C)\s+FAC\.?\s+(?=H\.?\s*U)', r'\1 ', s)
    s = re.sub(r'^\s*FAC\s*-?\s*C\s*/\s*(?:CCI\s*/\s*)?(?:H\.?\s*U\.?\s*)?#?\s*(\d)\b', r'C HU \1', s)
    m = re.match(r'^(\s*(?:CCI\s*/?\s*)?[ABC])\s+(ALPHA|BRAVO|CHARLIE)\s+(H\.?U\.?\s*\d)(.*)$', s)
    if m and not re.search(r'SEC', m.group(4)):
        s = f"{m.group(1)} {m.group(3)} {CCI_PHON[m.group(2)]}-SEC{m.group(4)}"
    return s


def cci_rule(raw):
    """CCI: facility + housing unit number + section. Returns (name, section, facility) or None."""
    s = cci_norm(raw)
    s = re.sub(r'\bCCI\b[\s/]*', '', s, count=1).strip()
    m = CCI_RX.match(s)
    if not m:
        return None
    fac = m.group('fac') or ''
    fac = CCI_FAC.get(fac, fac).replace('IV-', '4').replace('IV', '4')
    sec = m.group('sec') or m.group('sec2') or ''
    tail = s[m.end():]
    m2 = re.search(r'\b([A-C])\s*[-.]?\s*SEC(?:TION)?|\bSEC(?:TION)?\.?\s*-?\s*([A-C])\b', tail)
    if m.group('sec') and m2 and (m2.group(1) or m2.group(2)):
        # "HU 1 B / A-SEC", "IV H.U. 7 B A SEC": the letter after the number is the facility
        same = m.group('sec') == (m2.group(1) or m2.group(2))
        if (fac == '4' and m.group('sec') in 'AB') or (fac == '' and not same):  # "HU 1 (A) A SECTION": the letter repeats the section
            fac = fac + m.group('sec')
        sec = m2.group(1) or m2.group(2)
    elif not sec and m2:
        sec = m2.group(1) or m2.group(2)
    if fac == '4':
        fac = ''
    return fac + m.group('hu'), sec, fac


PLACES = []
STOP = {'BLDG', 'BLDG.', 'BUILDING', 'THE', 'AND', 'OF', 'EAST', 'WEST', 'FACILITY', 'FAC', 'CMC', 'CSP',
        'SAC', 'ROOM', 'AREA', 'UNIT', 'NORTH', 'SOUTH'}
SYN = {'DINNING': 'DINING', 'DINER': 'DINING', 'CHAPE': 'CHAPEL', 'EDU': 'EDUCATION', 'EDUC': 'EDUCATION',
       'VOC': 'VOCATIONAL', 'INFIRMARY': 'INFIRMARY', 'INF': 'INFIRMARY', 'PIA': 'PIA', 'GYM': 'GYMNASIUM',
       'MK': 'KITCHEN', 'ROOMS': 'ROOM', 'CLASSROOMS': 'CLASSROOM', 'OFFICES': 'OFFICE', 'SHOPS': 'SHOP',
       'BOOTS': 'BOOT', 'FABRICS': 'FABRIC'}


def words(s):
    out = set()
    for w in re.findall(r'[A-Z]{3,}', (s or '').upper()):
        w = SYN.get(w, w)
        if w not in STOP:
            out.add(w)
    return out


def fuzzy_place(code, text):
    """Best place by word overlap within the prison: (place_key, score, place_name) or None."""
    tw = words(text)
    if not tw:
        return None
    scored = []
    for p in PLACES:
        if p['cdcr_code'] != code:
            continue
        pw = words(p['place_name'] + ' ' + p['aliases'])
        if not pw:
            continue
        shared = tw & pw
        if shared:
            scored.append((len(shared) / len(tw | pw), len(shared), p['place_key'], p['place_name'], frozenset(shared)))
    if not scored:
        return None
    scored.sort(reverse=True)
    best = scored[0]
    second = scored[1][0] if len(scored) > 1 else 0
    # the shared words must point to this place alone among the prison's places
    holders = sum(1 for p in PLACES if p['cdcr_code'] == code and best[4] <= words(p['place_name'] + ' ' + p['aliases']))
    if best[0] >= 0.34 and best[0] - second >= 0.1 and holders == 1:
        return best[2], round(best[0], 2), best[3]
    return None


_letters = None
def cmc_letters():
    """CMC building letter codes from SPI names ("Catholic Chapel - Bldg J") -> place."""
    global _letters
    if _letters is None:
        m = collections.defaultdict(set)
        for p in PLACES:
            if p['cdcr_code'] == 'CMC':
                g = re.search(r'(?:\bBldg\.?\s*|[-,]\s*|\()([A-Z][A-Za-z]?\d?)\)?\s*$', p['place_name'])
                if g:
                    m[g.group(1).upper()].add(p['place_key'])
        _letters = {k: next(iter(v)) for k, v in m.items() if len(v) == 1}
    return _letters


def cmc_letter_place(raw):
    """CMC strings that name a lettered building: room code "Z-233", "Q113A", "B-135";
    a lone letter part "CMC / L / Clothing"; "J - Catholic Chapel"; "Z-Bldg"."""
    s = re.sub(r'\bN/A\b', ' ', raw.upper())
    L = cmc_letters()
    for rx, why in [(r'\b([A-Z]{1,2}\d?)\s?-?\s?\d{3}[A-Z]?\b', 'room code'),
                    (r'\b(H)(?:-[A-Z]|\s?[E-H])(?![A-Z])', 'room letter code'),  # also "H F", "HG" (H F = H-F)  # "H-F / Gym Corridor": East Education rooms E-H, Bldg H ("Education, Bldg H")
                    (r'\b([A-Z]{1,2}\d?)-BLDG\b|\bBLDG\.?\s*([A-Z]{1,2})\b(?!\s*\d)', 'building letter'),
                    (r'(?:^|\s/\s)([A-Z]{1,2}\d?)(?:\s/\s|\s+-\s+[A-Z]{3,}|$)', 'letter part')]:
        for m in re.finditer(rx, s):
            k = next(g for g in m.groups() if g)
            if k in L and k not in ('CMC',):
                return L[k], why + ' ' + k
    return None


def norm(s):
    return re.sub(r'[^A-Z0-9]', '', (s or '').upper())


def read(path):
    with open(path, newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))


def link_status(l):
    """paired / reviewed from unit_links.basis: 'written' (a source names the unit with the
    building, group, yard or design) is paired. Every inferred link was checked by the researcher;
    dropped links are gone from unit_links.csv, so the rest are "reviewed"."""
    return 'paired' if l['basis'] == 'written' else 'reviewed'


def load_crosswalk():
    units = read(os.path.join(XW, 'housing_units.csv'))
    links = read(os.path.join(XW, 'unit_links.csv'))
    parts = {r['part_key']: r for r in read(os.path.join(XW, 'place_parts.csv'))}
    names = collections.defaultdict(lambda: collections.defaultdict(set))
    for u in units:
        for n in [u['unit']] + u['names'].split(';'):
            if norm(n):
                names[u['cdcr_code']][norm(n)].add(u['unit_key'])
    targets = collections.defaultdict(list)
    for l in links:
        if l['target_table'] == 'place_sets':  # one of a set of identical records (place_sets.csv)
            targets[l['unit_key']].append((l['target_key'], '', l['relation'], link_status(l)))
        elif l['target_table'] == 'place_parts':
            p = parts.get(l['target_key'], {})
            targets[l['unit_key']].append((p.get('place_key', ''), p.get('part', ''),
                                           l['relation'], link_status(l)))
        else:
            targets[l['unit_key']].append((l['target_key'], '', l['relation'], link_status(l)))
    part_names = collections.defaultdict(set)  # place_key -> parts
    for p in parts.values():
        part_names[p['place_key']].add(p['part'].upper())
    pnames = collections.defaultdict(lambda: collections.defaultdict(set))
    global PLACES
    PLACES = read(os.path.join(XW, 'places.csv'))
    for p in PLACES:
        for n in [p['place_name']] + p['aliases'].split(';'):
            if len(norm(n)) > 3:
                pnames[p['cdcr_code']][norm(n)].add(p['place_key'])
    global UNIT_FAC, FACS, PLACE_ROW
    PLACE_ROW = {r['place_key']: r for r in read(os.path.join(XW, 'places.csv'))}
    UNIT_FAC = {u['unit_key']: u['facility_key'] for u in units}
    FACS = {r['facility_key'] for r in read(os.path.join(XW, 'facilities.csv'))}
    return names, targets, part_names, pnames


# Strings that name a facility and nothing inside it (none at present; FOL "FMSF" is its own unit, FOL-FMSF).
FACILITY_STRINGS = {}


def facility_of(code, raw, unit_key, facility, token):
    """(facility_key, facility_source): the unit's facility, else one the string writes."""
    if unit_key:
        return UNIT_FAC.get(unit_key, ''), 'unit' if UNIT_FAC.get(unit_key) else ''
    for rx, fk in FACILITY_STRINGS.get(code, []):
        if rx.search(raw.upper().strip()):
            return fk, 'facility name'
    for t in (facility, token):
        m = FACILITY_ONLY.match((t or '').upper().strip(' -'))
        if m:
            l = FAC_WORD.get(m.group(1) or m.group(2), m.group(1) or m.group(2))
            if f'{code}-{l}' in FACS:
                return f'{code}-{l}', 'written'
    return '', ''


def strip_prefix(code, s):
    for a in sorted({code} | set(PREFIXES.get(code, [])), key=len, reverse=True):
        s = re.sub(r'^\s*' + re.escape(a) + r'(?![A-Z0-9])[\s/:\-.,]*', '', s)
    # dotted code: "M.C.S.P", "S.Q.R.C.", "V.S.P"
    for a in sorted({code} | {x for x in PREFIXES.get(code, []) if x.isalpha()}, key=len, reverse=True):
        s = re.sub(r'^\s*' + r'\.?\s?'.join(a) + r'\.?(?![A-Z0-9])[\s/:\-.,]*', '', s)
    return s


FACILITY_ONLY = re.compile(r'^(?:(?:FAC\.?|FACILITY|FACILILTY)\s*[-:]?\s*([A-Z]|ALPHA|BRAVO|CHARLIE|DELTA|ECHO)\.?|([A-Z])\s+FACILITY)$')
FACILITY_AFTER = re.compile(r'\s+(?:FAC\.?|FACILITY)\s*([A-Z])\.?\s*$')  # "BLDG 7 FAC. D", "Building 3 Fac. B" 
FACILITY_WORDS_ONLY = {'CMC': re.compile(r'^(EAST|WEST|E|W)$')}  # CMC E / W = East / West facility


FAC_WORD = {'ALPHA': 'A', 'BRAVO': 'B', 'CHARLIE': 'C', 'DELTA': 'D', 'ECHO': 'E'}


def facility_letter(facility):
    """Single facility letter from the parts split off as facility ('FAC. D', 'FACILITY B. FAC. C' -> '')."""
    ls = set()
    for m in re.finditer(r'(?:FAC\.?|FACILITY|FACILILTY)\s*[-:]?\s*([A-Z]+)|\b([A-Z])\s+FACILITY', facility):
        w = m.group(1) or m.group(2)
        w = FAC_WORD.get(w, w)
        if len(w) == 1:
            ls.add(w)
    return next(iter(ls)) if len(ls) == 1 else ''


def nksp_norm(s):
    """NKSP ways of writing. Upper-case in, upper-case out; NKSP strings only.
    F + facility + B + number = Facility X Building n ("FAC A B1", "FACAB1", "FA B5", "FAB-A3" = A1/A1/A5/A3;
    "FAC A B1" sits in A1's slot both times, B1 has its own pages); "FBB / 1" = B1; FCD n / "FAC C Dorm n" =
    Facility C Dorm = Cn ("FAC C Dorm 3-A" spells it out); M-1, M2, "M1 Dorm", "MSF Dorm 1" = Facility M Dorm n;
    "A-S" / "A-SI" = A side; CTL = control; "Bloc" = block (form word); "INF" (infirmary) = health care."""
    s = re.sub(r'^F(?:AC)?\s*([A-D])\s*-?\s*B\s*-?\s*(?:\1\s*)?(\d)\b', r'\1\2', s)
    s = re.sub(r'^F([A-D])B\s*/\s*(\d)\b', r'\1\2', s)
    s = re.sub(r'^(?:F\s*C\s*D|FAC\.?\s*C\s+DORM)\s*-?\s*(\d)', r'C\1', s)
    s = re.sub(r'^(?:FAC[.:]?\s*)?(?:M|MSF)\s*-?\s*(?:DORM\s*-?\s*)?([12])(?:\s*DORM)?\b', r'M DORM \1', s)
    s = re.sub(r'\b([AB])-SI?\b', r'\1 SIDE', s)
    s = re.sub(r'\bT\s+I\s+E\s+R\b', 'TIER', s)  # Facility B's typed template field "T I E R 2"
    m = re.match(r'^BUILDING\s*(\d)\s*/\s*FAC\W*([A-D])\W+BLD\s*#\s*(?:,\s*([AB]))?\s*(?:/\s*(.*))?$', s)
    if m:  # "Building 5" in the top margin, BLD # box blank (0924 pp384-385); field after it
        s = (m.group(2) + m.group(1) + (' / ' + m.group(3) + ' SIDE' if m.group(3) else '')
             + (' / ' + m.group(4) if m.group(4) else ''))
    s = re.sub(r'#\s*(\d)\s*([AB])\s*,?\s*\2\b', r'# \1 \2', s)  # "BLD #5A, A": the side written twice
    s = re.sub(r'\bTIER\s+([AB])\s*$', r'TIER / \1 SIDE', s)  # "FA B5 / 2nd Tier B"
    s = re.sub(r'\bDAYROOM\s+([AB])\s*$', r'DAYROOM / \1 SIDE', s)  # "A1- / DAYROOM A" (0924 p211)
    s = re.sub(r'\bCTL\b', 'CONTROL', s)
    s = re.sub(r'\bBLOC\b', 'BLOCK', s)
    s = re.sub(r'^INF\b(?!.*\bCTC\b)', 'INF CTC', s) if re.match(r'^INF\b', s) else s
    return s

def cmc_norm(s):
    """CMC ways of writing housing buildings. Upper-case in and out, CMC only.
    The route sheets write one spot per building, 3rd tier: "EAST FACILITY A BUILDING TWO, 3RD TIER",
    "A FACILITY BUILDING 2", "BLDG 7 FAC D, TIER 3", "C-5 FAC, 3RD", "FAC-C-5 BLDG 5 3 FLR", "BLDG 5 3FLR";
    RHU = building 4 in Facility B ("B4-3 RHU" = B4 3rd tier, "RHU BLDG 4", "B-RH BLDG", "B4 FAC. 3RD TIER").
    Rewritten to "FAC X / n / rest" so the facility check still applies."""
    N = r'(\d|ONE|TWO|THREE|FOUR|FIVE|SIX|SEVEN|EIGHT)'
    num = lambda x: NUMWORDS.get(x, x)
    s = re.sub(r'^(?:EAST|WEST)\s+(?=FAC)', '', s)
    s = re.sub(r'\bBIDG\b', 'BLDG', s)  # "FAC-B BIdg. 3" (capital I for l)
    s = re.sub(r'\b(BLDG\.?|BUILDING)\s*(\d)\s+(\d)\s*(FLR|FLOOR)\b', r'\1 \2 / FLR \3', s)
    m = re.match(r'^(?:FAC(?:ILITY)?\.?\s*-?\s*([A-D])|([A-D])\s+FACILITY)\s*,?\s*(?:BUILDING|BLDG\.?|BLD\.?)\s*' + N + r'\b[\s,]*(.*)$', s)
    if m:
        return f"FAC {m.group(1) or m.group(2)} / {num(m.group(3))} / {m.group(4)}".rstrip(' /')
    m = re.match(r'^(?:BUILDING|BLDG\.?|BLD\.?)\s*(\d)\s+FAC\.?\s*([A-D])\b[\s,]*(.*)$', s)
    if m:
        return f"FAC {m.group(2)} / {m.group(1)} / {m.group(3)}".rstrip(' /')
    m = (re.match(r'^FAC\.?\s*-?\s*([A-D])-(\d)\b\s*(?:BLDG\.?\s*\2\b)?[\s,]*(.*)$', s) or
         re.match(r'^([A-D])-(\d)\s+FAC\b\.?[\s,]*(.*)$', s))
    if m:
        return f"FAC {m.group(1)} / {m.group(2)} / {m.group(3)}".rstrip(' /')
    m = re.match(r'^B4(-3)?\s*(?:RHU)?\s*(?:FAC\.?(?:\s*B)?)?\s*(?:,|(?=/)|$)?\s*(.*)$', s)
    if m and re.match(r'^B4(-3|\s*RHU|\s+FAC)', s):
        return 'FAC B / 4 / RHU' + (' TIER 3' if m.group(1) else '') + (' / ' + m.group(2).lstrip('/ ') if m.group(2).strip('/ ') else '')
    m = re.match(r'^(?:B-RH\s+BLDG|RHU\s*(?:FAC\.?\s*B)?[\s,-]*(?:BLDG\.?|BUILDING)\s*4\b(?:\s*BLDG\s*4\b)?)[\s(]*(.*?)\)?$', s)
    if m:
        return 'FAC B / 4 / RHU' + (' / ' + m.group(1) if m.group(1).strip() else '')
    return s


def wsp_norm(s):
    """WSP ways of writing. Upper-case in, upper-case out; WSP strings only,
    after the prefix is stripped. F + facility + B + number = Facility X Building n ("FDB3", "FD-B4",
    "FD B3", "F-DB2"); "FB-D2" / "FB-D-2" = D2 (one writer, all 10 pages in D2's weekly slots);
    "FDH-2" = H2 (in H2's slot); "HOTEL 1" = H1; "MB2" = Facility M Building 2; floor written "FL 2B",
    "Fl-1", "F1 A", "F12" (= Fl 2, l read as 1) on the C dorms; "ASI" / "A-SID" = A side; "T 2" = tier 2;
    "A4 GP" / "A4 OR" / "O.R" (A and B sides of A4) keep GP/OR as the reading location."""
    s = re.sub(r'^F\s*-?\s*([A-DH])\s*-?\s*B\s*-?\s*(\d)\b', r'\1\2', s)
    s = re.sub(r'^FB\s*-\s*D\s*-?\s*(\d)\b', r'D\1', s)
    s = re.sub(r'^FDH\s*-?\s*(\d)\b', r'H\1', s)
    s = re.sub(r'^HOTEL\s*(\d)\b', r'H\1', s)
    s = re.sub(r'^MB\s*(\d)\b', r'M\1', s)
    s = re.sub(r'^([A-D])\s*-?\s*(\d)\s+(GP|O\.?R\.?)(?=\s|/|$)', r'\1\2 / \3', s)
    s = re.sub(r'^([A-D])-?(\d)\s*-?\s*([AB])\s+\1-?\2\s*\3\b', r'\1\2 \3', s)  # "D-4 A D4 A 2nd tier"
    s = re.sub(r'^([CH])\s*-?\s*(\d)\s*-?\s*F(?:LR?\s*-?\s*|1|\s*-?\s*)([12])(?:\s*-?\s*([AB]))?\b', lambda m: f"{m.group(1)}{m.group(2)} / FLOOR {m.group(3)}" + (f" / {m.group(4)} SIDE" if m.group(4) else ''), s)
    s = re.sub(r'^([A-D])\s*-?\s*(\d)\s*-\s*([AB])\s*-\s*SID\s*/\s*E\b', r'\1\2 / \3 SIDE', s)  # "B5-A-SID / E" (wrapped)
    s = re.sub(r'^([A-D])\s*-?\s*(\d)\s*-\s*([AB])\b', r'\1\2 / \3 SIDE', s)  # "C-4-B", "C4-A"
    s = re.sub(r'^([A-D])\s*-?\s*(\d)\s+([AB])(?=\s*\(|\s+T\s*\d|\s*$)', r'\1\2 / \3 SIDE', s)  # "C-4 B (2nd Tier)", "C4-A T 2"
    s = re.sub(r'\b([AB])\s*-?\s*SI\b', r'\1 SIDE', s)
    s = re.sub(r'\b([AB])SIDE\b', r'\1 SIDE', s)  # "2nd Bside"
    s = re.sub(r'^([A-D]\d)\s+([AB])(\s+S)?(?=\s*/|$|\s+\d\s*(?:ST|ND|RD)\b)', r'\1 / \2 SIDE', s)  # "FDB5 A s / 2ND", "D4 A / 2nd tier"
    s = re.sub(r'(^|/)\s*([AB])\s+(?=\d\s*(?:ST|ND|RD)\b)', r'\1 \2 SIDE ', s)  # "FD B3 / B 2nd tier"
    s = re.sub(r'\bT\s+(\d)\b', r'TIER \1', s)
    s = re.sub(r'\bTIER\s*(?:\d\s*)?[#(]?\s*([AB])\b', lambda m: m.group(0)[:m.start(1)-m.start(0)].rstrip(' #') + ' / ' + m.group(1) + ' SIDE', s)  # "TOP TIER A", "2nd Tier A", "TOP TIER #B"
    s = re.sub(r'(^|/)\s*([AB])\s*-\s*(?=(?:\d\s*(?:ST|ND|RD)\s*)?TIER)', r'\1 \2 SIDE ', s)  # "B-TIER 2", "B- 2nd TIER"
    s = re.sub(r'\b([AB])\s+(?=DAYROOM)', r'\1 SIDE ', s)  # "B dayroom", "C3 B Dayroom"
    s = re.sub(r'(^|/)\s*([AB])\s+(?=TIER|LOWER|UPPER|TOP)', r'\1 \2 SIDE ', s)  # "B tier 2", "A Lower Tier"
    s = re.sub(r'\b([AB])\.\s*SIDE\b', r'\1 SIDE', s)  # "A. SIDE"
    s = re.sub(r'/\s*([AB])\s*$', r'/ \1 SIDE', s)  # a lone side letter after the unit
    return s


CIW_NAMES = [(r'MILLER|MIL\.?', 'MILLER'), (r'LATHAM|LATHOM', 'LATHAM'), (r'EMMONS', 'EMMONS'),
             (r'WILSON|WIL', 'WILSON'), (r'HARRISON', 'HARRISON'),
             (r'BARNEBERG|BARNEBURG|BARNEY|BARN|BAR', 'BARNEBERG')]
CIW_INITIAL = {'M': 'MILLER', 'L': 'LATHAM', 'H': 'HARRISON', 'B': 'BARNEBERG', 'E': 'EMMONS'}


def ciw_norm(s):
    """CIW ways of writing. Upper-case in and out, CIW only, after the prefix.
    Each named unit is logged as two weekly series, A side and B side ("Miller A", "Latham B", Emmons B only);
    the side follows the name ("Miller "A"", "WILSON-B", "Latham B - Foyer", "Emmons B (1st Tier)",
    "BARNEBERG A / BARNEBERG A") or the name is cut to its initial ("HB", "BA", "B/A", "B.B", "LA-A", "LA A",
    "L/A", "MB", "EA" = Emmons A, closed for renovation; its "unit closed" sheets). Hallway words after the side with no slash ("BB Long & Short hall") are split off.
    Rewritten to "NAME / X SIDE / rest" so the side reaches the section column.
    "RCU GP HALL" becomes "RCU / GP HALL": the RCU (Forestry) read in its GP hall (user, Dec 2 2026)."""
    s = s.strip()
    m = re.match(r'^RCU\s+(GP\s+HALL)$', s)
    if m:  # Housing Unit box "RCU", Temp. Reading Location box "GP Hall" (0724 pp78-79), joined by the scan
        return 'RCU / ' + m.group(1)
    m = re.match(r'^((?:LONG|SHORT)\s*[/&]?\s*(?:LONG|SHORT)?\s*HALL)\s*/\s*(.+)$', s)
    if m:  # unit name in the Temp. Reading Location field, hall words in the unit box (1024 p33)
        t = ciw_norm(m.group(2))
        if t != m.group(2).strip():
            return t + ' / ' + m.group(1)
    for rx, name in CIW_NAMES:
        m = re.match(r'^(?:' + rx + r')\s*["“”]?\s*-?\s*([AB])["“”]?(?![A-Z0-9])\s*[-(]?\s*(.*?)\)?$', s)
        if m:
            rest = re.sub(r'^/\s*(?:' + rx + r')\s*' + m.group(1) + r'\b\s*', '', m.group(2).strip())  # name written twice
            return f'{name} / {m.group(1)} SIDE' + (' / ' + rest.lstrip('/ ') if rest.strip('/ ') else '')
    m = re.match(r'^([MLHBE])\s*[./-]?\s*([AB])(?:\s*-?\s*\2)?(?![A-Z0-9])\s*(.*)$', s)
    if m:
        rest = m.group(3).strip()
        return f'{CIW_INITIAL[m.group(1)]} / {m.group(2)} SIDE' + (' / ' + rest.lstrip('/ ') if rest.strip('/ ') else '')
    return s


def sq_norm(s):
    """SQ ways of writing. Upper-case in and out, SQ/SQRC only, after the prefix.
    The five H-Unit dorms are the only numbered units: "H UNIT #4", "H-UNIT D4", "H-4", "H5-", "DORM 1 H-UNIT",
    "H-UNIT DORM, DORM 4 PODIUM", "2 DORM 2", "B DORM 3" (B = Facility B, PREA "Facility B H-Unit"), a bare "D1" (0924 p42, Dorm 1's run; inference) all become
    "DORM n / rest"; a bare 1-5 before DESK/PODIUM ("SQ 3 DESK", Dorm 3's run) is read as that dorm (inference,
    checked by the researcher). "R.C" after SQ is the reception-center code. "A/C" with no slash after it is the
    Adjustment Center ("A/C 3RD TIER"). "SB-ALPINE" = South Block, Alpine; "WB" = West Block."""
    s = re.sub(r'^R\.?\s?C\.?\s*/\s*', '', s.strip())
    s = re.sub(r'^A\s*[/.]\s*C\s+(?=\d)', 'ADJUSTMENT CENTER / ', s)
    s = re.sub(r'^SB\s*-\s*(ALPINE|BADGER|DONNER|CARSON)\s*(?:/\s*\1)?', r'\1 / SOUTH BLOCK', s)
    s = re.sub(r'^WB$', 'WEST BLOCK', s)
    fac = ''
    m = re.match(r'^([AB])\s+(?=DORM)', s)
    if m:
        fac, s = 'FAC ' + m.group(1) + ' / ', s[m.end():]
    n = None
    for rx in [r'\bDORM\s*#?\s*([1-5])\b', r'\bH\s*-?\s*UNIT\s*(?:#\s*|D\s*)([1-5])\b',
               r'^H\s*-?\s*([1-5])\s*-?(?=\s|/|$)', r'^([1-5])\s+(?=DESK|PODIUM)', r'^D\s*-?\s*([1-5])(?=\s|/|$)']:
        m = re.search(rx, s)
        if m:
            n = m.group(1); break
    if n is None:
        return fac + s
    rest = re.sub(r'\bDORM\s*#?\s*[1-5]\b|\bH\s*-?\s*UNIT\s*(?:#\s*|D\s*(?=[1-5]))?(?:[1-5]\b)?|^H\s*-?\s*[1-5]\s*-?|^[1-5]\b|^D\s*-?\s*[1-5]\b|\bDORM\b', ' ', s)
    rest = re.sub(r'\bDORM\s+' + n + r'\b', ' ', rest)
    rest = ' / '.join(p.strip(' ,-()') for p in rest.split('/') if p.strip(' ,-()'))
    return fac + f'DORM {n}' + (' / ' + rest if rest else '')


CTF_HALLS = [(r'WHITNEY|WH|W', 'WHITNEY'), (r'LASSEN|LA', 'LASSEN'), (r'RAINIER|RAINER|RA(?=\s+[AB]\b)|R(?=B)', 'RAINIER'), (r'SHASTA|SH', 'SHASTA')]


def cim_norm(s):
    """CIM ways of writing. Upper-case in and out, CIM only, after the prefix.
    "A-2, EASTSIDE/WEST SIDE", "A7, EAST/WEST": a comma after the unit starts the side note.
    "CIM FA-A A-1" = Facility A, A-1 (the "CIM-FAA" form with a hyphen in FAA).
    "MADRONA" = Madrone (B4's hall name); a trailing phone extension ("7122 / 7132") is dropped.
    "BRAVO #3" = B3 (Facility B, unit 3).
    "CA2", "CB1" with no level written: the last digit is the level (the pairs differ by level).
    "0402 / B5" (0824 p61): a number in the Institution box (blind reads 6402, CIM; not an institution) is dropped."""
    s = s.strip()
    s = re.sub(r'^\d{4}\s*/\s*(?=[A-D]\s*-?\s*\d)', '', s)
    s = re.sub(r'^(?:CIM\s*-?\s*)?FA-A\s+(?=A\s*-?\s*\d)', '', s)
    s = re.sub(r'^([A-D]\s*-?\s*\d)\s*,\s*', r'\1 / ', s)
    s = re.sub(r'\bMADRONA\b', 'MADRONE', s)
    s = re.sub(r'(?:\s*/?\s*\b7\d{3}\b)+\s*$', '', s)
    s = re.sub(r'^BRAVO\s*#?\s*(\d)\b', r'B\1', s)
    m = re.search(r'\bC([A-D])\s*-?\s*([12])\b', s)  # Facility C: last digit = level (crosswalk note); add it when no level is written
    if m and not re.search(r'\b\d\s*(?:ST|ND|RD|TH)\b|\bTIER\b', s):
        s = s + ' / ' + {'1': '1ST', '2': '2ND'}[m.group(2)]
    return s


def ctf_norm(s):
    """CTF ways of writing. Upper-case in and out, CTF only, after the prefix.
    A facility word after CTF is dropped ("CTF-C / O WING" = Central, "CTF-N / TORO", "CTF-NORTH RAINIER").
    The four North halls are logged by side: the side after the name or its initials goes to the section column
    ("WHITNEY-B", "WH-B", "WH B", "W B", "LA-B", "LA B", "LASSEN B (3RD TIER)", "RB", "RA A").
    A bare "RA" stays Rainier with no side (string_overrides.csv: the side is written after it when it is).
    A bare wing letter followed by a tier ("CTF / D / 3RD", "CTF / Y (3T)", "ZW 3T", "Z 3RD TIER", "B 3RD TIER")
    is that wing. Dorm names followed by the spot with no slash ("FREMONT BEHIND CO PODIUM") are split."""
    s = s.strip()
    s = re.sub(r'^(?:C|CENTRAL)\s*/\s*(?=[BCDEFGOXYZ]\s*-?\s*W)', '', s)
    s = re.sub(r'^(?:N|NORTH)\s*[/\s]\s*(?=TORO|FREMONT|RAINIER|RAINER|SHASTA|LASSEN|WHITNEY)', '', s)
    for rx, name in CTF_HALLS:
        m = re.match(r'^(?:' + rx + r')(?:\s+HALL)?\s*-?\s*([AB])(?![A-Z0-9])\s*[,(]?\s*(.*?)\)?$', s)
        if m:
            rest = m.group(2).strip()
            return f'{name} / {m.group(1)} SIDE' + (' / ' + rest.lstrip('/ ') if rest.strip('/ ') else '')
    m = re.match(r'^([BCDEFGOXYZ])\s*(?:-?\s*W(?:ING)?)?\s*(?:/|\(|\s)\s*((?:3RD|3T|1ST|TIER).*?)\)?$', s)
    if m:
        return f'{m.group(1)} WING / {m.group(2).strip()}'
    m = re.match(r'^(FREMONT|TORO)(?:\s+DORM)?\s+(BEHIND.*|PODIUM.*)$', s)
    if m:
        return f'{m.group(1)} / {m.group(2)}'
    return s



LIGHT = {'CAL', 'COR', 'CRC', 'HDSP', 'KVSP', 'LAC', 'MCSP', 'PBSP', 'PVSP', 'RJD', 'SATF', 'SOL', 'SVSP', 'VSP'}
LIGHT_PREFIX = {'COR': r'CSPCOR', 'PBSP': r'PBPS', 'PVSP': r'PUSP', 'SATF': r'CSTAF', 'SOL': r'CSPSOL',
                'SVSP': r'A?SVSP|SVS', 'VSP': r'VSPW', 'MCSP': r'MCIC\s*/'}
LIGHT_TAIL = (r'\d?\s*TIER\b|\d?\s*TEIR\b|2D\b|\d\s*(?:ST|ND|RD|TH)\b|T-?\d\b|[A-F]?\s*SEC\w*|[A-F]-?\s*POD\b|'
              r'CON\b|CONTRO\w*|CONTL\b|CNTL\b|CENTL\b|CENT\b\.?|CONTOLL\w*|IN\s+CONTROL|COR\b|GP\b|RHU\b|'
              r'SWAMP|WATER|ALL\s+SECTIONS|CH[A-Z0-9]\b|-?\s*FAC\b')


def light_norm(code, s):
    """Ways of writing at the prisons in LIGHT. Upper-case in and out, after the prefix.
    Prefix typos (CSPCOR, PBPS, PUSP, CSTAF, CSPSOL, ASVSP, SVS, VSPW, "MCIC /"); TEIR = TIER; a unit token followed
    by tier / section / control / pod words with no slash ("B2 CON", "A2-CENT.", "C1 2TIER BSEC", "4A4L GP RHU",
    "B-3 SWAMP COOLER", "B-1 CHD", "C4-FAC") is split there. CRC: the dorm number wherever it is written
    ("Facility - C / Dorm - 307", "Facility C / Dorm C309", "FAC. C 308", "D-203", "C / D307", "Dorm 304th").
    SOL "C14" = Facility C building 14 (as "C 13"); PBSP "MSF - B DORM", "B-DORM" = MSF-B."""
    s = s.strip()
    if code in LIGHT_PREFIX:
        s = re.sub(r'^(?:' + LIGHT_PREFIX[code] + r')(?![A-Z0-9])[\s/:\-.,]*', '', s)
    s = re.sub(r'\bTEIR\b', 'TIER', s)
    s = re.sub(r'^(?:ALPHA|BRAVO|CHARLIE|DELTA|ECHO)\s*/\s*(?=[A-G]\s*-?\s*\d)', '', s)  # SATF "Charlie / C-7"
    s = re.sub(r'^([A-G]\d)\s+' + code + r'\s*/\s*\1\b', r'\1', s)  # SVSP "A5 SVSP / A5": unit written twice
    if code == 'CRC':
        m = re.search(r'\bDORM\W*[A-Z]?\s*([234]\d\d)(?:TH)?\b', s) or re.search(r'(?:^|[\s/,.-])[CDB]?\s*-?\s*([234]\d\d)(?![\d])', s)
        nums = set(re.findall(r'(?<!\d)([234]\d\d)(?!\d)', s))
        if m and len(nums) == 1 or (m and re.search(r'\bDORM\W*[A-Z]?\s*' + m.group(1), s)):
            rest = re.sub(r'.*?' + m.group(1) + r'(?:TH)?', '', s, count=1)
            rest = ' / '.join(p.strip(' ,-:') for p in re.split(r'/', rest) if p.strip(' ,-:'))
            return f'DORM {m.group(1)}' + (' / ' + rest if rest else '')
        return s
    if code == 'PBSP':
        s = re.sub(r'^(?:MSF\s*/\s*)?MSF\s*-\s*([AB])\s+DORM\b', r'MSF-\1 DORM', s)
        s = re.sub(r'^B\s*-\s*DORM\b(?!\s*MSF)', 'MSF-B DORM', s)
        s = re.sub(r'\s*\((UPPER TIER)\)', r' / \1', s)
    if code == 'MCSP':
        s = re.sub(r'^(\d{1,2})\s*\((.*)\)$', r'\1 / \2', s)
    if code == 'SATF':
        s = re.sub(r'^(?:INPAT)\b', 'CTC INPAT', s)
        s = re.sub(r'^7142\s*/\s*', '', s)  # 7142 = the Watch Commander extension written in the unit box
        s = re.sub(r'^([A-G])\s*/\s*(\d)\b', r'\1\2', s)  # "A / 1 / T2": facility on the Institution line
    if code == 'SVSP':
        s = re.sub(r'^\d{4}\s+(?=[A-D]\d)', '', s)  # "5542 C4": a phone extension before the unit
    if code == 'COR':
        s = re.sub(r'^(?:COR\s+)?01\s*/\s*(?=[34][A-C])', '', s)  # "COR 01 / 4A3L"
    if code in ('SOL', 'RJD'):
        # facility letter + building number, kept only when the building is in that facility
        # (RJD "D-19" = 19; SOL "C14" = 14, Facility C; "SOL-A / 6" = 6, Facility A; "B5" stays as written: 5 is in Facility A)
        m = re.match(r'^-?\s*([A-D])\s*[-/]?\s*(\d{1,2})\b(.*)$', s)
        if m and UNIT_FAC.get(f'{code}-{m.group(2)}') == f'{code}-{m.group(1)}':
            s = m.group(2) + (' / ' + m.group(3).strip(' /') if m.group(3).strip(' /') else '')
    m = re.match(r'^([A-Z]?\s*-?\s*\d{1,2}[LR]?|[1-4][ABC]\s*-?\s*\d[LR]?|[A-Z]-\d|Z-UNIT)\s*-?\s*(?=' + LIGHT_TAIL + r')(.*)$', s)
    if m and m.group(2).strip():
        head, tail = m.group(1).strip(' -'), m.group(2).strip()
        tail = re.sub(r'^-?\s*FAC\b\s*', '', tail)
        return head + (' / ' + tail if tail else '')
    return s


LIGHT2 = {'ASP', 'CCWF', 'CEN', 'ISP', 'SCC'}


def light2_norm(code, s):
    """Ways of writing at the prisons in LIGHT2. Upper-case in and out, after the prefix.
    ISP "OHU-Infimary" = OHU-Infirmary (the spelling on the sheets). SCC "FOX UP (65) / DAYROOM",
    "SCC Fox UP (71) DAYROOM", "FOX UP / (75) DAYROOMS" = dorm 65..75 (each in its own dorm's place in the dorm run).
    SCC "Building 1 C Yard" and "B C-1" = C1. ISP "A-5 Cen" = A5, Cen(tral/trol) as the reading location. ASP a bare "390" = OHU 390 (the OHU's place at the head of each week's block).
    CEN "C3 2", "C3 / 2": the 2 is the Temp. Reading Location field, whose printed examples are tiers."""
    s = s.strip()
    if code == 'ISP':
        s = re.sub(r'\bINFIMARY\b', 'INFIRMARY', s)
        s = re.sub(r'^([A-D]\s*-?\s*\d)\s+(CEN\w*)$', r'\1 / \2', s)  # "A-5 Cen" (0624 p26; blind reads A5 Control / Central)
    if code == 'SCC':
        m = re.match(r'^FOX\s+UP\s*/?\s*\((6\d|7\d)\)\s*/?\s*(DAYROOMS?)?\s*$', s)
        if m:
            return m.group(1) + ' / DAYROOM'
        s = re.sub(r'^BUILDING\s+([1-5])\s+C\s+YARD(?=\s*/|$)', r'C\1', s)  # field-pass rest patch
        s = re.sub(r'^B\s*C\s*-\s*([1-5])(?=\s*/|$)', r'C\1', s)  # "B C-1" (0824 p129; both blind readers)
    if code == 'ASP':
        s = re.sub(r'^390(?=\s*/|$)', 'OHU 390', s)
    if code == 'CEN':
        s = re.sub(r'^([A-D]\d)\s*(?:/\s*)?([1-3])$', r'\1 / TIER \2', s)
    return s


def split(code, raw):
    """Generic split into (unit token, rest, facility written, token before form words)."""
    s = raw.upper()
    if code in LIGHT2:
        s = light2_norm(code, strip_prefix(code, s))
    if code == 'CIW':
        s = ciw_norm(strip_prefix(code, s))
    if code == 'WSP':
        s = wsp_norm(strip_prefix(code, s))
    if code == 'SQ':
        s = sq_norm(strip_prefix('SQ', s))
    if code == 'CTF':
        s = ctf_norm(strip_prefix(code, s))
    if code == 'CIM':
        s = cim_norm(strip_prefix(code, s))
    if code in LIGHT:
        s = light_norm(code, strip_prefix(code, s))
    if code == 'FOL':  # "H2", "HU2" = building 2
        s = re.sub(r'^H(?:U)?\s*#?\s*-?\s*([1-5])(?![0-9])', r'\1', strip_prefix(code, s))
    if code == 'NKSP':
        s = nksp_norm(strip_prefix(code, s))
    if code == 'CMC':
        s = re.sub(r'^([A-D])\s*/\s*(?=(?:BUILDING|BLDG\.?|BLD\.?)\s*\d)', r'FAC \1 / ', strip_prefix(code, s))  # "CMC / B / Building 4" (0524 p95)
        s = re.sub(r'^RHU\s*/\s*(?=FAC)', 'RHU ', s)  # "CMC / RHU / Fac B Bldg 4" (0624 p215)
        s = ' / '.join(cmc_norm(p.strip()) for p in s.split('/'))
    s = re.sub(r',\s*([A-Z])(?=\s*(/|$))', r' \1', s)  # NKSP "BLD # 1, A" (the circled side)
    for n in NOISE:
        s = re.sub(n, ' ', s)
    s = re.sub(r'["\u201c\u201d]|(?<![A-Z])\'|\'(?![A-Z])', ' ', s)  # quoted letters: FAC "B", 'A' SIDE
    s = re.sub(r',?\s*\bA OR B\b\s*', ' ', s)
    s = strip_prefix(code, s)
    s = re.sub(r'\bC\s*/\s*O\b', 'CO', s)  # C/O = correctional officer, not a split
    s = re.sub(r'TEMP\.? READING LOCATION:?', '/', s)
    s = re.sub(r'\b([A-F])/(SIDE|SEC|SECTION)\b', r'\1 \2', s)  # "C3 A/SIDE"
    s = re.sub(r'\b([A-F])SID\b', r'\1 SIDE', s)  # "B3- Bsid" (written short)
    s = re.sub(r'\bH\s*/\s*U\b', 'HU', s)  # RJD "H/U #20"
    s = re.sub(r'^ZONE\s*(\d)\s+(?:RM\s+)?(.+)$', r'\2 ZONE \1', s)  # CRC zone sheet "Zone 1 rm 401" = "401 Zone 1"
    s = re.sub(r'\b([A-Z])0([1-9])\b', r'\1\2', s)  # SAC "B01" = B1 (zero-padded)
    s = re.sub(r'(?<!BLDG )(?<!BLDG\. )(?<!BLD )(?<!BUILDING )(?<!H\.U\. )\b(\d)\s+TIER\b(?!\s*\d)', r'TIER \1', s)  # "FDB2 2 Tier"
    s = re.sub(r'(?<=[0-9][A-Z])O(?=[0-9])', '0', s)  # COR "3Bo1": letter O for zero
    s = re.sub(r'\s+FAC\.?\s*(?=/|$)', ' ', s)  # CMC "C-5 Fac. / 3rd"
    s = re.sub(r'^\s*FA([ABD-H])(?=\s*/|\s+[A-Z]|$)', r'FAC \1 /', s)  # "CIM-FAA / A-5": FAA = Facility A
    parts = [p.strip(' -,') for p in re.split(r'/|\s-\s', s) if p.strip(' -,')]
    facility = ''
    while len(parts) > 1 and (FACILITY_ONLY.match(parts[0]) or
                              (code in FACILITY_WORDS_ONLY and FACILITY_WORDS_ONLY[code].match(parts[0]))):
        facility = (facility + ' ' + parts.pop(0)).strip()
    if not parts:
        return '', '', facility, ''
    unit, rest = parts[0], parts[1:]
    for m in LOCWORDS.finditer(unit):
        if m.start() > 0:
            rest = [unit[m.start():]] + rest
            unit = unit[:m.start()]
            break
    m = FACILITY_AFTER.search(unit)
    if m and m.start() > 0:
        facility = (facility + ' ' + m.group(0).strip()).strip()
        unit = unit[:m.start()]
    unit = re.sub(r'^\s*F([A-D])B\s*-?\s*(\d)', r'\1\2', unit)  # FAB4 = Facility A Building 4
    before = unit.strip(' ,.-')
    for w in FORMWORDS:
        unit = re.sub(w, ' ', unit)
    return unit.strip(' ,.-'), ' / '.join(rest), facility, before


def _room_rules():
    """room_type_rules.csv: per-prison rules for a number that is a cell (or other room) only by how the prison numbers them."""
    p = os.path.join(HERE, 'room_type_rules.csv')
    out = collections.defaultdict(list)
    if os.path.exists(p):
        for r in read(p):
            out[r['cdcr_code']].append(r)
    return out


ROOM_RULES = None


def room_info(xc, raw, rest, token, rule, unit_key, room_type):
    """-> (room_type, room_written, room_type_source). room_type comes in from the room words (source written).
    "% of readings inside cells" = room_type 'cell'.
    - a cell word: "In Cell", "Cell 216" -> cell (written); "NEAR CELL#216" is a landmark (spot_written), not the room.
    - ROOM/RM n -> 'other room'; DORM n -> 'dorm' (written), unless the unit itself is a dorm (CRC-DORM-310,
      LAC-MSF-DORM-1), where a DORM n names a unit or a misread of it.
    - a bare 3-digit number, or one in brackets after a tier ("3rd TIER (328)"): room_written is kept; the type comes only
      from a prison rule in room_type_rules.csv (source 'inferred_numbering'). Without a rule a bracketed number is kept with
      the type from the room words, and a bare number is left out (it is often the unit again).
    Bare numbers are not guessed: ASP/CRC write building and dorm numbers that way, CMC/WSP 4-digit numbers look like extensions."""
    global ROOM_RULES
    if ROOM_RULES is None:
        ROOM_RULES = _room_rules()
    R = rest.upper()
    src = 'written' if room_type else ''

    def written(t):
        m = re.search(re.escape(t).replace(r'\ ', r'\s*'), raw, re.I)
        return m.group(0) if m else t

    m = re.search(r'\b(NEAR\s+)?(IN\s+CELL\b|CELL\s*#?\s*\d+)', R)
    if m:
        if m.group(1):  # a landmark: the reading was taken outside the cell
            return room_type, '', src
        return 'cell', written(m.group(2)), 'written'
    tok = token.upper().split(None, 1)
    unit_is_dorm = 'DORM' in unit_key.upper()
    parts = [p.strip(' ()') for p in R.split('/')]
    if (rule.endswith('unit + room number') or rule.endswith('unit + dorm/room in it')) and len(tok) == 2:
        parts.append(tok[1].strip(' ()'))
    for p in parts:
        m = re.fullmatch(r'(DORM|ROOM|RM)\.?\s*#?\s*(\d{1,4})', p)
        if m and not (unit_is_dorm and m.group(1) == 'DORM'):
            return ('dorm' if m.group(1) == 'DORM' else 'other room'), written(p), 'written'
    cands = [p for p in parts if re.fullmatch(r'\d{3}', p)] + ['(%s)' % n for n in re.findall(r'\((\d{3})\)', R)]
    for c in cands:
        for r in ROOM_RULES.get(xc, []):
            if re.fullmatch(r['pattern'], c):
                return r['room_type'], written(c).strip('()'), 'inferred_numbering'
    paren = [c for c in cands if c.startswith('(')]  # a bare number with no rule is not recorded: it is often the unit again (ASP "420 / 420", CRC "305, 305")
    if paren:
        return room_type, written(paren[0]).strip('()'), src
    return room_type, '', src


def parse_rest(rest):
    r = rest.upper()
    section = ''
    m = SECTION.search(r)
    if m:
        section = m.group(1) or m.group(4)
    if section and re.search(r'\b[A-H](?:\s*[,&+/]\s*|\s+|\s+AND\s+)[A-H]\b|\b(?:SEC\w*|PODS?|WINGS?)\s*[A-H]\s*-\s*[A-H]\b|\b[A-H]\s*-\s*[A-H]\s*(?:SEC|POD|WING)|\b[A-H]{3,}\s*SEC', r):
        section = ''  # field-pass patch: a list or range of sections is not one section
    level = ''
    for rx, f in LEVEL:
        m = rx.search(r)
        if m:
            level = f(m)
            break
    level_word = ''
    m = LEVEL_WORDS.search(r)
    if m and not level:
        level_word = m.group(0).lower()
    spot = spot_info(rest)[0]
    room_type = next((t for t, rx in ROOMTYPES if re.search(rx, r)), '')
    return section, level, level_word, room_type, spot


def resolve(names, code, key):
    hits = names[code].get(key, set())
    return (next(iter(hits)), '') if len(hits) == 1 else ('', 'ambiguous' if hits else '')


def candidates(token, rest, before=''):
    """Unit-name candidates from the unit token, in order: (name, section, rule)."""
    t = token.upper()
    yield norm(t), '', 'unit token'
    if before and norm(before) != norm(t):
        yield norm(before), '', 'unit token with form words'
    first_rest = rest.split('/')[0].strip().split(' ')[0] if rest else ''
    if first_rest.startswith('WING'):  # "Z-Wing" was cut at WING
        yield norm(t + ' WING'), '', 'letter + wing'
    variants = [(t, '')]
    m = re.match(r'^(\d+)\s*DORM$', t.strip())  # "208 Dorm"
    if m:
        yield 'DORM' + m.group(1), '', 'number + dorm'
    if re.fullmatch(r'\d{3}', t.strip()):  # "401 Zone 1": a bare dorm number (only where no unit has that name)
        yield 'DORM' + t.strip(), '', 'number = dorm number'
    nw = NUMWORDS.get(t.strip())
    if nw:
        yield nw, '', 'number word'
    m = re.match(r'^([A-H])\s+\1\s*-?\s*(\d+)$', t)  # "B B4": facility letter repeated
    if m:
        yield m.group(1) + m.group(2), '', 'facility letter repeated'
    m = re.match(r'^([A-H])\s+(\d+)(?:\s+(\d))?$', t)  # "B 7 2 TIER": letter, unit, then level
    if m:
        yield m.group(1) + m.group(2), '', 'letter + unit' + (', then level ' + m.group(3) if m.group(3) else '')
    # facility written before the unit: "FAC. D - 4", "FAC C3", "Facility C Dorm 308"
    m = re.match(r'^(?:FAC\.?|FACILITY|FACILILTY)\s*-?\s*([A-Z])\b[\s\-,.:]*(.*)$', t)
    m2 = re.match(r'^(?:FAC\.?|FACILITY|FACILILTY)\s*-?\s*([A-Z]\s*-?\d.*|DORM\b.*)$', t)
    if m and m.group(2):
        variants = [(m.group(1) + m.group(2), 'facility + unit'), (m.group(2), 'facility + unit')]
    elif m2:  # "FAC C3 A SIDE", "FACILITY- DORM 203"
        variants = [(m2.group(1), 'facility word + unit')]
    for v, why in variants:
        pre = why + ', ' if why else ''
        if why:
            yield norm(v), '', why
        # "FB4" = Facility B 4 (only reached when FB4 is not itself a name)
        m = re.match(r'^F([A-H])\s*-?\s*(\d+)$', v)
        if m:
            yield m.group(1) + m.group(2), '', pre + 'F + facility + unit'
        # unit + section letter: "C3B", "C4-A", "D2 (B)", "B3 A", "4 (A)", "Whitney B", "RHU G" (A-H: PVSP RHU has sections G, H)
        m = re.match(r'^(.*?\d)\s*[-\s(]*([A-H])\)?$', v) or re.match(r'^(.*?[A-Z0-9])\s+[-(]*([A-H])\)?$', v)
        if m:
            yield norm(m.group(1)), m.group(2), pre + 'unit + section letter'
        # unit word + room/extension number or another name: "M-2 201", "B4 (MADRONE)"
        w = re.split(r'[\s,(]+', v, maxsplit=1)
        if len(w) == 2:
            tail = w[1].strip(' )')
            if re.fullmatch(r'\d{3,4}', tail):
                yield norm(w[0]), '', pre + 'unit + room number'
            elif re.fullmatch(r'(DORM|ROOM|RM|CELL)\s*\d+', tail):
                yield norm(w[0]), '', pre + 'unit + dorm/room in it'
            else:
                yield norm(w[0]), '', pre + 'unit + name:' + norm(tail)
        w = re.split(r'-', v, maxsplit=1)
        if len(w) == 2 and re.search(r'\d', w[0]) and re.fullmatch(r'[A-Z ]{3,}', w[1]):
            yield norm(w[0]), '', pre + 'unit + name:' + norm(w[1])


NUMWORDS = {w: str(i) for i, w in enumerate(
    'ONE TWO THREE FOUR FIVE SIX SEVEN EIGHT NINE TEN ELEVEN TWELVE'.split(), 1)}


def match(names, code, token, rest, before=''):
    amb = False
    for cand, section, rule in candidates(token, rest, before):
        if not cand:
            continue
        uk, a = resolve(names, code, cand)
        amb = amb or bool(a)
        if not uk:
            continue
        if 'unit + name:' in rule:  # the tail must be another name of the same unit
            if resolve(names, code, rule.split(':', 1)[1])[0] != uk:
                continue
            rule = rule.split(':', 1)[0]
        return uk, section, rule, amb
    return '', '', '', amb


def main():
    names, targets, part_names, pnames = load_crosswalk()
    so = {}
    p = os.path.join(HERE, 'string_overrides.csv')
    if os.path.exists(p):
        for r in read(p):
            so[(r['cdcr_code'], r['match'], r['text'].upper())] = r

    # pages and readings count only cells with a temperature: a page with none (all blank, illegible or
    # redacted) keeps its lookup row but adds nothing to any coverage share
    pages = collections.defaultdict(set)
    nread = collections.Counter()
    for r in read_readings():
        k = (r['cdcr_code'], r['form'], r['housing_unit_as_written'])
        pages[k]
        if r['temp_f'] != '':
            pages[k].add((r['package'], r['page']))
            nread[k] += 1

    rows = []
    for (code, form, raw), pg in pages.items():
        xc = code
        unit_key, source, rule, note = '', '', '', ''
        token, rest, facility, before = split(xc, raw)
        section, level, level_word, room_type, spot_written = parse_rest(rest)
        if not room_type and (re.search(HALLWAY, ' '.join(token.split()[-1:] + [rest]).upper())
                              or re.search(r'/\s*HALLS?\s*$', raw, re.I)):
            room_type = 'hallway'  # split() keeps the word before HALL in the token: "EDUCATION NORTH" + "HALL"
        if xc == 'NKSP' and not section and re.match(r'[AB](\s|$)', rest.split(' / ')[0].strip()):
            section = rest.split(' / ')[0].strip()[0]  # NKSP "FBB 4/A", "FBB / A / 2ND TIER": the side after a slash
        if xc == 'CIM' and not section:  # CIM Facility A dorms: one side = the section; both sides = none
            _ew = set(re.findall(r'\b(EAST|WEST)', rest.upper()))
            if len(_ew) == 1: section = _ew.pop()
        fm = FORM_SECTION.match(raw.upper())
        o = so.get((xc, 'string', raw.upper())) or so.get((xc, 'token', token.upper()))
        if not o and ' / ' in raw:  # field-pass patch: override + a reading-location field after it
            _p = raw.split(' / ')
            for _j in range(len(_p) - 1, 0, -1):
                _tail = ' / '.join(_p[_j:]).upper()
                if (LOCWORDS.search(_tail) or re.search(r'\bSEC', _tail) or re.fullmatch(r'[A-H]\s*-\s*[A-H]', _tail)) and so.get((xc, 'string', ' / '.join(_p[:_j]).upper())):
                    o = so[(xc, 'string', ' / '.join(_p[:_j]).upper())]
                    break
        if o:
            unit_key, source, rule = o['unit_key'], 'override', o['match'] + ': ' + o['text']
            section = o.get('section', '') or section
            note = o.get('basis', '')
        elif (xc, form) in FORM_UNITS and fm:
            unit_key, section, source, rule = FORM_UNITS[(xc, form)], fm.group(1), 'form', 'section column of a one-unit form'
        else:
            ciw_side = xc == 'CIW' and ciw_norm(strip_prefix(xc, raw.upper())) != strip_prefix(xc, raw.upper()).strip()
            unit_key, amb = ('', '') if ciw_side else resolve(names, xc, norm(raw))  # CIW: the side goes to the section
            if unit_key:
                source, rule = 'exact', 'whole string'
            elif xc == 'CCI' and cci_rule(raw):
                name, s2, fac = cci_rule(raw)
                if fac in FOUR:  # 4A/4B = Facility A/B (same unit blocks in the packages)
                    name, fac = FOUR[fac] + name[-1], FOUR[fac]
                unit_key, amb2 = resolve(names, xc, norm(name))
                amb = amb or bool(amb2)
                rule = 'CCI facility + HU + section' if fac else 'CCI HU without facility'
                if re.match(r'^\s*(?:CCI\s*/?\s*)?(4[AB]|IV)', raw.upper()):
                    rule = 'CCI 4A/4B = A/B'
                if unit_key:
                    source, section = 'grammar', s2 or section
                else:
                    note = 'parsed as ' + name + (' section ' + s2 if s2 else '')
            else:
                unit_key, s2, rule, amb2 = match(names, xc, token, rest, before)
                if not unit_key and rest:
                    # name split over the first two parts: "MCIC / 17"
                    nxt = rest.split(' / ')[0]
                    uk2, s3, r3, a3 = match(names, xc, token + ' ' + nxt, ' / '.join(rest.split(' / ')[1:]))
                    if uk2 and LOCWORDS.search(nxt) is None:
                        unit_key, s2, rule = uk2, s3, 'first two parts joined, ' + r3
                fl = facility_letter(facility)
                if not unit_key and fl and re.match(r'^\d', token):
                    # facility in its own part: "Fac. D - 4 (A) Side", "FACILITY A / BLDG 3"
                    unit_key, s2, rule, amb3 = match(names, xc, fl + token, rest, fl + before)
                    amb2 = amb2 or amb3
                    if unit_key:
                        rule = 'facility part + ' + rule
                if not unit_key and xc == 'CCI' and cci_label(raw)[0] == 'full':
                    # CCI facility + number without HU ("ALPHA 3 A-SECTION", "CCI A7 A sect")
                    _, name, fac, _, s2 = cci_label(raw)
                    unit_key, amb3 = resolve(names, xc, norm(name))
                    if unit_key:
                        rule = 'CCI facility + number'
                if unit_key:
                    source = 'grammar'
                    section = s2 or section
                note = 'ambiguous name' if (amb or amb2) and not unit_key else ''
            if not unit_key and amb and not note:
                note = 'ambiguous name'
        nh = next((t for t, rx in PLACETYPES if re.search(rx, raw.upper())), '')
        spot_in_building = ''
        if unit_key and nh and source == 'grammar' and len(norm(token)) <= 2 and nh not in ('health care', 'program office/admin'):
            # "CMC / E / Clothing Dist.", "CMC 2/W PIA Wet Processing": a non-housing use named with a bare
            # letter or number; the token gives the building, not a housing unit
            spot_in_building = unit_key
            note = f'non-housing use ({nh}) written with token {token!r}; not linked to {unit_key}'
            unit_key, source, rule, section = '', '', '', ''
        fl = facility_letter(facility)
        uf = UNIT_FAC.get(unit_key, '') if unit_key else ''
        if fl and uf and source != 'override' and uf != f'{xc}-{fl}' and f'{xc}-{fl}' in FACS:
            note = f'facility written ({fl}) is not the unit\'s ({uf}); not linked to {unit_key}'
            unit_key, source, rule, section = '', '', '', ''
        place_key, part, relation, link_status = '', '', '', ''
        if unit_key:
            t = targets.get(unit_key, [])
            if len(t) == 1:
                place_key, part, relation, link_status = t[0]
            elif len(t) > 1:  # one shared unit_links relation is kept; mixed ones are 'several places'
                relation = t[0][2] if len({x[2] for x in t}) == 1 and t[0][2] else 'several places'
                place_key = ';'.join(x[0] for x in t)
            else:
                relation = 'unit not linked to a place'
        place_type, place_written = '', ''
        if unit_key:
            place_type = 'housing'
        else:
            u = nksp_norm(strip_prefix(xc, raw.upper())) if xc == 'NKSP' else raw.upper()
            for t, rx in PLACETYPES:
                if re.search(rx, u):
                    place_type = t
                    break
            ps = [token] + [x.strip() for x in rest.split(' / ') if x.strip()] if token else []
            place_written = ' / '.join(x for x in ps if not SPOT_ONLY.match(x))
            if spot_in_building:
                pass  # the token's building isn't assumed for a non-housing use
            elif place_type or place_written:
                hits = pnames[xc].get(norm(place_written), set()) or pnames[xc].get(norm(raw), set())
                lp = cmc_letter_place(raw) if xc == 'CMC' else None
                fz = (fuzzy_place(xc, place_written) or fuzzy_place(xc, re.split(r'\s*[/,]\s*', place_written)[0])) if place_type else None
                if len(hits) == 1:
                    place_key, source, rule = next(iter(hits)), 'place name', 'exact name'
                elif lp:
                    place_key, source, rule = lp[0], 'inference', lp[1]
                elif fz:
                    place_key, source, rule = fz[0], 'place name (fuzzy)', f'word overlap {fz[1]} with "{fz[2]}"'
        if o and not unit_key and o.get('place_key'):  # override that names a non-housing place
            place_key, source, rule = o['place_key'], 'override', o['match'] + ': ' + o['text']
            place_type = place_type or o.get('place_type', '')
        place_type_source = 'written' if place_type and place_type != 'housing' else ('unit' if place_type == 'housing' else '')
        if place_key and not place_type and ';' not in place_key:
            t_ = SPI_TYPE.get(PLACE_ROW.get(place_key, {}).get('spi_structure_type', ''), '')
            if t_:
                place_type, place_type_source = t_, 'building use (SPI structure type)'
        room_type, room_written, room_type_source = room_info(xc, raw, rest, token, rule, unit_key, room_type)
        facility_key, facility_source = facility_of(xc, raw, unit_key, facility, token)
        if not unit_key and not place_type and facility_key and room_type == 'dayroom/common area':
            # facility-only string naming a dayroom (FOL "FSP / FMSF / Dayroom"): a dayroom is housing
            place_type, place_type_source = 'housing', 'dayroom written'
        sec_known = ''
        if section and place_key and ';' not in place_key:
            sec_known = 'yes' if section.upper() in part_names.get(place_key, set()) else (
                'no' if part_names.get(place_key) else 'place has no parts')
        rows.append(dict(cdcr_code=code, form=form, housing_unit_as_written=raw, facility_written=facility, facility_key=facility_key, facility_source=facility_source, unit_token=token,
                         rest=rest, unit_key=unit_key, place_key=place_key,
                         part_from_unit=part, section=section, section_in_parts=sec_known, place_type=place_type, place_type_source=place_type_source, place_written=place_written,
                         room_type=room_type, room_type_source=room_type_source, room_written=room_written, spot_written=spot_written,
                         level_written=level, level_word=level_word,
                         link_source=source, rule=rule, unit_link_relation=relation,
                         unit_link_status=link_status, pages=len(pg),
                         readings=nread[(code, form, raw)], note=note, **cci_parts(code, raw, names)))
    rows.sort(key=lambda r: (r['cdcr_code'], -r['pages'], r['housing_unit_as_written']))
    cols = list(rows[0])
    with open(os.path.join(OUT, 'location_lookup.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, cols); w.writeheader(); w.writerows(rows)
    with open(os.path.join(OUT, 'lookup_place_links.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, cols); w.writeheader()
        w.writerows(sorted([r for r in rows if r['link_source'] in ('inference', 'place name (fuzzy)')],
                           key=lambda r: (r['cdcr_code'], r['place_key'], -r['pages'])))
    miss = sorted([r for r in rows if not r['unit_key'] and not r['place_type'] and not r['place_key'] and not r['facility_key']], key=lambda r: -r['pages'])
    with open(os.path.join(OUT, 'lookup_nonhousing.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, cols); w.writeheader()
        w.writerows(sorted([r for r in rows if r['place_type'] not in ('', 'housing')], key=lambda r: (r['cdcr_code'], r['place_type'], -r['pages'])))
    with open(os.path.join(OUT, 'lookup_misses.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, cols); w.writeheader(); w.writerows(miss)
    extra = cci_page_overrides(rows, pages, names)
    # page-level coverage: a page reaches a unit from its own string or from a page override
    # (page_overrides.csv: CCI package pattern; page_overrides_hand.csv: hand rows with evidence pages)
    po = {(r['package'], int(r['page'])) for p in (os.path.join(OUT, 'page_overrides.csv'), os.path.join(HERE, 'page_overrides_hand.csv'),
                                                    os.path.join(HERE, 'cci_review_decisions.csv'))
          if os.path.exists(p) for r in read(p) if r['unit_key'] not in ('', '?')}
    byrow = {(r['cdcr_code'], r['form'], r['housing_unit_as_written']): r for r in rows}
    pg = collections.defaultdict(set)
    for k, ps in pages.items():
        for x in ps:
            pg[(k[0], x[0], int(x[1]))].add(k)
    own = sum(1 for k, ks in pg.items() if any(byrow[x]['unit_key'] for x in ks))
    withpo = sum(1 for k, ks in pg.items() if any(byrow[x]['unit_key'] for x in ks) or k[1:] in po)
    extra += (f"\n\nAll pages: {len(pg)}; unit from own string {own} ({100*own/len(pg):.1f}%); "
              f"with page overrides {withpo} ({100*withpo/len(pg):.1f}%)")
    extra += page_breakdown(pg, byrow, po)
    report(rows, extra)


CATS = ['housing unit', 'non-housing, building known', 'non-housing, type only', 'facility only',
        'no location: no string or ?', 'no location: string not matched']


def page_category(ks, byrow, in_po, hand):
    """One category per page, first that applies."""
    rs = [byrow[x] for x in ks]
    if in_po or any(r['unit_key'] for r in rs):
        return CATS[0]
    if hand and hand.get('place_key') or any(r['place_key'] for r in rs):
        return CATS[1]
    if hand and hand.get('place_type', '') not in ('', 'housing') or any(r['place_type'] not in ('', 'housing') for r in rs):
        return CATS[2]
    if any(r['facility_key'] for r in rs):
        return CATS[3]
    if hand and hand.get('location_written'):
        return CATS[5]
    if all(norm(r['housing_unit_as_written']) == '' for r in rs):
        return CATS[4]
    return CATS[5]


def page_breakdown(pg, byrow, po):
    """Share of pages by what the location reaches; overall and by prison. Writes page_categories.csv."""
    hand = {}
    p = os.path.join(HERE, 'page_overrides_hand.csv')
    if os.path.exists(p):
        for r in read(p):
            if not r['unit_key'] and (r.get('location_written') or r.get('place_key') or r.get('place_type')):
                hand[(r['package'], int(r['page']))] = r
    by = collections.defaultdict(collections.Counter)
    out = []
    for k, ks in sorted(pg.items()):
        c = page_category(ks, byrow, k[1:] in po, hand.get(k[1:]))
        by[k[0]][c] += 1
        by['ALL'][c] += 1
        out.append(dict(cdcr_code=k[0], package=k[1], page=k[2], category=c,
                        strings=' | '.join(sorted(x[2] for x in ks))))
    with open(os.path.join(OUT, 'page_categories.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, list(out[0])); w.writeheader(); w.writerows(out)
    short = ['housing unit', 'non-housing + building', 'non-housing, type only', 'facility only',
             'none: blank/?', 'none: unmatched']
    lines = ['', '', '## Pages by what the location reaches', '',
             'One category per page, first that applies: housing unit (own string or page override); '
             'non-housing place with a building; non-housing type without a building; facility only; '
             'no structured location (blank or "?" string, or a string nothing matched). '
             'Pages are counted once even when they carry several strings.', '',
             '| prison | pages | ' + ' | '.join(short) + ' |',
             '| :--- | ---: | ' + ' | '.join('---:' for _ in short) + ' |']
    for code in sorted(by, key=lambda c: (c == 'ALL', c)):
        n = sum(by[code].values())
        lines.append(f'| {code} | {n} | ' + ' | '.join(f'{100*by[code][c]/n:.1f}%' for c in CATS) + ' |')
    a = by['ALL']; n = sum(a.values())
    lines += ['', 'All pages: ' + '; '.join(f'{c} {a[c]} ({100*a[c]/n:.1f}%)' for c in CATS)]
    return '\n'.join(lines)


FOUR = {'4A': 'A', '4B': 'B'}  # CCI 4A/4B = Facility A/B: same unit blocks (see cci_four_evidence)


def cci_label(raw):
    """(kind, name, facility, hu, section) for one CCI page string. kind: full / hu / fac / none.
    4A/4B names are mapped to A/B."""
    c = cci_rule(raw)
    s = cci_norm(raw)
    if c:
        name, sec, fac = c
        hu = name[-1]
        if fac in FOUR:
            fac = FOUR[fac]
        if fac:
            return 'full', fac + hu, fac, hu, sec
        return 'hu', hu, '', hu, sec
    m = re.match(r'^\s*(?:CCI\s*/?\s*)?(?:FAC(?:ILITY)?\.?\s*-?\s*)?(ALPHA|BRAVO|CHARLIE|[ABC])\s*-?\s*(\d)\b(?!\s*(?:ST|ND|RD|TH))', s)  # "A-6", "ALPHA 3"
    if m:
        f_ = CCI_FAC.get(m.group(1), m.group(1))
        m2 = re.search(r'\b([A-C])\s*[-.]?\s*SEC|\bSEC(?:TION)?\.?\s*-?\s*([A-C])\b', s[m.end():])
        return 'full', f_ + m.group(2), f_, m.group(2), (m2.group(1) or m2.group(2)) if m2 else ''
    m = re.match(r'^\s*(?:CCI\s*/?\s*)?(?:FAC(?:ILITY)?\.?\s*-?\s*)?([ABC])\s*-\s*(\d)\b', s)  # "A-6", "CCI / A-4"
    if m:
        return 'full', m.group(1) + m.group(2), m.group(1), m.group(2), ''
    m = re.match(r'^\s*(?:CCI\s*/?\s*)?(\d)\b(?!\s*(?:ST|ND|RD|TH))', s)  # bare unit number: "1", "CCI / 5 / B SECTION"
    if m:
        m2 = re.search(r'\b([A-C])\s*[-.]?\s*SEC|\bSEC(?:TION)?\.?\s*-?\s*([A-C])\b', s)
        return 'hu', m.group(1), '', m.group(1), (m2.group(1) or m2.group(2)) if m2 else ''
    m = re.match(r'^\s*(?:CCI\s*/?\s*)?C\s*-?\s*(\d)\b', s)  # "C5", "C-4"
    if m:
        return 'full', 'C' + m.group(1), 'C', m.group(1), ''
    m = re.match(r'^\s*(?:CCI\s*/?\s*)?(?:(?:FAC(?:ILITY)?\.?\s*-?\s*)([ABC]|4A|4B)\b|(ALPHA|BRAVO|CHARLIE)\b)', s)
    sec = ''
    m2 = re.search(r'\b([A-C])\s*[-.]?\s*SEC|\bSEC(?:TION)?\.?\s*-?\s*([A-C])\b', s)
    if m2:
        sec = m2.group(1) or m2.group(2)
    if m:
        f_ = m.group(1) or CCI_FAC[m.group(2)]
        return 'fac', '', FOUR.get(f_, f_), '', sec
    return 'none', '', '', '', sec


FAC_BOX = re.compile(r'^\s*(?:CCI\s*/?\s*)?([ABC])\s*(?:/|\s+(?=[A-C]\s*[-.]?\s*SEC))')  # "B / B-SECTION", "B C Section"


def cci_parts(code, raw, names):
    """What a CCI string pins down by itself: facility, unit number, section, and the crosswalk
    units that fit. "CCI / 1 / SEC C" -> number 1, section C, facility not written -> CCI-A1;CCI-B1;CCI-C1.
    The package pattern picks among possible_units; it never gives a page a unit outside them."""
    out = dict(parsed_facility='', parsed_unit_number='', parsed_section='', possible_units='')
    if code != 'CCI':
        return out
    kind, name, fac, hu, sec = cci_label(raw)
    if kind == 'none' and FAC_BOX.match(cci_norm(raw)):
        # the facility box before " / " (local forms): shown here only. The package pattern doesn't count it as a
        # facility label: a stray "C / A-SECTION" inside an A6 block would break the block (38 pages)
        kind, fac = 'fac', FAC_BOX.match(cci_norm(raw)).group(1)
    out.update(parsed_facility=fac, parsed_unit_number=hu, parsed_section=sec)
    if kind == 'none' and not sec:
        return out
    keys = []
    for f_ in ([fac] if fac else ['A', 'B', 'C']):
        for n_ in ([hu] if hu else [str(i) for i in range(1, 9)]):
            uk, _ = resolve(names, 'CCI', norm(f_ + n_))
            if uk:
                keys.append(uk)
    out['possible_units'] = ';'.join(keys)
    return out


NKSP_ROT = ['A1', 'A2', 'A3', 'A4', 'A5', 'B1', 'B2', 'B3', 'B4', 'B5', 'B6', 'C1', 'C2', 'C3', 'C4', 'C-WEST',
            'D1', 'D2', 'D3', 'D4', 'D5', 'D6', 'DORM-1', 'DORM-2']


def nksp_written(raw):
    """What an NKSP string pins down by itself: (facility letter, unit number, side, kind)."""
    s = nksp_norm(strip_prefix('NKSP', raw.upper()))
    s = re.sub(r'["\']', ' ', s)
    side = ''
    m = (re.search(r'\b([AB])\s*-?\s*(SIDE|SEC|SECTION)\b|(?:/|,|#)\s*([AB])\b(?!\s*\d)', s)
         or re.search(r'^FAC\.?\s*[A-D]\s*-\s*([AB])\s*$()', s)  # "BLD # A", "FAC A- B": the side
         or re.search(r'\b([AB])\s?S\b()|\bWEST\s+([AB])\b', s))  # "BAKER 4 AS", "B S", "West A"
    if m:
        side = next((g for g in m.groups() if g), "")
    if 'WEST' in s:
        return 'C', '', side, 'C-WEST'
    if 'DORM' in s and not re.search(r'\bC\s*DORM|FCD', s):
        return 'M', (re.search(r'DORM\s*(\d)', s) or [None, ''])[1], side, 'DORM'
    t = re.sub(r'\d\s*(ST|ND|RD|TH)\b|TIER\s*\d|\b\d{3,}\b|T\s*I\s*E\s*R\s*\d', ' ', s)
    nums = set(re.findall(r'\d', t))
    fac = ''
    m = (re.match(r'^(?:FAC\.?\s*|F)?([A-D])\b', t.strip()) or re.search(r'FAC\.?\s*([A-D])\b', t)
         or re.match(r'^F([A-D])B', t.strip()))
    if m:
        fac = m.group(1)
    if re.match(r'^BAKER\b', t.strip()):  # "BAKER 4" (phonetic B)
        fac = 'B'
    return fac, (next(iter(nums)) if len(nums) == 1 else ''), side, ''


def nksp_page_overrides(rows, hide=frozenset(), blind=False):
    """NKSP page order. Every weekly run goes A1-A5, B1-B6, C1-C4, C-West, D1-D6, Dorm 1, Dorm 2, then
    INF/CTC, mostly one 2031 page per A/B side. A page with no unit of its own (or hidden, for the hold-out
    test) takes the one rotation unit between its nearest placed neighbours in the run whose sides that week
    aren't already filled and that fits what the page writes (facility, number, West, Dorm, side)."""
    row_of = {(r['cdcr_code'], r['form'], r['housing_unit_as_written']): r for r in rows}
    idx = {'NKSP-' + u: i for i, u in enumerate(NKSP_ROT)}
    info = collections.defaultdict(lambda: {'keys': set(), 'dates': set()})
    for r in read_readings():
        if r['cdcr_code'] == 'NKSP':
            d = info[(r['package'], int(r['page']))]
            d['keys'].add((r['cdcr_code'], r['form'], r['housing_unit_as_written']))
            if r['date']:
                d['dates'].add(r['date'])
    fixed = {}
    for fn in ('page_overrides_hand.csv',):
        p = os.path.join(HERE, fn)
        if os.path.exists(p):
            for r in read(p):
                if r['cdcr_code'] == 'NKSP' and r['unit_key'] not in ('', '?'):
                    fixed[(r['package'], int(r['page']))] = (r['unit_key'], r.get('section', ''))
    out, files = [], collections.defaultdict(list)
    for (f, p), d in info.items():
        files[f].append(p)
    for f, ps in files.items():
        ps.sort()
        recs = []
        for p in ps:
            d = info[(f, p)]
            us = {(row_of[k]['unit_key'], row_of[k]['section']) for k in d['keys'] if row_of[k]['unit_key']}
            if len({x[0] for x in us}) == 1 and len(us) > 1:
                us = {(next(iter(us))[0], '')}
            hc = any(row_of[k]['place_type'] == 'health care' for k in d['keys'])
            u, sec = (fixed[(f, p)] if (f, p) in fixed else next(iter(us)) if len(us) == 1 else ('', ''))
            if (f, p) in hide:
                u, sec = '', ''
            recs.append(dict(page=p, u=u, sec=sec, hc=hc, raw='' if (f, p) in hide and blind else ' ; '.join(sorted(k[2] for k in d['keys'])),
                             own=bool(us) and (f, p) not in hide, dates=sorted(d['dates']),
                             wk=any(k[1] == 'cdcr_2031' for k in d['keys'])))
        present = {x['u'] for x in recs if x['u'] and x['wk']}  # units with sheets in this package (no B6 May-Aug)
        runs, cur = [], []
        day = lambda x: datetime.date.fromisoformat(x['dates'][-1])  # week end: partial first weeks start late
        for x in recs:
            if cur and x['dates'] and cur[0]['dates'] and (day(x) - day(cur[0])).days >= 5:
                runs.append(cur); cur = []  # a new week (0824's first week has no INF/CTC page to close it)
            cur.append(x)
            if x['hc']:
                runs.append(cur); cur = []
        runs.append(cur)
        for run in runs:
            for _ in range(2):
                for i, x in enumerate(run):
                    if x['u'] or x['hc'] or not x['dates'] or not x['wk']:
                        continue
                    prv = next((y for y in reversed(run[:i]) if y['u'] in idx and y['wk']), None)
                    nxt = next((y for y in run[i + 1:] if y['u'] in idx and y['wk']), None)
                    lo = idx[prv['u']] if prv else 0
                    hi = idx[nxt['u']] if nxt else len(NKSP_ROT) - 1
                    if hi < lo:
                        continue
                    fac, num, side, kind = nksp_written(x['raw'])
                    if not side and x['raw'] and not hide:
                        side = next((row_of[k]['section'] for k in info[(f, x['page'])]['keys'] if row_of[k]['section'] in ('A', 'B')), '')
                    have = collections.defaultdict(list)
                    for y in run:
                        if y['u'] and y is not x and y['wk']:
                            have[y['u']].append(y['sec'])
                    cands = []
                    for u in NKSP_ROT[lo:hi + 1]:
                        uk = 'NKSP-' + u
                        if uk not in present or len(have[uk]) >= 2 or (side and side in have[uk]):
                            continue
                        if kind == 'C-WEST' and u != 'C-WEST' or kind == 'DORM' and not u.startswith('DORM'):
                            continue
                        if fac and fac != ('M' if u.startswith('DORM') else u[0]):
                            continue
                        if num and not u.endswith(num):
                            continue
                        cands.append(u)
                    empty = [u for u in cands if not have['NKSP-' + u]]
                    if len(cands) > 1 and len(empty) == 1 and (fac or num or kind):
                        cands = empty  # the one unit with no sheet at all that week
                    if len(cands) != 1:
                        x['cands'] = cands
                        continue
                    u = cands[0]; uk = 'NKSP-' + u
                    sec = side
                    if not sec and len(have[uk]) == 1 and have[uk][0] in ('A', 'B'):
                        sec = 'B' if have[uk][0] == 'A' else 'A'
                    x['u'], x['sec'] = uk, sec
                    nb = lambda y: f"p{y['page']} {y['u'][5:]}{(' ' + y['sec']) if y['sec'] else ''}" if y else 'run edge'
                    ev = (f"between {nb(prv)} and {nb(nxt)} in the week of {x['dates'][0]}; the only rotation slot open there"
                          + (f"; page writes {', '.join(w for w in (fac and 'facility ' + fac, num and 'number ' + num, side and 'side ' + side, kind) if w)}" if fac or num or side or kind else '; page names no unit')
                          + (f"; side {sec}: the unit's other page this week is side {have[uk][0]}" if sec and not side else ''))
                    out.append(dict(package=f, page=x['page'], cdcr_code='NKSP', housing_unit_as_written=x['raw'],
                                    unit_key=uk, unit_name=u, section=sec, status='candidate', rule='NKSP weekly rotation',
                                    block='', evidence=ev, fits_string='yes' if (fac or num or kind) else ''))
            # consecutive pages that name no unit, as many as the empty units they could be, in rotation order
            # (0524 pp232-233 "FAC. M DORM", "Fac M Dorm" with no Dorm 1 or 2 sheet that week)
            i = 0
            while i < len(run):
                x = run[i]
                if x['u'] or 'cands' not in x:
                    i += 1; continue
                j = i
                while j + 1 < len(run) and not run[j + 1]['u'] and run[j + 1].get('cands') == x['cands']:
                    j += 1
                grp, cs = run[i:j + 1], list(x['cands'])
                have = {y['u'] for y in run if y['u'] and y['wk']}
                if len(cs) == len(grp) > 1 and not any('NKSP-' + u in have for u in cs):
                    for y, u in zip(grp, cs):
                        y['u'] = 'NKSP-' + u; del y['cands']
                        out.append(dict(package=f, page=y['page'], cdcr_code='NKSP', housing_unit_as_written=y['raw'],
                                        unit_key=y['u'], unit_name=u, section='', status='candidate', rule='NKSP weekly rotation',
                                        block='', evidence=f"pp{grp[0]['page']}-{grp[-1]['page']} name no unit number; {len(grp)} pages for the {len(grp)} empty slots ({', '.join(cs)}) in the week of {y['dates'][0]}, taken in rotation order",
                                        fits_string='yes'))
                i = j + 1
            for x in run:
                if not x['u'] and not x['hc'] and x['dates'] and 'cands' in x:
                    out.append(dict(package=f, page=x['page'], cdcr_code='NKSP', housing_unit_as_written=x['raw'],
                                    unit_key='', unit_name='', section='', status='open', rule='NKSP weekly rotation',
                                    block='', evidence='open slots: ' + (', '.join(x['cands']) or 'none'), fits_string=''))
    return out


def cci_page_overrides(rows, pages, names):
    """CCI candidate page rows from the package pattern.

    A package is a sequence of unit blocks. A block is a run of weekly 2031 sheets (one series per
    section, each running through the month's weeks) and/or the daily local sheets that follow
    (dates run through the month, sections A/B/C per date). Series break where the dates restart.
    Consecutive series join a block while their written labels agree. Pages that write no unit,
    or no facility, take the block's unit when every labelled page in the block agrees and the
    page writes nothing against it. Fallback: both nearest labelled neighbours agree."""
    row_of = {(r['cdcr_code'], r['form'], r['housing_unit_as_written']): r for r in rows}
    info = collections.defaultdict(lambda: {'keys': set(), 'dates': set()})
    for r in read_readings():
        if r['cdcr_code'] != 'CCI':
            continue
        d = info[(r['package'], int(r['page']))]
        d['keys'].add((r['cdcr_code'], r['form'], r['housing_unit_as_written']))
        if r['date']:
            d['dates'].add(r['date'])
    pkgs = collections.defaultdict(list)
    for (f, p), d in info.items():
        if len(d['keys']) != 1:
            continue
        k = next(iter(d['keys'])); raw = k[2]
        r = row_of[k]
        lab = cci_label(raw)
        if r['unit_key'] and lab[0] != 'full':
            u = r['unit_key'][4:]
            lab = ('full', u, u[0], u[-1], lab[4])
        ds = sorted(d['dates'])
        weekly = k[1] in ('cdcr_2031', 'cdcr2031_0419') and len(ds) > 1
        pkgs[f].append(dict(page=p, raw=raw, key=k, lab=lab, start=ds[0] if ds else '',
                            fam='weekly' if weekly else 'daily'))
    out, four = [], collections.Counter()
    for f, pl in pkgs.items():
        pl.sort(key=lambda x: x['page'])
        # series: break on family change, page gap > 3, or a date restart that the next page confirms
        series, cur = [], []
        for i, x in enumerate(pl):
            if cur:
                prev = cur[-1]
                last = max((y['start'] for y in cur if y['start']), default='')
                nxt = pl[i + 1]['start'] if i + 1 < len(pl) else ''
                restart = x['start'] and last and x['start'] < last and (not nxt or nxt < last)
                if x['fam'] != prev['fam'] or x['page'] - prev['page'] > 3 or restart:
                    series.append(cur); cur = []
            cur.append(x)
        if cur:
            series.append(cur)

        def labels(group):
            full = collections.Counter(x['lab'][1] for x in group if x['lab'][0] == 'full')
            hus = {x['lab'][3] for x in group if x['lab'][0] == 'hu'}
            facs = {x['lab'][2] for x in group if x['lab'][0] == 'fac'}
            return full, hus, facs

        def agree(full, hus, facs, share=0.8):
            """The block's unit: at least `share` of the pages that write a unit write this one, and
            no page writes another unit number or facility alone."""
            if not full:
                return None
            u, n = full.most_common(1)[0]
            if n < share * sum(full.values()) or hus - {u[-1]} or facs - {u[0]}:
                return None
            return u

        def consistent(group):
            full, hus, facs = labels(group)
            if full:
                return agree(full, hus, facs) is not None
            return len(hus) <= 1 and len(facs) <= 1

        def fits(group, u):
            full, hus, facs = labels(group)
            return not full and hus <= {u[-1]} and facs <= {u[0]}

        def joins(block, s_):
            bu, su = agree(*labels(block)), agree(*labels(s_))
            if bu and su:
                return bu == su
            if bu:
                return fits(s_, bu)
            if su:
                return fits(block, su)
            return consistent(block + s_)

        # blocks: join consecutive series while the joined labels still agree on one unit
        blocks = []
        for s_ in series:
            if blocks and joins(blocks[-1], s_) and abs(s_[0]['page'] - blocks[-1][-1]['page']) <= 3:
                blocks[-1] = blocks[-1] + s_
                continue
            blocks.append(list(s_))
        # blocks with no page writing facility + unit together
        bu = [agree(*labels(b_)) for b_ in blocks]
        how = ['' for _ in blocks]
        for i, b_ in enumerate(blocks):
            full, hus, facs = labels(b_)
            if bu[i] or full or len(hus) != 1:
                continue
            h = next(iter(hus))
            if len(facs) == 1:  # "B A Section" and "2 A-Section" in one block -> B2
                u_ = next(iter(facs)) + h
                rl = 'facility and unit number written on different pages of the block'
            elif not facs:  # bare number: the facility of the blocks on both sides
                def bfac(j):
                    if bu[j]:
                        return bu[j]
                    fc = collections.Counter(k[0] for k, v in labels(blocks[j])[0].items() for _ in range(v))
                    if fc:
                        l_, n_ = fc.most_common(1)[0]
                        if n_ >= 0.8 * sum(fc.values()):
                            return 'facility ' + l_
                    return None
                prv = next((bfac(j) for j in range(i - 1, -1, -1) if bfac(j)), None)
                nxt_ = next((bfac(j) for j in range(i + 1, len(blocks)) if bfac(j)), None)
                fp, fn = (prv or '')[-2:-1] if prv and not prv.startswith('facility') else (prv or '')[-1:], \
                         (nxt_ or '')[-2:-1] if nxt_ and not nxt_.startswith('facility') else (nxt_ or '')[-1:]
                if not (fp and fp == fn):
                    continue
                u_ = fp + h
                rl = f'unit number in the block; facility from the blocks on both sides ({prv}, {nxt_})'
            else:
                continue
            if resolve(names, 'CCI', norm(u_))[0]:
                bu[i], how[i] = u_, rl
        for bi, bl in enumerate(blocks):
            u = bu[bi]
            raws = [x['raw'] for x in bl]
            # 4A/4B evidence: a block that writes 4A/4B and also A/B for the same unit
            w4 = {re.match(r'^(?:CCI\s*/?\s*)?(4A|4B)', r_.upper().strip()).group(1) for r_ in raws
                  if re.match(r'^(?:CCI\s*/?\s*)?(4A|4B)', r_.upper().strip())}
            if u and w4:
                plain = sum(1 for x in bl if x['lab'][0] == 'full' and not re.match(r'^(?:CCI\s*/?\s*)?4[AB]', x['raw'].upper().strip()))
                for w in w4:
                    four[(w, u[0], 'with A/B-written pages' if plain else 'only 4A/4B-written')] += 1
            if not u:
                continue
            fullc = labels(bl)[0]
            nlab = fullc[u]
            others = ', '.join(f'{k} x{v}' for k, v in fullc.items() if k != u)
            for x in bl:
                kind, name, fac, hu, sec = x['lab']
                if kind == 'full' and name == u and row_of[x['key']]['unit_key']:
                    continue
                if kind == 'full' and name != u:
                    continue
                if row_of[x['key']]['place_type'] not in ('', 'housing'):
                    continue  # the page names a non-housing place (e.g. "B / VOC / PIA"): not the block's unit
                # the page must not write a number or facility letter against the block's unit
                s = x['raw'].upper()
                if any(d_ != u[-1] for d_ in re.findall(r'\d', re.sub(r'\b4[AB]\b', '', s))):
                    continue
                lead = re.match(r'^\s*(?:CCI\s*/?\s*)?([A-D])\s*(?:/|$|\s+[A-Z]-?SEC)', s)
                if lead and lead.group(1) not in (u[0], sec):
                    continue
                uk, _ = resolve(names, 'CCI', norm(u))
                out.append(dict(package=f, page=x['page'], cdcr_code='CCI',
                                housing_unit_as_written=x['raw'], unit_key=uk, unit_name=u,
                                section=sec or row_of[x['key']]['section'], status='candidate',
                                rule='4A/4B = A/B' if kind == 'full' else (how[bi] or 'unit from the package pattern'),
                                block=f"pp{bl[0]['page']}-{bl[-1]['page']}",
                                evidence=f"{nlab} of {len(bl)} pages in the block write {u}" +
                                         (f'; other pages write {others}' if others else '') +
                                         (' (4A/4B read as A/B)' if any(re.match(r'^(?:CCI\s*/?\s*)?4[AB]', y['raw'].upper().strip()) for y in bl) else '')))
    # second pass over pages still unplaced (candidates):
    #  sandwich: the nearest placed pages on both sides (within 10 pages) are the same unit and the page
    #            writes nothing against it (no other digit, facility letter, or leading letter);
    #  sequence: a bare unit number ("H.U8", "CCI 2") takes the facility of a neighbour that is the same
    #            number or one lower before it, or the same number or one higher after it.
    got = {(r['package'], r['page']): r['unit_name'] for r in out}
    for f, pl in pkgs.items():
        placed = {}
        for x in pl:
            if x['lab'][0] == 'full' and row_of[x['key']]['unit_key']:
                placed[x['page']] = x['lab'][1]
            elif (f, x['page']) in got:
                placed[x['page']] = got[(f, x['page'])]

        def sides(p_):
            pages_ = sorted(placed)
            bef = [q for q in pages_ if p_ - 10 <= q < p_][-1:]
            aft = [q for q in pages_ if p_ < q <= p_ + 10][:1]
            return (bef[0] if bef else None), (aft[0] if aft else None)

        todo_ = [x for x in pl if x['page'] not in placed and not row_of[x['key']]['unit_key'] and x['lab'][0] != 'full']
        new_ = []
        for step in ('sandwich', 'sequence'):
            for x in todo_:
                p_ = x['page']
                if p_ in placed:
                    continue
                kind, name, fac, hu, sec = x['lab']
                s_ = x['raw'].upper()
                if row_of[x['key']]['place_type'] not in ('', 'housing'):
                    continue  # non-housing place written on the page
                if re.match(r'^\s*(?:CCI\s*[-/]?\s*)?(?:FAC(?:ILITY)?\.?\s*)?(?:4\s*)?D', s_):
                    continue  # "D" facility pages: held for the image check (B/D)
                four_m = re.match(r'^\s*(?:CCI\s*/?\s*)?(?:4|IV)\s*-?\s*([AB])\b', s_)
                digits = set(re.findall(r'\d', re.sub(r'\b4\s*-?\s*[AB]\b|\bIV\b', '', s_)))
                lead = re.match(r'^\s*(?:CCI\s*/?\s*)?([A-Z])\s*(?:/|$|\s+[A-Z]-?SEC|\s+SEC)', s_)
                b_, a_ = sides(p_)
                pu, nu = (placed[b_] if b_ else None), (placed[a_] if a_ else None)

                def ok(u):
                    return (digits <= {u[-1]} and (not fac or fac == u[0]) and (not four_m or four_m.group(1) == u[0])
                            and (not lead or lead.group(1) in (u[0], sec)))
                u_, rl = None, ''
                if step == 'sandwich' and pu and pu == nu and ok(pu):
                    u_, rl = pu, f'same unit on both sides (p{b_}, p{a_})'
                if step == 'sequence' and kind == 'hu' and digits == {hu} and not (pu and pu == nu):
                    h = int(hu)
                    fp = pu[0] if pu and int(pu[-1]) in (h - 1, h) else None
                    fn = nu[0] if nu and int(nu[-1]) in (h, h + 1) else None
                    near = {u[0] for q, u in placed.items() if abs(q - p_) <= 10 and u[-1] == hu}
                    if (fp or fn) and not (fp and fn and fp != fn) and near <= {fp or fn} and ok((fp or fn) + hu):
                        u_ = (fp or fn) + hu
                        rl = f'unit number {hu} in sequence with ' + ', '.join(
                            ([f'p{b_} {pu}'] if fp else []) + ([f'p{a_} {nu}'] if fn else []))
                if not u_:
                    continue
                uk, _ = resolve(names, 'CCI', norm(u_))
                if not uk:
                    continue
                placed[p_] = u_
                new_.append(dict(package=f, page=p_, cdcr_code='CCI', housing_unit_as_written=x['raw'],
                                 unit_key=uk, unit_name=u_, section=sec or row_of[x['key']]['section'],
                                 status='candidate', rule='neighbouring pages: ' + step, block='', evidence=rl))
        out.extend(new_)
    # cover sheets (cci_cover_sheets.csv): CDCR's typed "Facility X / Housing Unit n / Inside temperature
    # Records" page before each unit's records. Used only in clean sections (the cover's unit is >= 80% of the pages
    # there that link by their own string, at least 3), only for pages with no own-string unit, and only when the
    # page writes nothing against it. What a page writes beats where it is filed: units with no cover
    # that month get filed under another unit's cover (0624 B8 RHU under B5, 0924 B7 under B2).
    cp = os.path.join(HERE, 'cci_cover_sheets.csv')
    if os.path.exists(cp):
        cov = collections.defaultdict(list)
        for r in read(cp):
            cov[r['package']].append((int(r['page']), r['unit_key']))
        for v in cov.values():
            v.sort()

        def cover_of(f, p):
            c = [x for x in cov.get(f, []) if x[0] < p]
            return c[-1] if c else (None, '')
        ownc = collections.defaultdict(collections.Counter)
        for (f, p), d in info.items():
            us = {row_of[k]['unit_key'] for k in d['keys'] if row_of[k]['unit_key']}
            cpg, cu = cover_of(f, p)
            if cu and len(us) == 1:
                ownc[(f, cpg)][us.pop()] += 1
        byk = {(r['package'], r['page']): r for r in out}
        nc = collections.Counter()
        for (f, p), d in sorted(info.items()):
            cpg, cu = cover_of(f, p)
            c = ownc[(f, cpg)]
            if not cu or sum(c.values()) < 3 or c[cu] / sum(c.values()) < 0.8:
                continue
            ks = d['keys']
            if any(row_of[k]['unit_key'] for k in ks) or any(row_of[k]['place_type'] not in ('', 'housing') for k in ks):
                continue
            u = cu[4:]
            against = False
            for k in ks:
                kind, name, fac, hu, sec = cci_label(k[2])
                pu_ = row_of[k].get('possible_units', '')
                if (hu and hu != u[-1]) or (fac and fac != u[0]) or (pu_ and cu not in pu_.split(';')) \
                        or re.search(r'RHU|\bHUB\b|#\s*\d', k[2].upper()) and not re.search(r'#\s*' + u[-1] + r'\b', k[2]):
                    against = True
            if against:
                nc['writes against the cover'] += 1
                continue
            sec = next((row_of[k]['section'] for k in ks if row_of[k]['section']), '')
            ev = f'cover sheet p{cpg}: Facility {u[0]} / Housing Unit {u[1:]}'
            old = byk.get((f, p))
            if old and old['unit_key'] == cu:
                old['evidence'] += f'; {ev} agrees'
                nc['page order agrees'] += 1
            elif old:  # covers confirm or fill, never replace: units with no cover that month are filed under another's
                old['evidence'] += f'; {ev} (differs)'
                nc['differs from page order (kept)'] += 1
            else:
                r_ = dict(package=f, page=p, cdcr_code='CCI', housing_unit_as_written=' | '.join(sorted(k[2] for k in ks)),
                          unit_key=cu, unit_name=u, section=sec, status='candidate', rule='cover sheet', block='', evidence=ev)
                out.append(r_); byk[(f, p)] = r_
                nc['new placement'] += 1
        print('cover sheets:', dict(nc))
    # does the unit fit what the page's own string pins down (lookup possible_units)? "no" mostly means a
    # section letter written in the facility box ("B / A-1-B Section" in an A1 block)
    for r in out:
        pu = next((x.get('possible_units', '') for x in rows if x['cdcr_code'] == 'CCI'
                   and x['housing_unit_as_written'] == r['housing_unit_as_written']), '')
        r['fits_string'] = '' if not pu else ('yes' if r['unit_key'] in pu.split(';') else 'no')
    with open(os.path.join(OUT, 'page_overrides.csv'), 'w', newline='', encoding='utf-8') as fh:
        cols = ['package', 'page', 'cdcr_code', 'housing_unit_as_written', 'unit_key', 'unit_name',
                'section', 'status', 'rule', 'block', 'evidence', 'fits_string']
        w = csv.DictWriter(fh, cols); w.writeheader(); w.writerows(out)
        nk = nksp_page_overrides(rows)
        w.writerows(nk)
    with open(os.path.join(OUT, 'cci_four_evidence.txt'), 'w') as fh:
        for k, v in sorted(four.items()):
            fh.write(f'{v}\t{k}\n')
    tot = sum(1 for d in info.values())
    own = sum(1 for d in info.values() if any(row_of[k]['unit_key'] for k in d['keys']))
    linked = {(r['package'], r['page']) for r in out if r['unit_key']}
    hp = os.path.join(HERE, 'page_overrides_hand.csv')  # hand rows
    hand = {(r['package'], int(r['page'])) for r in read(hp)
            if r['cdcr_code'] == 'CCI' and r['unit_key']} if os.path.exists(hp) else set()
    hand -= linked
    nkl = sum(1 for r in nk if r['unit_key'])
    return (f"NKSP page rotation: {nkl} placed, {len(nk) - nkl} open. "
            f"CCI pages: {tot}; unit from own string {own} ({100*own/tot:.0f}%); "
            f"page overrides {len(out)} rows, {len(linked)} reach a unit; hand rows {len(hand)}; "
            f"with overrides {own+len(linked)+len(hand)} ({100*(own+len(linked)+len(hand))/tot:.1f}%)")


def report(rows, extra=''):
    by = collections.defaultdict(collections.Counter)
    for r in rows:
        c = by[r['cdcr_code']]; t = by['ALL']
        for x in (c, t):
            x['pages'] += r['pages']; x['readings'] += r['readings']; x['strings'] += 1
            if r['unit_key']:
                x['unit_pages'] += r['pages']; x['unit_readings'] += r['readings']
                x[r['link_source'] + '_pages'] += r['pages']
            if r['place_key'] and ';' not in r['place_key']:
                x['place_pages'] += r['pages']
            if r['place_type'] and r['place_type'] != 'housing':
                x['nonhousing_pages'] += r['pages']
            if r['level_written']:
                x['level_pages'] += r['pages']
    pct = lambda a, b: f"{100 * a / b:.0f}%" if b else ''
    out = ['# Readings lookup: share linked', '',
           'Pages counted per (string); a page whose string links counts once.', '',
           '| prison | strings | pages | unit | place | exact | grammar | override | non-housing typed | level written | readings to unit |',
           '| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for code in sorted(by, key=lambda k: (k == 'ALL', k)):
        c = by[code]
        out.append(f"| {code} | {c['strings']} | {c['pages']} | {pct(c['unit_pages'], c['pages'])} | "
                   f"{pct(c['place_pages'], c['pages'])} | {pct(c['exact_pages'], c['pages'])} | "
                   f"{pct(c['grammar_pages'], c['pages'])} | {pct(c['override_pages'], c['pages'])} | {pct(c['nonhousing_pages'], c['pages'])} | "
                   f"{pct(c['level_pages'], c['pages'])} | {pct(c['unit_readings'], c['readings'])} |")
    if extra:
        out += ['', extra]
    with open(os.path.join(OUT, 'lookup_report.md'), 'w') as f:
        f.write('\n'.join(out) + '\n')
    print('\n'.join(out))


if __name__ == '__main__':
    main()
