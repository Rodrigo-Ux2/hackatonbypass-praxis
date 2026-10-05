from datetime import date

from data.customers import CachedSource

DAY, OTHER, THIRD = date(2026, 9, 30), date(2026, 9, 29), date(2026, 9, 28)


def test_reuses_the_cutoff_until_refresh_and_keeps_only_the_latest(monkeypatch):
    reads = []
    source = CachedSource(lambda cutoff: reads.append(cutoff) or object())
    first = source(DAY)
    assert source(DAY) is first and reads == [DAY]
    source.refresh()
    assert source(DAY) is not first and reads == [DAY, DAY]
    source(OTHER); source(DAY); source(THIRD)  # OTHER is the least recent: it comes from the cache
    source(DAY)
    source(OTHER)
    assert reads == [DAY, DAY, OTHER, THIRD, OTHER]


def test_expires_after_its_validity(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr('data.customers.time.monotonic', lambda: clock[0])
    reads = []
    source = CachedSource(lambda cutoff: reads.append(cutoff) or object())
    source(DAY)
    clock[0] = CachedSource.VALIDITY_S - 1
    source(DAY)
    clock[0] = CachedSource.VALIDITY_S * 2 + 1
    source(DAY)
    assert reads == [DAY, DAY]
