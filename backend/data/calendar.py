"""Business days in Colombia for policy deadlines (Monday to Friday without national holidays).

Holidays are computed with Law 51 of 1983 (moved to Monday) and the Easter date; regional
holidays and compensatory days that the company may define are not included.
"""
from datetime import date, timedelta
from functools import cache

FIXED = ((1, 1), (5, 1), (7, 20), (8, 7), (12, 8), (12, 25))
TRANSFERABLE = ((1, 6), (3, 19), (6, 29), (8, 15), (10, 12), (11, 1), (11, 11))
# Days since Easter: Holy Thursday and Good Friday, and the Mondays of Ascension, Corpus Christi and Sacred Heart.
SINCE_EASTER = (-3, -2, 43, 64, 71)


def easter(year: int) -> date:
    """Easter Sunday of the Gregorian calendar (Meeus/Jones/Butcher algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return date(year, month, day)


def _next_monday(d: date) -> date:
    return d + timedelta(days=(7 - d.weekday()) % 7)


@cache
def holidays(year: int) -> frozenset[date]:
    p = easter(year)
    return frozenset([*(date(year, m, d) for m, d in FIXED),
                      *(_next_monday(date(year, m, d)) for m, d in TRANSFERABLE),
                      *(p + timedelta(days=n) for n in SINCE_EASTER)])


def business_is(d: date) -> bool:
    return d.weekday() < 5 and d not in holidays(d.year)


def sum_business_days(since: date, days: int) -> date:
    """Date on which a term of `days` business days expires, counted from the day after `since`."""
    current, counted = since, 0
    while counted < days:
        current += timedelta(days=1)
        counted += business_is(current)
    return current


def business_days_between(since: date, until: date) -> int:
    """Business days d with since < d <= until; zero if `until` is not later."""
    return sum(business_is(since + timedelta(days=n)) for n in range(1, (until - since).days + 1))
