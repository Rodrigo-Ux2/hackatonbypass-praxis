"""Features at the close of the origin and later labels; never centered windows."""
from datetime import timedelta

import pandas as pd

from inventory.data import KEYS

WINDOWS = (7, 14, 30, 60, 90)
CATEGORICAL = ['sku', 'warehouse_id', 'historical_abc_class']
FEATURES = [*CATEGORICAL, 'origin_inventory', 'history_days', 'origin_month', 'origin_day',
    'origin_week_day', 'target_month', 'period_days', 'horizon', 'trend_7_30', 'trend_30_90',
    *[f'{field}_{n}d' for n in WINDOWS for field in ('demand', 'outflows', 'inputs', 'sales')]]
VERSION = 'inventario-global-directo-v1'


def periods(cutoff, months):
    """First period: tomorrow until the end of the month; afterwards, full calendar months."""
    start = pd.Timestamp(cutoff).normalize() + timedelta(days=1)
    result = []
    for h in range(1, months + 1):
        end = start + pd.offsets.MonthEnd(0)
        result.append((h, start, end))
        start = end + timedelta(days=1)
    return result


def at_cutoff(daily, cutoff):
    cutoff = pd.Timestamp(cutoff)
    past = daily.loc[daily.date <= cutoff]
    today = past.loc[past.date == cutoff, [*KEYS, 'final_stock']].copy()
    if today.empty:
        raise ValueError('No hay inventario exactamente en la fecha de corte')
    today = today.rename(columns={'final_stock': 'origin_inventory'}).set_index(KEYS)
    starts = past.groupby(KEYS).date.min()
    today['history_days'] = (cutoff - starts).dt.days + 1
    for n in WINDOWS:
        window = past.loc[past.date > cutoff - timedelta(days=n)]
        sums = window.groupby(KEYS)[['demand', 'outflows', 'inputs', 'sales_cop']].sum()
        for field in ('demand', 'outflows', 'inputs', 'sales'):
            today[f'{field}_{n}d'] = sums['sales_cop' if field == 'sales' else field].reindex(today.index).fillna(0)
    today['trend_7_30'] = today.demand_7d / 7 - today.demand_30d / 30
    today['trend_30_90'] = today.demand_30d / 30 - today.demand_90d / 90
    # ABC of monetary sales of the last 90 days at the origin. It does not read products.clase_abc.
    sales = today.groupby(level='sku').sales_90d.sum().sort_values(ascending=False, kind='stable')
    previous_ratio = (sales.cumsum() - sales) / sales.sum() if sales.sum() else sales * 0 + 1
    abc = previous_ratio.map(lambda p: 'A' if p < .8 else 'B' if p < .95 else 'C')
    today = today.reset_index()
    today['historical_abc_class'] = today.sku.map(abc)
    today['origin_month'], today['origin_day'], today['origin_week_day'] = cutoff.month, cutoff.day, cutoff.dayofweek
    today['origin'] = cutoff
    return today


def origin_rows(daily, cutoff, months, *, labels=False):
    base = at_cutoff(daily, cutoff)
    rows = []
    for h, start, end in periods(cutoff, months):
        if labels and end > daily.date.max():
            continue  # Never train with a month whose label is incomplete.
        frame = base.copy()
        frame['start'], frame['end'], frame['horizon'] = start, end, h
        frame['period_days'], frame['target_month'] = (end - start).days + 1, start.month
        if labels:
            future = daily.loc[daily.date.between(start, end)].groupby(KEYS).demand.sum()
            frame = frame.join(future.rename('real'), on=KEYS)
            if frame.real.isna().any():
                raise ValueError('Etiqueta sin cobertura de datos')
            frame['daily_target'] = frame.real / frame.period_days
        rows.append(frame)
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def dataset(daily, months, min_history=90):
    start = daily.date.min() + timedelta(days=min_history - 1)
    end = daily.date.max() - pd.offsets.MonthEnd(1)
    origins = sorted(set(pd.date_range(start, end, freq='7D')) |
                       set(pd.date_range(start, end, freq='ME')))
    parts = [origin_rows(daily, origin, months, labels=True) for origin in origins]
    parts = [p.loc[p.history_days >= min_history] for p in parts if not p.empty]
    if not parts:
        raise ValueError('Historia insuficiente: se necesitan 90 días de features y meses completos de etiquetas')
    return pd.concat(parts, ignore_index=True)
