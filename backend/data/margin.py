"""Margin control without a model: rules of OPE-POL-007 and COM-POL-002, KPI of metricas.yaml and accounting bridge.

Causes are detected with the policy: cost rise without price review (jump between validities or cumulative drift
since the last list) and sale at a price different from the list. The margin drop of a line is
a symptom: the accounting bridge splits the variation among cost, list, off-list price, discount and mix,
and attributes it to an already detected cause or leaves it without a single cause. Proposed prices are computed here; the
language model only explains them.
"""
import math
from dataclasses import dataclass
from datetime import date as Date, timedelta

import numpy as np
import pandas as pd

from knowledge.catalog import InvalidPolicy, policies_for
from data.calendar import business_days_between, sum_business_days
from data.customers import evidence
from data.discounts import _lines
from data.discounts import rules as discounts_rules

VERSION = 'control-margen-1'
# metricas.yaml (margin_pct): drop > 3 points versus the average of the previous 8 weeks.
DROP_PP = 3.0
WINDOW_DAYS = 7
BASE_WINDOWS = 8
SERIES_WINDOWS = 13
PACE_DAYS = 28          # recent units and net price to estimate the monthly margin
PATTERN_DAYS = 56         # history of an off-list price shown in the evidence
ELASTICITIES = (1.0, 2.0)  # declared sensitivity band; the kit does not allow estimating it
PRICE_TOLERANCE = 0.5  # net_value and lists come rounded to pesos
COMPONENTS = ('mix', 'cost', 'list_price', 'outside_list', 'discount', 'discount_outside_policy')
DISCOUNTS = 'discounts:outside_policy'  # cause watched by the weekly discount control (COM-POL-002)


@dataclass(frozen=True)
class Rules:
    rise_threshold_pct: float
    business_days_term: int
    min_values: dict[str, float]
    ids: tuple[str, ...]
    valid_from: Date


def rules(cutoff: Date) -> Rules | None:
    """Price review and minimum margins of OPE-POL-007 in force at the cutoff; None before their validity."""
    chunks = [f for f in policies_for('pricing', cutoff) if f.code == 'OPE-POL-007']
    if not chunks:
        return None
    review = [f for f in chunks if 'cost_increase_pct_greater_than' in f.metadata]
    min_values = {f.metadata['line']: float(f.metadata['min_margin_pct'])
               for f in chunks if 'min_margin_pct' in f.metadata}
    if len(review) != 1 or not min_values:
        raise InvalidPolicy(f'OPE-POL-007 incompleta al {cutoff}: falta la revisión de precios o los márgenes mínimos')
    r = review[0].metadata
    ids = tuple(sorted(f.id for f in chunks if f.section == 'Revisión de precios'))
    return Rules(float(r['cost_increase_pct_greater_than']), int(r['business_days_review_term']), min_values, ids,
                  min(f.valid_from for f in chunks))


def _rules(snapshot, day: Date) -> Rules | None:
    key = f'margin:rules:{day}'
    if key not in snapshot.cache:
        snapshot.cache[key] = rules(day)
    return snapshot.cache[key]


def _min(r: Rules, line: str) -> float:
    if line not in r.min_values:
        raise InvalidPolicy(f'OPE-POL-007 no define margen mínimo para la línea {line}')
    return r.min_values[line]


# ---------------------------------------------------------------- episodes (one cause, one alert)

def rise_episode(supplier: str, date: Date) -> str:
    return f'margin:cost:{supplier}:{date}'


def price_episode(sku: str, price: float) -> str:
    return f'margin:price:{sku}:{round(price)}'


def line_episode(line: str, since: Date) -> str:
    return f'margin:line:{line}:{since}'


def drift_episode(line: str, cutoff: Date) -> str:
    return f'margin:drift:{line}:{cutoff:%Y-%m}'


def min_episode(line: str, cutoff: Date) -> str:
    return f'margin:min_value:{line}:{cutoff:%Y-%m}'


def parts(episode: str) -> tuple[str, str, str]:
    """(class, entity, date or price) of an episode margin:<class>:<entity>:<value>."""
    _, class_code, rest = episode.split(':', 2)
    entity, value = rest.rsplit(':', 1)
    return class_code, entity, value


# ---------------------------------------------------------------- tables at the cutoff

def _t(snapshot) -> pd.DataFrame:
    """Non-cancelled lines with current list, off-list price, margin and supplier of the SKU."""
    if 'margin:lines' not in snapshot.cache:
        t = _lines(snapshot).copy()
        t['supplier_id'] = t.sku.map(_products(snapshot).supplier_id)
        t['total_cost'] = t.quantity*t.unit_cost
        t['below_list'] = t.unit_price < t.current_list-PRICE_TOLERANCE
        # Value that would have been invoiced with the recorded discount limited to the COM-POL-002 cap (or to the
        # special cap if the line has approval): separates the out-of-policy discount in the bridge.
        r = discounts_rules(snapshot.cutoff)
        if r is None or t.empty:
            t['cap_value'] = t.net_value
        else:
            mark = t.special_approval.astype(str).str.strip().str.upper() == r.mark
            cap = t.segment.map({k: v[0] for k, v in r.caps.items()})                 .where(~mark, t.segment.map({k: v[1] for k, v in r.caps.items()}))
            excess = cap.notna() & (t.discount_pct > cap)
            t['cap_value'] = t.net_value.where(~excess, t.quantity*t.unit_price*(1-cap/100))
        snapshot.cache['margin:lines'] = t
    return snapshot.cache['margin:lines']


