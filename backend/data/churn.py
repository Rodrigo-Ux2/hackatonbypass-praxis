"""Exploratory churn signals, without probability models or causal attribution.

The windows balance weekdays; they are not an annual seasonal adjustment.
The thresholds are documented in docs/escenarios/churn/datos-y-reglas.md.
"""
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from data.customers import decimal, date

DAYS = 28
MIN_ORDERS = 5
LABELS = {'activity_residual': 'actividad residual', 'sales_drop': 'ventas en descenso',
             'frequency_drop': 'compras menos frecuentes', 'ticket_gradual': 'ticket en descenso gradual',
             'line_concentration': 'compras concentradas en una línea',
             'lowest_price_basket': 'canasta de menor precio de referencia'}
LIMITS = ('Umbrales exploratorios no calibrados. Un ciclo anual no confirma estacionalidad. '
           'Segmento, ciudad, proveedor y cancelaciones son atributos sin versiones históricas. '
           'No hay motivos de baja, CRM ni resultados causales de intervenciones.')


def windows(s, cid):
    result = []
    for i in (2, 1, 0):
        end = s.cutoff - timedelta(days=DAYS*i)
        start = end - timedelta(days=DAYS-1)
        orders = [p for p in s.by_customer[cid] if start <= date(p['date']) <= end]
        ids = {p['order_id'] for p in orders}
        ls = [r for r in s.customer_lines[cid] if r['order_id'] in ids]
        sales = sum((decimal(r['net_value']) for r in ls), Decimal(0))
        margin = sum((decimal(r['net_value'])-decimal(r['quantity'])*decimal(r['unit_cost'])
                      for r in ls), Decimal(0))
        complete = max(s.start, date(s.customers[cid]['signup_date'])) <= start
        result.append({'start': start, 'end': end, 'orders': len(ids),
            'sales_cop': round(sales), 'margin_cop': round(margin),
            'ticket_cop': float(sales/len(ids)) if ids else None,
            'different_lines': len({r['line'] for r in ls}),
            'distinct_skus': len({r['sku'] for r in ls}),
            'complete_window': complete,
            'complete_detail': ids == {r['order_id'] for r in ls}})
    return result


def _ratio(current, base):
    return round(float(current/base), 4) if base and current is not None else None


def profile(s, cid):
    key = ('churn_profile', cid)
    if key in s.cache:
        return s.cache[key]
    vs = windows(s, cid)
    old, mean, recent = vs
    sufficient = (all(v['complete_window'] and v['complete_detail'] for v in vs)
                  and min(old['orders'], mean['orders']) >= MIN_ORDERS
                  and s.activity(cid)['sufficient_history'])
    base = (old['sales_cop']+mean['sales_cop'])/2
    base_orders = (old['orders']+mean['orders'])/2
    signals = []
    if sufficient:
        if recent['orders'] > 0 and base > 0 and 0 < recent['sales_cop'] <= base*.25:
            signals.append('activity_residual')
        for field, code, factor in [('sales_cop', 'sales_drop', .8),
                                       ('orders', 'frequency_drop', .8),
                                       ('ticket_cop', 'ticket_gradual', .85)]:
            values = [v[field] for v in vs]
            if (all(x is not None and x > 0 for x in values)
                    and (field != 'ticket_cop' or recent['orders'] >= MIN_ORDERS)
                    and values[1] <= values[0]*factor and values[2] <= values[1]*factor):
                signals.append(code)
        if (recent['orders'] >= MIN_ORDERS and recent['different_lines'] == 1
                and min(old['different_lines'], mean['different_lines']) >= 3):
            signals.append('line_concentration')
    r = {'customer_id': cid, 'history_comparable': sufficient,
         'signals': ', '.join(signals), 'num_signals': len(signals),
         'base_sales_28d_cop': round(base), 'recent_sales_cop': recent['sales_cop'],
         'sales_ratio': _ratio(recent['sales_cop'], base),
         'order_ratio': _ratio(recent['orders'], base_orders),
         'commercial_continuity': bool(sufficient and base > 0
             and recent['sales_cop'] >= base*.8 and recent['orders'] >= base_orders*.8),
         'cause': 'unknown', 'limitations': LIMITS}
    s.cache[key] = r
    return r


