"""Weekly discount control (COM-POL-002): pass or fail per salesperson, without a model.

The result is dictated by the current policy, line by line. The commercial benefit is computed
separately, as context for the manager, and never changes the result or the required measures.
"""
from dataclasses import dataclass
from datetime import date as Date, timedelta

import pandas as pd

from knowledge.catalog import InvalidPolicy, policies_for
from data.customers import evidence

VERSION = 'control-descuentos-1'
REGIONS = {'Barranquilla': 'Caribe', 'Cartagena': 'Caribe', 'Bogotá': 'Centro', 'Bucaramanga': 'Oriente',
            'Cali': 'Occidente', 'Medellín': 'Antioquia y Eje Cafetero', 'Pereira': 'Antioquia y Eje Cafetero'}
# net_value comes rounded to pesos: smaller differences are not an additional discount.
TOLERANCE_PP = 0.05
HISTORY_WEEKS = 12


@dataclass(frozen=True)
class Rules:
    caps: dict[str, tuple[float, float]]  # segment: (without approval, with special approval)
    mark: str
    consecutive_weeks: int
    valid_from: Date
    ids: tuple[str, ...]


def rules(cutoff: Date) -> Rules | None:
    """COM-POL-002 rules in force at the cutoff, read from the catalog; None before their validity."""
    chunks = [f for f in policies_for('discounts', cutoff) if f.code == 'COM-POL-002']
    if not chunks:
        return None
    caps = {f.metadata['segment']: (float(f.metadata['cap_without_approval_pct']),
                                      float(f.metadata['cap_with_approval_pct']))
             for f in chunks if 'segment' in f.metadata}
    marks = [f.metadata['approval_mark'] for f in chunks if 'approval_mark' in f.metadata]
    weeks = [f.metadata['consecutive_weeks'] for f in chunks if 'consecutive_weeks' in f.metadata]
    if not caps or len(marks) != 1 or len(weeks) != 1:
        raise InvalidPolicy(f'COM-POL-002 incompleta al {cutoff}: faltan topes, marca o regla de semanas')
    return Rules(caps, str(marks[0]).strip().upper(), int(weeks[0]),
                  min(f.valid_from for f in chunks), tuple(sorted(f.id for f in chunks)))


def closed_week(cutoff: Date) -> tuple[Date, Date]:
    """Last Monday-Sunday week finished at the cutoff (the Sunday of the cutoff counts as closed)."""
    end = cutoff-timedelta(days=(cutoff.weekday()+1) % 7)
    return end-timedelta(days=6), end


def _lines(snapshot) -> pd.DataFrame:
    """Non-cancelled lines at the cutoff with current list, segment, region and effective discount."""
    if 'discounts:lines' in snapshot.cache:
        return snapshot.cache['discounts:lines']
    city = {p['order_id']: p['city'] for p in snapshot.orders}
    columns = ['order_id', 'date', 'customer_id', 'salesperson_id', 'sku', 'line', 'quantity', 'unit_price',
                'discount_pct', 'special_approval', 'net_value', 'unit_cost']
    df = pd.DataFrame([{k: r.get(k) for k in columns} for r in snapshot.lines if r['status'] != 'Cancelado'],
                      columns=columns)
    df['date'] = pd.to_datetime(df.date.astype(str).str[:10])
    for col in ('quantity', 'unit_price', 'discount_pct', 'net_value', 'unit_cost'):
        df[col] = pd.to_numeric(df[col])
    df['region'] = df.order_id.map(city).map(REGIONS)
    df['segment'] = df.customer_id.map({c: r['segment'] for c, r in snapshot.customers.items()})
    prices = pd.DataFrame(snapshot.prices, columns=['sku', 'effective_date', 'list_price'])
    prices['effective_date'] = pd.to_datetime(prices.effective_date.astype(str).str[:10])
    prices['list_price'] = pd.to_numeric(prices.list_price)
    df = pd.merge_asof(df.sort_values('date'), prices.sort_values('effective_date'), left_on='date',
                       right_on='effective_date', by='sku', direction='backward') \
        .drop(columns='effective_date').rename(columns={'list_price': 'current_list'})
    df['list_gross'] = df.quantity*df.current_list
    # The effective discount includes the one given by lowering the unit price without recording it.
    df['effective_discount_pct'] = 100*(1-df.net_value/df.list_gross)
    df['price_outside_list'] = (df.unit_price-df.current_list).abs() > .5
    df['margin_cop'] = df.net_value-df.quantity*df.unit_cost
    df['below_cost'] = df.margin_cop < 0
    snapshot.cache['discounts:lines'] = df.reset_index(drop=True)
    return snapshot.cache['discounts:lines']