def _products(snapshot) -> pd.DataFrame:
    """Line and supplier per SKU. They come from the sales: v_costos_historicos does not carry the supplier."""
    if 'margin:products' not in snapshot.cache:
        rows = {r['sku']: (r.get('line'), r.get('supplier_id')) for r in snapshot.lines}
        for r in snapshot.costs:
            if r['sku'] not in rows and r.get('supplier_id'):
                rows[r['sku']] = (None, r['supplier_id'])
        snapshot.cache['margin:products'] = pd.DataFrame(
            [{'sku': s, 'line': l, 'supplier_id': p} for s, (l, p) in rows.items()],
            columns=['sku', 'line', 'supplier_id']).set_index('sku')
    return snapshot.cache['margin:products']


def _validities(rows, column: str) -> pd.DataFrame:
    df = pd.DataFrame(list(rows), columns=['sku', 'effective_date', column])
    df['effective_date'] = pd.to_datetime(df.effective_date.astype(str).str[:10])
    df[column] = pd.to_numeric(df[column])
    return df.sort_values(['sku', 'effective_date']).drop_duplicates(['sku', 'effective_date'], keep='last') \
        .reset_index(drop=True)


def _costs(snapshot) -> pd.DataFrame:
    if 'margin:costs' not in snapshot.cache:
        c = _validities(snapshot.costs, 'unit_cost')
        c['previous_cost'] = c.groupby('sku').unit_cost.shift()
        # Rounding to 6 decimals: 63/60 is exactly 5% and does not exceed the threshold because of floating-point error.
        c['rise_pct'] = (100*(c.unit_cost/c.previous_cost-1)).round(6)
        snapshot.cache['margin:costs'] = c
    return snapshot.cache['margin:costs']


def _lists(snapshot) -> pd.DataFrame:
    if 'margin:price_lists' not in snapshot.cache:
        snapshot.cache['margin:price_lists'] = _validities(snapshot.prices, 'list_price')
    return snapshot.cache['margin:price_lists']


def _current(table: pd.DataFrame, column: str, sku: str, day: Date):
    """(value, effective date) of the record in force on the day; (None, None) if there is none."""
    rows = table[(table.sku == sku) & (table.effective_date <= pd.Timestamp(day))]
    if rows.empty:
        return None, None
    last = rows.iloc[-1]
    return float(last[column]), last.effective_date.date()


def _between(t: pd.DataFrame, since: Date, until: Date) -> pd.DataFrame:
    return t[(t.date >= pd.Timestamp(since)) & (t.date <= pd.Timestamp(until))]


def _pct(part, total) -> float | None:
    return round(100*float(part)/float(total), 1) if total else None


def _margin(sales, cost) -> float | None:
    return round(100*(1-float(cost)/float(sales)), 2) if sales else None


def _nativo(v):
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating, float)):
        return None if math.isnan(v) else float(v)
    if isinstance(v, pd.Timestamp):
        return v.date()
    if isinstance(v, np.bool_):
        return bool(v)
    return v


def _rows(records: list[dict]) -> list[dict]:
    return [{k: _nativo(v) for k, v in r.items()} for r in records]


def _above10(value: float) -> float:
    """List price rounded up to tens, like the kit's lists."""
    return float(math.ceil(value/10-1e-9)*10)


def _pace(snapshot, sku: str, cutoff: Date) -> dict:
    """Units and net price of the last 28 days; the monthly pace is scaled to 30 days."""
    key = f'margin:recent:{cutoff}'
    if key not in snapshot.cache:
        snapshot.cache[key] = _between(_t(snapshot), cutoff-timedelta(days=PACE_DAYS-1), cutoff)
    t = snapshot.cache[key]
    s = t[t.sku == sku]
    units = float(s.quantity.sum()); sales = float(s.net_value.sum()); gross = float(s.list_gross.sum())
    return {'units_28d': units, 'units_30d': round(units*30/PACE_DAYS, 1),
            'sales_28d_cop': round(sales),
            'net_price_cop': round(sales/units, 2) if units else None,
            'discount_28d_pct': round(100*(1-sales/gross), 2) if gross else None}


# ---------------------------------------------------------------- cause 1: cost rise (jump between validities)

