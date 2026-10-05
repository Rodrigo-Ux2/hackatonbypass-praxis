"""Sales below the supplier's cost (COM-POL-002: forbidden without written approval from the General Management).

Each sold line with a net value lower than its cost is a loss already invoiced. The cause is classified with the
policy, so as not to blame the salesperson for what they did not do: price below the list, discount over the cap
of the segment, or a list that no longer covers the cost (correct sale, outdated price). The facts of the
report (who, how much, whether it is a lot compared with what that salesperson contributes) are computed here, never in the model.
"""
from datetime import date as Date, timedelta

import pandas as pd

from data.customers import evidence
from data.discounts import TOLERANCE_PP, _lines
from data.discounts import rules as discounts_rules

VERSION = 'ventas-bajo-costo-2'
CONTRIBUTION_DAYS = 30          # window to measure what the salesperson contributes
CLOSURE_DAYS = 7           # days without below-cost sales to consider the episode normalized
SEVERITY = ((5.0, 'high'), (1.0, 'medium'))   # % of the salesperson's 30-day margin; below it, low
CAUSES = {
    'price_outside_list': 'facturó por debajo del precio de lista sin descuento que lo explique',
    'discount_over_cap': 'dio un descuento mayor al tope de su segmento',
    'list_does_not_cover_cost': 'vendió a precio de lista y con descuento permitido: la lista ya no cubre el costo',
    'to_verify': 'registró una venta con pérdida; falta información para determinar la causa',
}
ATTRIBUTABLE = ('price_outside_list', 'discount_over_cap')


def episode(salesperson: str, since: Date) -> str:
    return f'below_cost:{salesperson}:{since}'


def _classified(snapshot) -> pd.DataFrame:
    """Lines invoiced at the cutoff; neither cancellations nor pending orders are realized losses."""
    key = 'below_cost:lines'
    if key in snapshot.cache:
        return snapshot.cache[key]
    t = _lines(snapshot).copy()
    invoiced = {p['order_id'] for p in snapshot.orders if p['status'] == 'Facturado'}
    t = t.loc[t.order_id.isin(invoiced) & (t.quantity > 0)].copy()
    r = discounts_rules(snapshot.cutoff)
    t['cap_pct'] = float('nan')
    if r is not None:
        mark = t.special_approval.astype(str).str.strip().str.upper() == r.mark
        t['cap_pct'] = t.segment.map({k: v[0] for k, v in r.caps.items()}) \
            .where(~mark, t.segment.map({k: v[1] for k, v in r.caps.items()}))
    t['loss_cop'] = (-t.margin_cop).clip(lower=0)
    t['cause'] = None
    low = t.margin_cop < 0
    outside_list = t.unit_price < t.current_list-0.5
    over_cap = t.discount_pct > t.cap_pct+TOLERANCE_PP
    agrees = (t.net_value-t.quantity*t.unit_price*(1-t.discount_pct/100)).abs() <= 0.5
    insufficient_list = ((t.unit_price-t.current_list).abs() <= 0.5) & t.cap_pct.notna() & ~over_cap & agrees
    t.loc[low, 'cause'] = 'to_verify'
    t.loc[low & insufficient_list, 'cause'] = 'list_does_not_cover_cost'
    t.loc[low & over_cap, 'cause'] = 'discount_over_cap'
    t.loc[low & outside_list, 'cause'] = 'price_outside_list'
    snapshot.cache[key] = t
    return t


def day_sales(snapshot, day: Date | None = None) -> pd.DataFrame:
    t = _classified(snapshot)
    day = day or snapshot.cutoff
    return t.loc[t.cause.notna() & (t.date == pd.Timestamp(day))]


def last_sale_below_cost(snapshot, salesperson: str) -> Date | None:
    t = _classified(snapshot)
    own = t.loc[t.cause.notna() & (t.salesperson_id == salesperson)]
    return own.date.max().date() if len(own) else None


def _contribution(t: pd.DataFrame, since: Date, until: Date) -> pd.DataFrame:
    """Sales and gross margin per salesperson in the window, including the lines with a loss."""
    v = t.loc[(t.date >= pd.Timestamp(since)) & (t.date <= pd.Timestamp(until))]
    g = v.groupby('salesperson_id').agg(sales_cop=('net_value', 'sum'), margin_cop=('margin_cop', 'sum'),
                                     region=('region', lambda x: x.mode().iloc[0] if x.notna().any() else None))
    g['margin_pct'] = (100*g.margin_cop/g.sales_cop.where(g.sales_cop != 0)).round(1)
    g['position'] = g.margin_cop.rank(ascending=False, method='min').astype(int)
    return g


def seriousness(percentage: float | None) -> str:
    if percentage is None:
        return 'high'
    return next((name for threshold, name in SEVERITY if percentage >= threshold), 'low')