def mix(s, cid):
    """Share by sales and migration by orders; do not confuse with total churn."""
    since = s.cutoff-timedelta(days=83)
    boundary = s.cutoff-timedelta(days=28)
    base = [r for r in s.customer_lines[cid] if since <= date(r['date']) <= boundary]
    current = [r for r in s.customer_lines[cid] if date(r['date']) > boundary]
    output = []
    for dim in ('line', 'supplier_id', 'channel', 'salesperson_id'):
        groups = [defaultdict(float), defaultdict(float)]
        lists = [base, current]
        if dim in ('channel', 'salesperson_id'):
            lists = [[p for p in s.by_customer[cid] if since <= date(p['date']) <= boundary],
                      [p for p in s.by_customer[cid] if date(p['date']) > boundary]]
        for cumulative, rows in zip(groups, lists):
            for r in rows:
                cumulative[r.get(dim) or 'without_data'] += (1 if dim in ('channel', 'salesperson_id')
                                                       else float(r['net_value']))
        totals = [sum(g.values()) for g in groups]
        dominant = [max(g, key=g.get) if g else None for g in groups]
        change = (None not in dominant and 'without_data' not in dominant
                  and dominant[0] != dominant[1]
                  and all(g[d]/t >= .6 for g, d, t in zip(groups, dominant, totals)))
        for value in sorted(set(groups[0]) | set(groups[1])):
            shares = [100*g[value]/t if t else None for g, t in zip(groups, totals)]
            output.append({'dimension': dim, 'value': value,
                'base_share_pct': round(shares[0], 2) if shares[0] is not None else None,
                'recent_share_pct': round(shares[1], 2) if shares[1] is not None else None,
                'desaparece': groups[0][value] > 0 and groups[1][value] == 0,
                'dominant_change': bool(change),
                'interpretation': ('Migración interna con continuidad comercial; no demuestra fuga.'
                    if change and dim in ('channel', 'salesperson_id') and profile(s, cid)['commercial_continuity']
                    else 'Cambio de composición; investigar necesidades, precio y disponibilidad.')})
    return output


def prices(s, cid):
    since = s.cutoff-timedelta(days=83)
    boundary = s.cutoff-timedelta(days=28)
    groups = [defaultdict(lambda: [Decimal(0), Decimal(0)]) for _ in range(2)]
    for r in s.customer_lines[cid]:
        if date(r['date']) < since:
            continue
        g = groups[int(date(r['date']) > boundary)][r['sku']]
        g[0] += decimal(r['quantity']); g[1] += decimal(r['net_value'])
    common = {k for k in groups[0].keys() & groups[1].keys()
               if groups[0][k][0] > 0 and groups[1][k][0] > 0}
    totals = [sum((v[1] for v in g.values()), Decimal(0)) for g in groups]
    coverages = [sum((g[k][1] for k in common), Decimal(0))/t if t > 0 else Decimal(0)
                  for g, t in zip(groups, totals)]
    # Same SKUs, same base price: isolates composition from variations of the paid price.
    reference = {k: groups[0][k][1]/groups[0][k][0] for k in common}
    averages = [sum((g[k][0]*reference[k] for k in common), Decimal(0)) /
                sum(g[k][0] for k in common) if common else None for g in groups]
    basket = _ratio(averages[1], averages[0])
    base_cost = sum((groups[1][k][0]*reference[k] for k in common), Decimal(0))
    paid = sum((groups[1][k][1] for k in common), Decimal(0))
    sufficient = (profile(s, cid)['history_comparable'] and windows(s, cid)[-1]['orders'] >= MIN_ORDERS
                  and min(coverages) >= Decimal('.8'))
    return {'customer_id': cid, 'common_sku': len(common),
            'base_coverage_pct': round(float(coverages[0]*100), 2),
            'recent_coverage_pct': round(float(coverages[1]*100), 2),
            'composition_index': basket, 'paid_price_index': _ratio(paid, base_cost),
            'lowest_price_basket': bool(sufficient and basket is not None and basket <= .8),
            'limitation': 'Proxy de canasta por cantidades de SKU comunes; tamaños/unidades heterogéneos, '
                          'sin catálogo de gamas. No demuestra preferencia por menor calidad.'}