def rises(snapshot) -> list[dict]:
    """Cost rises above the PRICE-001 threshold, grouped by supplier and date, with their business-day term."""
    if 'margin:rises' in snapshot.cache:
        return snapshot.cache['margin:rises']
    cutoff = snapshot.cutoff
    c = _costs(snapshot)
    events = []
    candidates = c[c.rise_pct.notna() & (c.effective_date <= pd.Timestamp(cutoff))].copy()
    candidates['supplier_id'] = candidates.sku.map(_products(snapshot).supplier_id)
    for (supplier, date), g in candidates.dropna(subset=['supplier_id']).groupby(['supplier_id', 'effective_date']):
        day = date.date()
        r = _rules(snapshot, day)
        if r is None:
            continue  # the policy was not in force when the cost rose
        g = g[g.rise_pct > r.rise_threshold_pct]
        if g.empty:
            continue
        limit = sum_business_days(day, r.business_days_term)
        rows = [_rise_row(snapshot, x, day, limit, r) for x in g.itertuples()]
        reviewed = all(f['reviewed_list'] for f in rows)
        status = 'reviewed' if reviewed else 'overdue' if cutoff > limit else 'on_time'
        events.append({
            'supplier_id': supplier, 'rise_date': day, 'deadline': limit, 'status': status,
            'remaining_business_days': business_days_between(cutoff, limit) if cutoff < limit else 0,
            'skus': [f['sku'] for f in rows], 'lines': sorted({f['line'] for f in rows if f['line']}),
            'max_rise_pct': max(f['rise_pct'] for f in rows),
            'month_lost_margin_cop': sum(f['month_lost_margin_cop'] for f in rows),
            'sales_below_cost': sum(f['lines_below_cost_from_rise'] for f in rows),
            'policy': list(r.ids), 'rows': rows})
    snapshot.cache['margin:rises'] = sorted(events, key=lambda e: (e['rise_date'], e['supplier_id']))
    return snapshot.cache['margin:rises']


def _rise_row(snapshot, x, day: Date, limit: Date, r: Rules) -> dict:
    cutoff = snapshot.cutoff
    line = _products(snapshot).line.get(x.sku)
    min_value = _min(r, line) if line else None
    current_cost, _ = _current(_costs(snapshot), 'unit_cost', x.sku, cutoff)
    list_before, _ = _current(_lists(snapshot), 'list_price', x.sku, day-timedelta(days=1))
    list_price, list_date = _current(_lists(snapshot), 'list_price', x.sku, cutoff)
    pace = _pace(snapshot, x.sku, cutoff)
    net = pace['net_price_cop']
    t = _t(snapshot)
    from_rise = t[(t.sku == x.sku) & (t.date >= pd.Timestamp(day))]
    below_cost = from_rise[from_rise.margin_cop < 0]
    reviewed = list_date is not None and list_date >= day
    return {
        'sku': x.sku, 'line': line, 'rise_date': day,
        'previous_cost_cop': float(x.previous_cost), 'new_cost_cop': float(x.unit_cost),
        'rise_pct': round(float(x.rise_pct), 1), 'current_cost_cop': current_cost,
        'current_list_cop': list_price, 'list_date': list_date, 'reviewed_list': reviewed,
        'net_price_cop': net, 'discount_28d_pct': pace['discount_28d_pct'],
        'list_margin_before_pct': _margin(list_before, x.previous_cost) if list_before else None,
        'now_list_margin_pct': _margin(list_price, current_cost) if list_price else None,
        'net_margin_before_pct': _margin(net, x.previous_cost) if net else None,
        'now_net_margin_pct': _margin(net, current_cost) if net else None,
        'min_margin_pct': min_value, 'units_30d': pace['units_30d'],
        'month_lost_margin_cop': round((float(x.unit_cost)-float(x.previous_cost))*pace['units_30d']),
        'lines_below_cost_from_rise': len(below_cost),
        'loss_below_cost_cop': round(float(-below_cost.margin_cop.sum())),
        'deadline': limit,
        'remaining_business_days': business_days_between(cutoff, limit) if cutoff < limit else 0,
        'review_status': 'reviewed' if reviewed else 'overdue' if cutoff > limit else 'on_time'}


# ---------------------------------------------------------------- cause 2: cumulative drift since the last list

def drift(snapshot) -> list[dict]:
    """SKUs whose current cost exceeds by more than the threshold the cost on the date of their last list (cumulative reading)."""
    if 'margin:drift' in snapshot.cache:
        return snapshot.cache['margin:drift']
    cutoff = snapshot.cutoff
    r = _rules(snapshot, cutoff)
    rows = []
    if r is not None:
        covered = {s for e in rises(snapshot) if e['status'] != 'reviewed' for s in e['skus']}
        until = pd.Timestamp(cutoff)
        costs, lists = _costs(snapshot), _lists(snapshot)
        lists = lists[lists.effective_date <= until].groupby('sku').last()
        effective_costs = costs[costs.effective_date <= until].groupby('sku').unit_cost.last()
        # Cost in force on the day of the last list: the reference with which the price was set.
        reference = pd.merge_asof(lists.reset_index().sort_values('effective_date'),
                                   costs[['sku', 'effective_date', 'unit_cost']].sort_values('effective_date'),
                                   on='effective_date', by='sku', direction='backward').set_index('sku').unit_cost
        cumulative = (100*(effective_costs/reference-1)).round(6)
        products = _products(snapshot)
        for sku in sorted(cumulative[cumulative > r.rise_threshold_pct].index.difference(list(covered))):
            line = products.line.get(sku)
            if not line:
                continue
            effective, base, list_price = float(effective_costs[sku]), float(reference[sku]), float(lists.list_price[sku])
            pace = _pace(snapshot, sku, cutoff)
            rows.append({'sku': sku, 'line': line, 'supplier_id': products.supplier_id.get(sku),
                          'list_date': lists.effective_date[sku].date(), 'reference_cost_cop': base,
                          'current_cost_cop': effective, 'cumulative_rise_pct': round(float(cumulative[sku]), 2),
                          'current_list_cop': list_price, 'list_margin_pct': _margin(list_price, effective),
                          'min_margin_pct': _min(r, line), 'units_30d': pace['units_30d'],
                          'month_lost_margin_cop': round((effective-base)*pace['units_30d'])})
    snapshot.cache['margin:drift'] = rows
    return rows


