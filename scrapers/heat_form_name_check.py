#!/usr/bin/env python3
"""Fail if a published heat-form table names a person (Dec 11 2026, after a doctor's name in a free-text
diagnosis and an e-signer's name in a page note reached raw tables). Names come from the names the readers
copied (notes/heat_forms/name_titles.csv, as_read column; gitignored, so a clone skips the check); titles and
ordinary words are not names.
  python3 scrapers/heat_form_name_check.py [OUT]  exit 1 and list every hit; OUT = the heat_plan_2024 folder
                                                  to check (default data/heat/heat_plan_2024)"""
import csv, re, sys
from pathlib import Path
REPO = Path(__file__).resolve().parent.parent
NAMES = REPO / 'notes/heat_forms/name_titles.csv'
NOT_NAMES = {'AGPA', 'Corcoran', 'Commander', 'Correctional', 'Heat', 'LVN', 'Lieutenant', 'MHMD', 'Medical', 'NSG', 'ON-CALL',
             'Officer', 'PCP', 'Prison', 'Psychiatrist', 'SGT', 'SRN', 'SRNII', 'Sergeant', 'Sgt', 'State', 'The',
             'This', 'Watch', 'WARDEN'}
PREFIXES = ('LVN', 'RN')  # titles the readers glued to a name (LVN + surname as one word)


def tables(out):
    return [p for p in [out / 'activations.csv'] if p.exists()] + [p for d in ('medical', 'activation_reports') for p in sorted((out / d).glob('*/*.csv'))]  # a layer built alone into a fresh OUT has only its own tables


def tokens():
    out = set()
    for r in csv.DictReader(open(NAMES)):
        if r['published'] != r['as_read']:
            for t in re.findall(r"[A-Za-z][A-Za-z'\-]{2,}", r['as_read']):
                for pre in PREFIXES:
                    if t.startswith(pre) and len(t) > len(pre) and t[len(pre)].isupper() and t[len(pre) + 1:2 + len(pre)].islower():
                        t = t[len(pre):]
                if t[0].isupper(): out.add(t)
    stop = {x.upper() for x in NOT_NAMES}
    return {t for t in out if t.upper() not in stop}


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / 'data/heat/heat_plan_2024'
    if not NAMES.exists():  # the name list stays out of git (it is made of names): a clone skips the check
        print(f'name check skipped: {NAMES.relative_to(REPO)} not here'); return
    pat = re.compile(r'\b(' + '|'.join(sorted(map(re.escape, tokens()), key=len, reverse=True)) + r')\b', re.I)
    hits = []
    ts = tables(out)
    for t in ts:
        for i, line in enumerate(open(t), 1):
            for m in pat.finditer(line):
                hits.append(f'{t}:{i}: {m[0]!r} in {line.strip()[:160]}')
    print('\n'.join(hits) or f'no names in {len(ts)} heat-form tables')
    sys.exit(1 if hits else 0)


if __name__ == '__main__':
    main()