def signals(s, cid):
    r = dict(profile(s, cid))
    if prices(s, cid)['lowest_price_basket']:
        r['signals'] = ', '.join(filter(None, [r['signals'], 'lowest_price_basket']))
        r['num_signals'] += 1
    return r


def previous_arrears(s, cid):
    start = s.cutoff-timedelta(days=28)
    output = []
    for cutoff in (start, s.cutoff):
        payments = defaultdict(Decimal)
        for p in s.payments:
            if date(p['payment_date']) <= cutoff:
                payments[p['invoice_id']] += decimal(p['value'])
        overdue = [(f, max(Decimal(0), decimal(f['total_value'])-payments[f['invoice_id']]))
                    for f in s.invoices if f['customer_id'] == cid
                    and date(f['invoice_date']) <= cutoff and date(f['due_date']) < cutoff]
        balance = sum((v for _, v in overdue), Decimal(0))
        output.append({'date': cutoff, 'overdue_balance_cop': round(balance),
            'max_overdue_days': max(((cutoff-date(f['due_date'])).days
                                    for f, v in overdue if v > 0), default=0),
            'interpretation': 'Vencido anterior a la ventana reciente; no demuestra causa ni inicio del deterioro.'
                if cutoff == start and balance > 0 else 'Saldo reconstruido con pagos disponibles a esa fecha.'})
    return output


def _risk(s, cid):
    a = s.activity(cid)
    return bool((a['sufficient_history'] and a['interval_times'] is not None
                 and a['interval_times'] > 3 and a['cv'] is not None and a['cv'] < .5)
                or signals(s, cid)['num_signals'])


def cohorts(s):
    """Same members in both cutoffs; exposure defined before measuring deterioration."""
    key = ('churn_cohorts', '')
    if key in s.cache:
        return s.cache[key]
    from data.customers import Snapshot
    previous = Snapshot(s.cutoff-timedelta(days=28), s.orders, s.lines, list(s.customers.values()))
    # Exposure between D-111 and D-56: before both evaluated windows.
    end = s.cutoff-timedelta(days=56); start = end-timedelta(days=55)
    members = defaultdict(set)
    # Do not exclude whoever stopped buying afterwards: that would artificially reduce the denominator.
    eligible = {cid for cid in previous.customers if profile(previous, cid)['history_comparable']}
    for cid in sorted(eligible):
        ps = [p for p in s.by_customer[cid] if start <= date(p['date']) <= end]
        if not ps:
            continue
        for dim in ('segment', 'city'):
            if value := s.customers[cid].get(dim): members[dim, value].add(cid)
        for p in ps:
            for dim in ('channel', 'salesperson_id'):
                if value := p.get(dim): members[dim, value].add(cid)
        for r in s.customer_lines[cid]:
            if start <= date(r['date']) <= end:
                for dim in ('supplier_id', 'line'):
                    if value := r.get(dim): members[dim, value].add(cid)
    risks = {cid for cid in eligible if _risk(s, cid)}
    previous_items = {cid for cid in eligible if _risk(previous, cid)}
    output = []
    for (dim, value), ids in sorted(members.items()):
        n = len(ids)
        if n < 10:
            continue
        affected = ids & risks; before = ids & previous_items
        rate = len(affected)/n; previous = len(before)/n
        if len(affected) < 3 or rate < .3 or rate-previous < .15-1e-9:
            continue
        rest = eligible-ids
        rest_rate = len(rest & risks)/len(rest) if rest else None
        output.append({'dimension': dim, 'value': value, 'evaluable_customers': n,
            'affected': len(affected), 'previous_affected': len(before),
            'rate_pct': round(rate*100, 2), 'previous_rate_pct': round(previous*100, 2),
            'increase_pp': round((rate-previous)*100, 2),
            'rest_rate_pct': round(rest_rate*100, 2) if rest_rate is not None else None,
            'affected_customers': ', '.join(sorted(affected)),
            'cause': 'unknown',
            'step_next': 'Investigar cronología, clientes afectados y no afectados, precios, suministro y atención; '
                'registrar motivo y seguir si el patrón persiste o se extiende.',
            'limitation': 'Cohortes superpuestas, sin prueba causal ni corrección por múltiples comparaciones. '
                'Coincidencia en ventana común, no bajas confirmadas simultáneas. '+LIMITS})
    s.cache[key] = output
    return output