# ---------------------------------------------------------------- cause 3: off-list price

def _patterns(t: pd.DataFrame) -> list[dict]:
    rows = []
    low = t[t.below_list]
    for (sku, price), g in low.groupby(['sku', low.unit_price.round()]):
        expected = g.quantity*g.current_list*(1-g.discount_pct/100)
        rows.append({
            'sku': sku, 'line': g.line.iloc[0], 'unit_price_cop': float(price),
            'current_list_cop': float(g.current_list.iloc[-1]), 'unit_cost_cop': float(g.unit_cost.iloc[-1]),
            'max_recorded_discount_pct': float(g.discount_pct.max()),
            'effective_discount_pct': round(float(100*(1-g.net_value.sum()/g.list_gross.sum())), 1),
            'lines': len(g), 'units': float(g.quantity.sum()),
            'salespeople': ', '.join(sorted(g.salesperson_id.dropna().unique())),
            'num_salespeople': int(g.salesperson_id.nunique()), 'customers': int(g.customer_id.nunique()),
            'sales_cop': round(float(g.net_value.sum())), 'margin_cop': round(float(g.margin_cop.sum())),
            'margin_pct': _margin(g.net_value.sum(), g.total_cost.sum()),
            'lines_below_cost': int((g.margin_cop < 0).sum()),
            'leak_cop': round(float((expected-g.net_value).sum())),
            'since': g.date.min().date(), 'until': g.date.max().date()})
    return rows


def prices_outside_list(snapshot) -> list[dict]:
    """Sales of the last 7 days under the current list at a different unit price, per SKU and price."""
    if 'margin:prices' not in snapshot.cache:
        cutoff = snapshot.cutoff
        rows = _patterns(_between(_t(snapshot), cutoff-timedelta(days=WINDOW_DAYS-1), cutoff)) \
            if _rules(snapshot, cutoff) is not None else []
        for f in rows:
            f['monthly_leak_cop'] = round(f['leak_cop']*30/WINDOW_DAYS)
        snapshot.cache['margin:prices'] = rows
    return snapshot.cache['margin:prices']


# ---------------------------------------------------------------- symptom: line margin KPI and bridge

def _daily(snapshot) -> pd.DataFrame:
    if 'margin:daily' not in snapshot.cache:
        t = _t(snapshot)
        snapshot.cache['margin:daily'] = t.groupby(['line', 'date'])[['net_value', 'total_cost']].sum()
    return snapshot.cache['margin:daily']


def _window(daily: pd.DataFrame, line: str, until: Date, days: int = WINDOW_DAYS) -> tuple[float, float]:
    if line not in daily.index.get_level_values(0):
        return 0.0, 0.0
    d = daily.loc[line]
    d = d[(d.index > pd.Timestamp(until-timedelta(days=days))) & (d.index <= pd.Timestamp(until))]
    return float(d.net_value.sum()), float(d.total_cost.sum())


def line_series(snapshot, line: str, windows: int = SERIES_WINDOWS) -> list[dict]:
    """Margin of consecutive 7-day windows ending at the cutoff, from oldest to most recent."""
    daily = _daily(snapshot)
    r = _rules(snapshot, snapshot.cutoff)
    rows = []
    for k in reversed(range(windows)):
        end = snapshot.cutoff-timedelta(days=WINDOW_DAYS*k)
        sales, cost = _window(daily, line, end)
        rows.append({'date': end, 'margin_pct': _margin(sales, cost),
                      'min_margin_pct': _min(r, line) if r else None, 'sales_cop': round(sales)})
    return rows