def _evaluate(t: pd.DataFrame, r: Rules) -> pd.DataFrame:
    t = t.copy()
    t['cap_without'] = t.segment.map({s: v[0] for s, v in r.caps.items()})
    t['cap_with'] = t.segment.map({s: v[1] for s, v in r.caps.items()})
    if t.cap_without.isna().any():
        raise InvalidPolicy('Hay líneas de segmentos sin tope en COM-POL-002')
    t['approved'] = t.special_approval.astype(str).str.strip().str.upper() == r.mark
    d = t.effective_discount_pct
    t['over_cap_without_approval'] = (d > t.cap_without+TOLERANCE_PP) & ~t.approved
    t['over_special_cap'] = d > t.cap_with+TOLERANCE_PP
    # The control is about discounts. A below-cost sale with a discount within the cap comes from the list
    # price or the cost, not from the salesperson's practice: it is reported separately and does not fail the week.
    t['outside_policy'] = t.over_cap_without_approval | t.over_special_cap
    cap = t.cap_with.where(t.approved, t.cap_without)
    t['excess_cop'] = (t.list_gross*(d-cap).clip(lower=0)/100).where(d > cap+TOLERANCE_PP, 0)
    t['loss_below_cost_cop'] = (-t.margin_cop).where(t.below_cost & t.outside_policy, 0)
    # Without negative margin and within the special cap: the policy allowed asking for approval.
    t['approvable'] = t.outside_policy & ~t.below_cost & (d <= t.cap_with+TOLERANCE_PP)
    return t


def _week(t: pd.DataFrame, start: Date, end: Date, since: Date) -> pd.DataFrame:
    return t[(t.date >= pd.Timestamp(max(start, since))) & (t.date <= pd.Timestamp(end))]


def _control_row(t: pd.DataFrame) -> dict:
    f = t[t.outside_policy]
    return {'lines': len(t), 'lines_outside_policy': len(f),
            'lines_over_cap_without_approval': int(t.over_cap_without_approval.sum()),
            'lines_over_special_cap': int(t.over_special_cap.sum()),
            'lines_below_cost': int((t.below_cost & t.outside_policy).sum()),
            'lines_below_cost_within_cap': int((t.below_cost & ~t.outside_policy).sum()),
            'price_lines_outside_list': int((t.price_outside_list & t.outside_policy).sum()),
            'approvable_lines': int(t.approvable.sum()),
            'max_discount_pct': round(float(f.effective_discount_pct.max()), 1) if len(f) else None,
            'discount_excess_cop': round(float(t.excess_cop.sum())),
            'loss_below_cost_cop': round(float(t.loss_below_cost_cop.sum())),
            'net_sales_cop': round(float(t.net_value.sum())),
            'result': 'NO PASA' if len(f) else 'PASA'}


def _consecutive_weeks(t: pd.DataFrame, salesperson: str, end: Date, r: Rules) -> int:
    consecutive, current = 0, end
    while current-timedelta(days=6) >= r.valid_from-timedelta(days=6):
        week = _week(t[t.salesperson_id == salesperson], current-timedelta(days=6), current, r.valid_from)
        if not week.outside_policy.any():
            break
        consecutive += 1
        current -= timedelta(days=7)
    return consecutive


def weekly_control(snapshot, end: Date | None = None) -> dict | None:
    """Pass/fail of each salesperson in the week closed at the cutoff (or the one ending on `end`)."""
    start, end = closed_week(end or snapshot.cutoff)
    if end > snapshot.cutoff:
        raise ValueError('La semana debe estar cerrada al corte')
    r = rules(end)
    if r is None:
        return None
    t = _evaluate(_lines(snapshot)[lambda x: x.date <= pd.Timestamp(end)], r)
    week = _week(t, start, end, r.valid_from)
    salespeople = []
    for salesperson in sorted(t.salesperson_id.dropna().unique()):
        own = week[week.salesperson_id == salesperson]
        region = t.loc[t.salesperson_id == salesperson, 'region'].mode()
        row = {'salesperson_id': salesperson, 'region': region.iloc[0] if len(region) else None, **_control_row(own)}
        consecutive = _consecutive_weeks(t, salesperson, end, r) if row['result'] == 'NO PASA' else 0
        salespeople.append({**row, 'consecutive_weeks_not_passing': consecutive,
                           'loses_quote_authority': consecutive >= r.consecutive_weeks})
    return {'start_week': start, 'end_week': end, 'policy': list(r.ids),
            'consecutive_weeks_threshold': r.consecutive_weeks, 'salespeople': salespeople}


