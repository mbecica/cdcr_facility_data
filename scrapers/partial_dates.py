"""Partial ISO dates (YYYY, YYYY-MM, YYYY-MM-DD) as the first and last day they can mean.

bounds('2023')       -> (date(2023, 1, 1), date(2023, 12, 31))
bounds('2023-10')    -> (date(2023, 10, 1), date(2023, 10, 31))
bounds('2023-10-07') -> (date(2023, 10, 7), date(2023, 10, 7))
Raises ValueError for anything else, including impossible dates such as 2024-13 or 2024-02-30.
"""
import calendar
import datetime
import re

_PAT = re.compile(r'(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?')


def bounds(s):
    m = _PAT.fullmatch(s or '')
    if not m:
        raise ValueError(f'not a partial ISO date: {s!r}')
    y, mo, d = (int(g) if g else None for g in m.groups())
    if d is not None:
        day = datetime.date(y, mo, d)
        return day, day
    if mo is not None:
        return datetime.date(y, mo, 1), datetime.date(y, mo, calendar.monthrange(y, mo)[1])
    return datetime.date(y, 1, 1), datetime.date(y, 12, 31)