def kpi_lines(snapshot) -> list[dict]:
    """metricas.yaml rule per line: 7-day margin versus the average of the previous 8 windows."""
    if 'margin:kpi' in snapshot.cache:
        return snapshot.cache['margin:kpi']
    cutoff = snapshot.cutoff
    r = _rules(snapshot, cutoff)
    t = _t(snapshot)
    daily = _daily(snapshot)
    start = t.date.min().date() if len(t) else cutoff
    costs = _costs(snapshot)
    effective = costs[costs.effective_date <= pd.Timestamp(cutoff)].groupby('sku').unit_cost.last()
    recent = _between(t, cutoff-timedelta(days=PACE_DAYS-1), cutoff)
    rows = []
    for line in sorted(t.line.dropna().unique()) if r is not None else []:
        sales, cost = _window(daily, line, cutoff)
        base = [_margin(*_window(daily, line, cutoff-timedelta(days=WINDOW_DAYS*k)))
                for k in range(1, BASE_WINDOWS+1)]
        complete = start <= cutoff-timedelta(days=WINDOW_DAYS*(BASE_WINDOWS+1)-1) and None not in base
        current = _margin(sales, cost)
        mean = round(float(np.mean(base)), 2) if complete else None
        deviation = round(float(np.std(base, ddof=1)), 2) if complete else None
        drop = round(mean-current, 2) if complete and current is not None else None
        r28 = recent[recent.line == line]
        cost_projected = float((r28.quantity*r28.sku.map(effective).fillna(r28.unit_cost)).sum())
        min_value = _min(r, line)
        m28 = _margin(r28.net_value.sum(), r28.total_cost.sum())
        status = ('without_data' if current is None or not complete else 'drop' if drop > DROP_PP
                  else 'below_min' if m28 is not None and m28 < min_value else 'normal')
        rows.append({
            'line': line, 'margin_7d_pct': current, 'base_8_windows_pct': mean, 'drop_pp': drop,
            'base_deviation_pp': deviation,
            'z': round(drop/deviation, 1) if drop is not None and deviation else None,
            'margin_28d_pct': m28, 'projected_margin_pct': _margin(r28.net_value.sum(), cost_projected),
            'min_margin_pct': min_value, 'sales_7d_cop': round(sales),
            'sales_28d_cop': round(float(r28.net_value.sum())),
            'month_lost_margin_cop': round(drop/100*sales*30/WINDOW_DAYS) if drop and drop > 0 else 0,
            'monthly_min_gap_cop': round((min_value-m28)/100*float(r28.net_value.sum())*30/PACE_DAYS)
                if m28 is not None and m28 < min_value else 0,
            'status': status})
    snapshot.cache['margin:kpi'] = rows
    return rows


def bridge(t: pd.DataFrame, base: tuple[Date, Date], period: tuple[Date, Date]) -> dict | None:
    """Decomposes the margin variation (points) between two periods; the sum is exact.

    Mix: (w1−w0)(m0_i−M0) for SKUs present in both periods and w(m_i−M0) for those that enter or leave.
    Rate: cost −(c1−c0)/p1 and price c0/p0−c0/p1; the price is split among list, off-list price,
    discount up to the cap and discount over the COM-POL-002 cap according to its weight in ln(p1/p0). w is the
    share of net sales; c and p are cost and price per unit.
    """
    def aggregate(x):
        x = x.assign(list_price=x.quantity*x.current_list, unit=x.quantity*x.unit_price)
        return x.groupby('sku')[['quantity', 'net_value', 'total_cost', 'list_price', 'unit', 'cap_value']].sum() \
            .query('quantity > 0 and net_value > 0')
    g0, g1 = aggregate(_between(t, *base)), aggregate(_between(t, *period))
    if g0.empty or g1.empty:
        return None
    v0, v1 = g0.net_value.sum(), g1.net_value.sum()
    m0_total, m1_total = 1-g0.total_cost.sum()/v0, 1-g1.total_cost.sum()/v1
    w0, w1 = g0.net_value/v0, g1.net_value/v1
    m0, m1 = 1-g0.total_cost/g0.net_value, 1-g1.total_cost/g1.net_value
    skus = g0.index.union(g1.index)
    contribution = pd.DataFrame(0.0, index=skus, columns=list(COMPONENTS))
    both = g0.index.intersection(g1.index)
    contribution.loc[g1.index.difference(g0.index), 'mix'] = (w1*(m1-m0_total)).reindex(g1.index.difference(g0.index))
    contribution.loc[g0.index.difference(g1.index), 'mix'] = -(w0*(m0-m0_total)).reindex(g0.index.difference(g1.index))
    if len(both):
        a, b, wa, wb = g0.loc[both], g1.loc[both], w0.loc[both], w1.loc[both]
        c0, c1 = a.total_cost/a.quantity, b.total_cost/b.quantity
        p0, p1 = a.net_value/a.quantity, b.net_value/b.quantity
        contribution.loc[both, 'mix'] = (wb-wa)*(m0.loc[both]-m0_total)
        contribution.loc[both, 'cost'] = -wb*(c1-c0)/p1
        price = wb*(c0/p0-c0/p1)
        log_p = np.log(p1/p0)
        parts_log = {'list_price': np.log((b.list_price/b.quantity)/(a.list_price/a.quantity)),
                      'outside_list': np.log((b.unit/b.list_price)/(a.unit/a.list_price))}
        # Discount = net/unit factor with the discount limited to the cap; the rest is the excess over the cap.
        parts_log['discount'] = np.log((b.cap_value/b.unit)/(a.cap_value/a.unit))
        parts_log['discount_outside_policy'] = log_p-parts_log['list_price']-parts_log['outside_list']-parts_log['discount']
        for name, part in parts_log.items():
            contribution.loc[both, name] = np.where(np.abs(log_p) > 1e-12, price*part/log_p.where(np.abs(log_p) > 1e-12, 1), 0)
    contribution = 100*contribution
    contribution['total'] = contribution.sum(axis=1)
    return {'base_from': base[0], 'base_hasta': base[1], 'period_from': period[0], 'period_until': period[1],
            'base_margin_pct': round(float(100*m0_total), 2), 'period_margin_pct': round(float(100*m1_total), 2),
            'variation_pp': round(float(100*(m1_total-m0_total)), 2),
            **{f'{k}_pp': round(float(contribution[k].sum()), 2) for k in COMPONENTS},
            'base_sales_cop': round(float(v0)), 'period_sales_cop': round(float(v1)), 'by_sku': contribution}