def _summary(t: pd.DataFrame) -> dict:
    sales = float(t.net_value.sum()); margin = float(t.margin_cop.sum())
    return {'net_sales_cop': round(sales), 'gross_margin_cop': round(margin),
            'margin_pct': round(100*margin/sales, 1) if sales else None,
            'customers': int(t.customer_id.nunique()), 'orders': int(t.order_id.nunique())}


def _variation(current, base):
    return round(100*(current/base-1), 1) if base else None


def salesperson_evidence(snapshot, salesperson_id: str, end: Date) -> list:
    """Recorded queries for the case: result, history, benefit, customers and common pattern."""
    control = weekly_control(snapshot, end)
    if control is None:
        raise ValueError('COM-POL-002 no estaba vigente en esa semana')
    start, end = control['start_week'], control['end_week']
    r = rules(end)
    t = _evaluate(_lines(snapshot)[lambda x: x.date <= pd.Timestamp(end)], r)
    row = next((v for v in control['salespeople'] if v['salesperson_id'] == salesperson_id), None)
    if row is None:
        raise ValueError(f'{salesperson_id} no tiene ventas registradas al corte')
    parameters = {'salesperson_id': salesperson_id, 'start_week': str(start), 'end_week': str(end),
                  'data_version': snapshot.version, 'formula_version': VERSION}
    region = row['region']
    queries = [evidence('week_discounts_control', snapshot.cutoff, [{
        'salesperson_id': salesperson_id, 'region': region, 'start_week': start, 'end_week': end,
        **{k: v for k, v in row.items() if k not in ('salesperson_id', 'region')},
        'consecutive_weeks_threshold': r.consecutive_weeks}], parameters)]

    history = []
    for k in range(HISTORY_WEEKS):
        until = end-timedelta(days=7*k)
        if until < r.valid_from:
            break
        week = _week(t[t.salesperson_id == salesperson_id], until-timedelta(days=6), until, r.valid_from)
        history.append({'start_week': until-timedelta(days=6), 'end_week': until,
                          'lines': len(week), 'lines_outside_policy': int(week.outside_policy.sum()),
                          'discount_excess_cop': round(float(week.excess_cop.sum())),
                          'result': 'NO PASA' if week.outside_policy.any() else 'PASA'})
    queries.append(evidence('discounts_control_history', snapshot.cutoff, history, parameters))

    # Benefit: the current streak (minimum 4 and maximum 13 weeks) versus the same number of previous weeks.
    weeks = min(13, max(4, row['consecutive_weeks_not_passing']))
    since = end-timedelta(days=7*weeks-1); base_from = since-timedelta(days=7*weeks)
    period = t[(t.date >= pd.Timestamp(since)) & (t.date <= pd.Timestamp(end))]
    base = t[(t.date >= pd.Timestamp(base_from)) & (t.date < pd.Timestamp(since))]
    own_p, own_b = period[period.salesperson_id == salesperson_id], base[base.salesperson_id == salesperson_id]
    pairs_p = period[(period.region == region) & (period.salesperson_id != salesperson_id)]
    pairs_b = base[(base.region == region) & (base.salesperson_id != salesperson_id)]
    vp, vb, pp, pb = map(_summary, (own_p, own_b, pairs_p, pairs_b))
    var_pairs_sales = _variation(pp['net_sales_cop'], pb['net_sales_cop'])
    var_pairs_margin = _variation(pp['gross_margin_cop'], pb['gross_margin_cop'])
    region_p = period[period.region == region].net_value.sum(); region_b = base[base.region == region].net_value.sum()
    outside = own_p[own_p.outside_policy]; within = own_p[~own_p.outside_policy]
    first = t[t.salesperson_id == salesperson_id].groupby('customer_id').date.min()
    new = set(first[first >= pd.Timestamp(since)].index)
    new_outside = set(outside.customer_id) & new
    benefit = {
        'weeks_comparadas': weeks, 'start_period': since, 'end_period': end,
        'start_base': base_from, 'end_base': since-timedelta(days=1),
        'complete_base': bool(pd.Timestamp(base_from) >= t.date.min()),
        **{f'{k}_periodo': v for k, v in vp.items()}, **{f'{k}_base': v for k, v in vb.items()},
        'sales_variation_pct': _variation(vp['net_sales_cop'], vb['net_sales_cop']),
        'margin_variation_pct': _variation(vp['gross_margin_cop'], vb['gross_margin_cop']),
        'region_pairs_sales_variation_pct': var_pairs_sales,
        'region_pairs_margin_variation_pct': var_pairs_margin,
        'region_pairs_salespeople': int(pairs_p.salesperson_id.nunique()),
        'sales_difference_vs_pairs_pp': round(_variation(vp['net_sales_cop'], vb['net_sales_cop'])-var_pairs_sales, 1)
            if vb['net_sales_cop'] and var_pairs_sales is not None else None,
        'margin_difference_vs_pairs_pp': round(_variation(vp['gross_margin_cop'], vb['gross_margin_cop'])-var_pairs_margin, 1)
            if vb['gross_margin_cop'] and var_pairs_margin is not None else None,
        'sales_incrementales_vs_pairs_cop': round(vp['net_sales_cop']-vb['net_sales_cop']*(1+var_pairs_sales/100))
            if var_pairs_sales is not None else None,
        'margin_incremental_vs_pairs_cop': round(vp['gross_margin_cop']-vb['gross_margin_cop']*(1+var_pairs_margin/100))
            if var_pairs_margin is not None else None,
        'period_region_share_pct': float(round(100*vp['net_sales_cop']/region_p, 1)) if region_p else None,
        'base_region_share_pct': float(round(100*vb['net_sales_cop']/region_b, 1)) if region_b else None,
        'period_company_share_pct': float(round(100*vp['net_sales_cop']/period.net_value.sum(), 1)) if len(period) else None,
        'lines_outside_period_policy': len(outside),
        'sales_outside_policy_cop': round(float(outside.net_value.sum())),
        'sales_outside_policy_pct': float(round(100*outside.net_value.sum()/vp['net_sales_cop'], 1)) if vp['net_sales_cop'] else None,
        'lines_margin_outside_policy_pct': _summary(outside)['margin_pct'],
        'lines_margin_in_policy_pct': _summary(within)['margin_pct'],
        'period_discount_excess_cop': round(float(outside.excess_cop.sum())),
        'loss_below_period_cost_cop': round(float(outside.loss_below_cost_cop.sum())),
        'period_new_customers': len(new),
        'new_customers_with_discount_outside_policy': len(new_outside),
        'new_customers_sales_outside_policy_cop': round(float(own_p[own_p.customer_id.isin(new_outside)].net_value.sum())),
        'read': 'Comparación descriptiva con los demás vendedores de la región; no prueba que el descuento causara las ventas.'}
    queries.append(evidence('salesperson_benefit', snapshot.cutoff, [benefit], parameters))

    customers = []
    for customer, g in outside.groupby('customer_id'):
        previous = own_b[own_b.customer_id == customer].net_value.sum()
        customers.append({'customer_id': customer, 'segment': g.segment.iloc[0],
                         'cap_without_approval_pct': float(g.cap_without.iloc[0]),
                         'lines_outside_policy': len(g),
                         'max_discount_pct': round(float(g.effective_discount_pct.max()), 1),
                         'sales_outside_policy_cop': round(float(g.net_value.sum())),
                         'margin_outside_policy_pct': _summary(g)['margin_pct'],
                         'discount_excess_cop': round(float(g.excess_cop.sum())),
                         'base_purchases_cop': round(float(previous)),
                         'new_customer': customer in new})
    customers.sort(key=lambda c: -c['discount_excess_cop'])
    queries.append(evidence('customers_outside_policy', snapshot.cutoff, customers[:10], parameters))

    # Same off-list price across several salespeople: possible wrongly loaded price, it does not exempt the control.
    outside_list = period[period.price_outside_list & period.outside_policy]
    pattern = []
    for (sku, price), g in outside_list.groupby(['sku', 'unit_price']):
        if g.salesperson_id.nunique() >= 2 and salesperson_id in set(g.salesperson_id):
            pattern.append({'sku': sku, 'unit_price': float(price), 'current_list': float(g.current_list.iloc[0]),
                           'effective_discount_pct': round(float(g.effective_discount_pct.iloc[0]), 1),
                           'salespeople': ', '.join(sorted(g.salesperson_id.unique())),
                           'num_salespeople': int(g.salesperson_id.nunique()),
                           'regions': ', '.join(sorted(g.region.dropna().unique())),
                           'lines': len(g), 'since': g.date.min().date(), 'until': g.date.max().date()})
    queries.append(evidence('price_common_pattern', snapshot.cutoff, pattern, parameters))
    return queries