def facts(snapshot, salesperson: str, since: Date) -> list:
    """Recorded queries of the salesperson's episode: lines of the day, summary and contribution versus their peers."""
    cutoff = snapshot.cutoff
    t = _classified(snapshot)
    today = day_sales(snapshot)
    own_today = today.loc[today.salesperson_id == salesperson]
    if own_today.empty:
        raise ValueError(f'{salesperson} no vendió bajo costo el {cutoff}')
    episode_ = t.loc[t.cause.notna() & (t.salesperson_id == salesperson) & (t.date >= pd.Timestamp(since))]
    contribution = _contribution(t, cutoff-timedelta(days=CONTRIBUTION_DAYS-1), cutoff)
    own = contribution.loc[salesperson] if salesperson in contribution.index else None
    margin_30 = float(own.margin_cop) if own is not None else 0.0
    pct_day = round(100*float(own_today.loss_cop.sum())/margin_30, 2) if margin_30 > 0 else None
    pct_episode = round(100*float(episode_.loss_cop.sum())/margin_30, 2) if margin_30 > 0 else None
    causes = own_today.groupby('cause').loss_cop.sum().sort_values(ascending=False)
    # Same SKU at the same price by other salespeople today: possible wrongly loaded price, not only a personal practice.
    other = set()
    outside = today.loc[today.cause == 'price_outside_list']
    for (sku, price), g in outside.groupby(['sku', outside.unit_price.round()]):
        if salesperson in set(g.salesperson_id):
            other |= set(g.salesperson_id) - {salesperson}
    region = own_today.region.mode().iloc[0] if own_today.region.notna().any() else None
    summary = {
        'salesperson_id': salesperson, 'region': region, 'date': cutoff,
        'day_lines': len(own_today), 'day_loss_cop': round(float(own_today.loss_cop.sum())),
        'below_cost_sales_day_cop': round(float(own_today.net_value.sum())),
        'main_cause': causes.index[0],
        'attributable_lines_at_salesperson': int(own_today.cause.isin(ATTRIBUTABLE).sum()),
        'other_salespeople_same_price': ', '.join(sorted(other)),
        'episode_from': since, 'episode_lines': len(episode_), 'days_with_loss': int(episode_.date.nunique()),
        'episode_loss_cop': round(float(episode_.loss_cop.sum())),
        'sales_30d_cop': round(float(own.sales_cop)) if own is not None else 0,
        'margin_30d_cop': round(margin_30),
        'margin_30d_pct': float(own.margin_pct) if own is not None and pd.notna(own.margin_pct) else None,
        'contribution_from': cutoff-timedelta(days=CONTRIBUTION_DAYS-1), 'contribution_until': cutoff,
        'contribution_days': CONTRIBUTION_DAYS, 'current_policy': discounts_rules(cutoff) is not None,
        'margin_position_30d': int(own.position) if own is not None else None, 'active_salespeople': len(contribution),
        'salesperson_avg_margin_30d_cop': round(float(contribution.margin_cop.mean())) if len(contribution) else 0,
        'day_loss_pct_margin_30d': pct_day, 'episode_loss_pct_margin_30d': pct_episode,
        'seriousness': seriousness(pct_episode)}
    lines = [{'order_id': x.order_id, 'customer_id': x.customer_id, 'segment': x.segment, 'sku': x.sku, 'line': x.line,
               'quantity': float(x.quantity), 'unit_price_cop': float(x.unit_price),
               'current_list_cop': float(x.current_list) if pd.notna(x.current_list) else None,
               'discount_pct': float(x.discount_pct),
               'discount_cap_pct': float(x.cap_pct) if pd.notna(x.cap_pct) else None,
               'unit_cost_cop': float(x.unit_cost), 'net_value_cop': float(x.net_value),
               'loss_cop': round(float(x.loss_cop)), 'cause': x.cause}
              for x in own_today.sort_values('loss_cop', ascending=False).itertuples()]
    pairs = contribution.loc[contribution.region == region] if region else contribution
    pairs_rows = [{'salesperson_id': v, 'sales_30d_cop': round(float(f.sales_cop)), 'margin_30d_cop': round(float(f.margin_cop)),
                    'margin_30d_pct': float(f.margin_pct) if pd.notna(f.margin_pct) else None,
                    'margin_position_30d': int(f.position)}
                   for v, f in pairs.sort_values('margin_cop', ascending=False).iterrows()]
    parameters = {'salesperson_id': salesperson, 'episode_from': str(since), 'data_version': snapshot.version,
                  'formula_version': VERSION}
    return [evidence('summary_below_salesperson_cost', cutoff, [summary], parameters),
            evidence('below_cost_sales_day', cutoff, lines, parameters),
            evidence('region_salespeople_contribution_30d', cutoff, pairs_rows, parameters)]


def parts(episode_: str) -> tuple[str, Date]:
    _, salesperson, since = episode_.split(':')
    return salesperson, Date.fromisoformat(since)