def explanation(p: dict, causes: list[tuple[str, set[str] | None, tuple[str, ...]]]) -> dict:
    """Part of the drop explained by the causes already detected, together and separately.

    A SKU cause (rise, off-list price) contributes the whole bridge of its SKUs: the rise lowers the SKU's margin
    and, with it, the mix effect of selling more of it. The discounts one contributes only the excess over the cap. A
    SKU-component pair is not counted twice. The drop is explained if what remains without cause no longer exceeds
    the metricas.yaml rule threshold: a new alert would have no drop of its own to show.
    """
    variation = p['variation_pp']
    if variation >= 0:
        return {'explained': False, 'part': None, 'residue_pp': None, 'causes': []}
    by_sku, used, detail = p['by_sku'], set(), []
    for episode, skus, components in causes:
        index = by_sku.index if skus is None else by_sku.index.intersection(list(skus))
        pairs = [(s, c) for s in index for c in components if (s, c) not in used]
        used |= set(pairs)
        contribution = float(sum(by_sku.at[s, c] for s, c in pairs))
        if contribution < 0:
            detail.append({'episode': episode, 'component': '+'.join(components) if len(components) < len(COMPONENTS)
                            else 'sku', 'contribution_pp': round(contribution, 2), 'part': round(float(contribution/variation), 2)})
    detail.sort(key=lambda c: -c['part'])
    explained = sum(c['contribution_pp'] for c in detail)
    residue = round(float(explained-variation), 2)
    return {'explained': bool(detail) and residue <= DROP_PP, 'residue_pp': residue, 'causes': detail,
            'part': round(float(explained/variation), 2) if detail else 0.0}


def active_causes(snapshot) -> list[tuple[str, set[str] | None, tuple[str, ...]]]:
    """Detected causes that may explain a drop: pending rises or within the comparison window
    (a reviewed list complies with the policy, but the rise still explains the lower margin), off-list prices
    of the last 7 days and discounts over the cap, watched by the weekly discount control."""
    recent = snapshot.cutoff-timedelta(days=WINDOW_DAYS*(BASE_WINDOWS+1)-1)
    causes = [*((rise_episode(e['supplier_id'], e['rise_date']), set(e['skus']), COMPONENTS)
                for e in rises(snapshot) if e['status'] != 'reviewed' or e['rise_date'] >= recent),
              *((price_episode(p['sku'], p['unit_price_cop']), {p['sku']}, COMPONENTS)
                for p in prices_outside_list(snapshot))]
    if discounts_rules(snapshot.cutoff) is not None:
        causes.append((DISCOUNTS, None, ('discount_outside_policy',)))
    return causes


def _periods_kpi(cutoff: Date) -> tuple[tuple[Date, Date], tuple[Date, Date]]:
    base_end = cutoff-timedelta(days=WINDOW_DAYS)
    return (base_end-timedelta(days=WINDOW_DAYS*BASE_WINDOWS-1), base_end), \
        (cutoff-timedelta(days=WINDOW_DAYS-1), cutoff)


def line_bridge(snapshot, line: str, base=None, period=None) -> dict | None:
    base_kpi, period_kpi = _periods_kpi(snapshot.cutoff)
    t = _t(snapshot)
    return bridge(t[t.line == line], base or base_kpi, period or period_kpi)


def margin_control(snapshot) -> dict | None:
    """Margin state at the cutoff: lines, price reviews, drift and off-list prices."""
    cutoff = snapshot.cutoff
    r = _rules(snapshot, cutoff)
    if r is None:
        return None
    causes = active_causes(snapshot)
    lines = []
    for row in kpi_lines(snapshot):
        row = {**row, 'explained_by_episode': None, 'explained_part': None, 'residue_pp': None, 'explanation_causes': [],
                'series': line_series(snapshot, row['line'])}
        if row['status'] == 'drop':
            p = line_bridge(snapshot, row['line'])
            if p is not None:
                x = explanation(p, causes)
                row['explained_part'], row['explanation_causes'] = x['part'], x['causes']
                row['residue_pp'] = x['residue_pp']
                if x['explained']:
                    row['explained_by_episode'] = x['causes'][0]['episode']
        elif row['status'] == 'below_min':
            line_skus = set(_products(snapshot).index[_products(snapshot).line == row['line']])
            row['explained_by_episode'] = next((e for e, skus, _ in causes if skus and skus & line_skus), None)
        lines.append(row)
    return {'cutoff_date': cutoff, 'policy': list(r.ids), 'drop_threshold_pp': DROP_PP,
            'rise_threshold_pct': r.rise_threshold_pct, 'business_days_term': r.business_days_term,
            'lines': lines, 'reviews': rises(snapshot), 'drift': drift(snapshot),
            'prices_outside_list': prices_outside_list(snapshot)}


# ---------------------------------------------------------------- price options (deterministic calculation)

def price_options(snapshot, rise_rows: list[dict]) -> list[dict]:
    """Per SKU: minimum margin floor, price that restores the previous margin and target cost to negotiate.

    Volume is held constant (upper bound) and a band with elasticity 1 and 2 is added, which is a declared
    assumption, not an estimate from the kit. No price falls below cost ÷ (1 − minimum margin).
    """
    options = []
    for f in rise_rows:
        net, cost, min_value = f['net_price_cop'], f['current_cost_cop'], f['min_margin_pct']
        list_price, units = f['current_list_cop'], f['units_30d']
        if not net or not cost or not list_price or min_value is None:
            continue
        factor = net/list_price  # list → net price with the recent mix of discounts and prices
        net_floor = cost/(1-min_value/100)
        previous = f['net_margin_before_pct']
        previous_target = cost/(1-previous/100) if previous is not None and previous < 100 else net_floor
        floor_list = max(list_price, _above10(net_floor/factor))
        previous_list = max(floor_list, _above10(previous_target/factor))
        without_adjustment = (net-cost)*units
        row = {'sku': f['sku'], 'line': f['line'], 'current_cost_cop': cost, 'net_price_cop': net,
                'current_list_cop': list_price, 'discount_28d_pct': f['discount_28d_pct'], 'min_margin_pct': min_value,
                'now_net_margin_pct': f['now_net_margin_pct'], 'net_margin_before_pct': previous,
                'units_30d': units, 'month_margin_without_adjustment_cop': round(without_adjustment),
                'target_cost_cop': math.floor(net*(1-min_value/100))}
        for name, new_list in (('floor', floor_list), ('previous', previous_list)):
            new_net = new_list*factor
            row[f'{name}_list_cop'] = new_list
            row[f'{name}_increase_pct'] = round(100*(new_list/list_price-1), 1)
            row[f'{name}_margin_pct'] = _margin(new_net, cost)
            row[f'{name}_recovery_month_cop'] = round((new_net-net)*units)
            for e in ELASTICITIES:
                q = units*(new_net/net)**-e
                row[f'{name}_recovery_e{e:g}_month_cop'] = round((new_net-cost)*q-without_adjustment)
        assert row['floor_list_cop']*factor >= net_floor-1e-6, 'Un precio propuesto quedó bajo el margen mínimo'
        options.append(row)
    return options


# ---------------------------------------------------------------- recorded evidence

def _params(snapshot, **extra) -> dict:
    return {**{k: str(v) for k, v in extra.items()}, 'data_version': snapshot.version, 'formula_version': VERSION}


def _line_queries(snapshot, line: str, parameters: dict, base=None, period=None) -> list:
    queries = [evidence('line_margin_series', snapshot.cutoff, _rows(line_series(snapshot, line)),
                           {**parameters, 'line': line})]
    p = line_bridge(snapshot, line, base, period)
    summary, by_sku = [], []
    if p is not None:
        summary = [{'line': line, **{k: v for k, v in p.items() if k != 'by_sku'}}]
        products = _products(snapshot)
        top = p['by_sku'].reindex(p['by_sku'].total.abs().sort_values(ascending=False).index).head(8)
        by_sku = [{'sku': s, 'line': line, 'supplier_id': products.supplier_id.get(s),
                    **{f'{k}_pp': round(float(v[k]), 2) for k in (*COMPONENTS, 'total')}} for s, v in top.iterrows()]
    queries.append(evidence('line_margin_bridge', snapshot.cutoff, _rows(summary), {**parameters, 'line': line}))
    queries.append(evidence('sku_margin_bridge', snapshot.cutoff, _rows(by_sku), {**parameters, 'line': line}))
    return queries


def _projection(snapshot, lines: list[str], skus: set[str]) -> list[dict]:
    t = _between(_t(snapshot), snapshot.cutoff-timedelta(days=PACE_DAYS-1), snapshot.cutoff)
    kpi = {k['line']: k for k in kpi_lines(snapshot)}
    rows = []
    for line in lines:
        k = kpi.get(line)
        if not k:
            continue
        own = t[t.line == line]
        rows.append({'line': line, 'margin_28d_pct': k['margin_28d_pct'],
                      'projected_margin_pct': k['projected_margin_pct'], 'min_margin_pct': k['min_margin_pct'],
                      'min_difference_pp': round(k['projected_margin_pct']-k['min_margin_pct'], 2)
                          if k['projected_margin_pct'] is not None else None,
                      'sales_28d_cop': k['sales_28d_cop'],
                      'affected_skus_share_pct': _pct(own[own.sku.isin(skus)].net_value.sum(),
                                                               own.net_value.sum())})
    return rows


def rise_evidence(snapshot, supplier: str, rise_date: Date) -> list:
    event = next((e for e in rises(snapshot) if e['supplier_id'] == supplier and e['rise_date'] == rise_date), None)
    if event is None:
        raise ValueError(f'No hay un alza de costo de {supplier} el {rise_date} sobre el umbral de la política')
    parameters = _params(snapshot, supplier_id=supplier, rise_date=rise_date)
    queries = [
        evidence('supplier_price_review', snapshot.cutoff, _rows(event['rows']), parameters),
        evidence('line_projected_margin', snapshot.cutoff,
                  _rows(_projection(snapshot, event['lines'], set(event['skus']))), parameters),
        evidence('price_options', snapshot.cutoff, _rows(price_options(snapshot, event['rows'])), parameters)]
    base = (rise_date-timedelta(days=WINDOW_DAYS*BASE_WINDOWS), rise_date-timedelta(days=1))
    for line in event['lines']:
        queries += _line_queries(snapshot, line, parameters, base, (rise_date, snapshot.cutoff))
    return queries


def price_evidence(snapshot, sku: str, price: float) -> list:
    cutoff = snapshot.cutoff
    t = _t(snapshot)
    own = _between(t[t.sku == sku], cutoff-timedelta(days=PATTERN_DAYS-1), cutoff)
    pattern = own[own.below_list & (own.unit_price.round() == round(price))]
    if pattern.empty:
        raise ValueError(f'{sku} no tiene ventas a {price} bajo la lista en los últimos {PATTERN_DAYS} días')
    parameters = _params(snapshot, sku=sku, unit_price=round(price))
    summary = _patterns(pattern)[0]
    recent = [p for p in prices_outside_list(snapshot) if p['sku'] == sku and round(p['unit_price_cop']) == round(price)]
    summary['monthly_leak_cop'] = recent[0]['monthly_leak_cop'] if recent else 0
    summary['last_active_7_days'] = bool(recent)
    salespeople = []
    for v, g in pattern.groupby('salesperson_id'):
        salespeople.append({'salesperson_id': v, 'sku': sku, 'region': g.region.mode().iloc[0] if g.region.notna().any() else None,
                           'lines': len(g), 'units': float(g.quantity.sum()),
                           'sales_cop': round(float(g.net_value.sum())), 'margin_cop': round(float(g.margin_cop.sum())),
                           'lines_below_cost': int((g.margin_cop < 0).sum()), 'customers': int(g.customer_id.nunique()),
                           'since': g.date.min().date(), 'until': g.date.max().date()})
    daily = []
    for day, g in own.groupby('date'):
        daily.append({'date': day.date(), 'avg_price_cop': round(float((g.quantity*g.unit_price).sum()/g.quantity.sum()), 2),
                       'current_list_cop': float(g.current_list.iloc[-1]), 'unit_cost_cop': float(g.unit_cost.iloc[-1]),
                       'units': float(g.quantity.sum()), 'lines_outside_list': int(g.below_list.sum())})
    line = summary['line']
    return [evidence('price_outside_sku_list', cutoff, _rows([summary]), parameters),
            evidence('price_outside_salesperson_list', cutoff, _rows(salespeople), parameters),
            evidence('sku_price_series', cutoff, _rows(daily), parameters),
            *_line_queries(snapshot, line, parameters)]


def line_evidence(snapshot, line: str) -> list:
    k = next((f for f in kpi_lines(snapshot) if f['line'] == line), None)
    if k is None:
        raise ValueError(f'No hay ventas de la línea {line} al corte')
    parameters = _params(snapshot, line=line)
    return [evidence('kpi_line_margin', snapshot.cutoff, _rows([k]), parameters),
            evidence('line_projected_margin', snapshot.cutoff, _rows(_projection(snapshot, [line], set())), parameters),
            *_line_queries(snapshot, line, parameters)]


def drift_evidence(snapshot, line: str) -> list:
    rows = [f for f in drift(snapshot) if f['line'] == line]
    if not rows:
        raise ValueError(f'La línea {line} no tiene SKU con costo acumulado sobre el umbral desde su última lista')
    parameters = _params(snapshot, line=line)
    return [evidence('drift_line_costs', snapshot.cutoff, _rows(rows), parameters),
            evidence('line_projected_margin', snapshot.cutoff,
                      _rows(_projection(snapshot, [line], {f['sku'] for f in rows})), parameters),
            evidence('line_margin_series', snapshot.cutoff, _rows(line_series(snapshot, line)), parameters)]


def episode_evidence(snapshot, episode: str) -> list:
    class_code, entity, value = parts(episode)
    if class_code == 'cost':
        return rise_evidence(snapshot, entity, Date.fromisoformat(value))
    if class_code == 'price':
        return price_evidence(snapshot, entity, float(value))
    if class_code == 'drift':
        return drift_evidence(snapshot, entity)
    if class_code in ('line', 'min_value'):
        return line_evidence(snapshot, entity)
    raise ValueError(f'Episodio de margen desconocido: {episode}')


# ---------------------------------------------------------------- public queries for other controls

def current_cost(snapshot, sku: str, day: Date) -> float | None:
    return _current(_costs(snapshot), 'unit_cost', sku, day)[0]


def current_list(snapshot, sku: str, day: Date) -> float | None:
    return _current(_lists(snapshot), 'list_price', sku, day)[0]


def pace(snapshot, sku: str, cutoff: Date) -> dict:
    """Units and net price of the SKU in the last 28 days, all warehouses."""
    return _pace(snapshot, sku, cutoff)
