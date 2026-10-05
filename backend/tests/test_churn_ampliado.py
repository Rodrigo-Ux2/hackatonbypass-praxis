"""Contrasting cases: deterioration, continuity, seasonality and collective evidence."""
from datetime import date, timedelta

from agents.research import CustomerEvidence
from agents.retention import retention_alternatives
from data.churn import cohorts, mix, previous_arrears, prices, signals, windows
from data.customers import Snapshot
from core.store import Store
from lookout.customers import sweep, detect

CUTOFF = date(2026, 9, 30)


def build(values=(1000, 1000, 800, 600), customers=1, affected=None, migration=False):
    orders, lines, catalog = [], [], []
    for i in range(customers):
        cid = f'C{i:02}'
        catalog.append({'customer_id': cid, 'signup_date': date(2025, 1, 1),
            'segment': 'Mayoristas', 'city': 'Bogotá', 'salesperson_id': 'V1',
            'credit_limit': 100000, 'term_days': 30})
        for period in range(4):
            value = values[period] if affected is None or i < affected else 1000
            for j in range(14):
                p = {'order_id': f'{cid}-{period}-{j}', 'customer_id': cid,
                     'date': CUTOFF-timedelta(days=111-period*28-j*2),
                     'status': 'Facturado', 'salesperson_id': 'V2' if migration and period == 3 else 'V1',
                     'channel': 'Web' if migration and period == 3 else 'Visita', 'city': 'Bogotá'}
                orders.append(p)
                lines.append({**p, 'sku': 'S1', 'line': 'Hogar', 'supplier_id': 'PR1',
                    'abc_class': 'A', 'quantity': 10, 'unit_price': value/10,
                    'unit_cost': 20, 'net_value': value, 'discount_pct': 0,
                    'special_approval': 'N'})
    return Snapshot(CUTOFF, orders, lines, catalog)


def test_deterioration_while_still_buying_and_equivalent_windows():
    s = build()
    r = signals(s, 'C00')
    assert r['history_comparable']
    assert {'ticket_gradual', 'sales_drop'} <= set(r['signals'].split(', '))
    assert r['sales_ratio'] == .6667
    assert [(v['end']-v['start']).days+1 for v in windows(s, 'C00')] == [28]*3
    alert, = list(detect(s))
    assert alert.inbox == 'digest' and alert.confidence.value is None
    assert alert.detector.detector_id == 'customer_deterioration'


def test_residual_activity_and_internal_migration_are_not_equivalent():
    residual = build((1000, 1000, 1000, 100))
    assert 'activity_residual' in signals(residual, 'C00')['signals']
    migration = build((1000,)*4, migration=True)
    assert not list(detect(migration))
    changes = [r for r in mix(migration, 'C00') if r['dominant_change']]
    assert {r['dimension'] for r in changes} == {'channel', 'salesperson_id'}
    assert all('continuidad comercial' in r['interpretation'] for r in changes)


def test_short_history_missing_detail_and_few_orders_do_not_validate_trend():
    s = build()
    new = {**s.customers['C00'], 'signup_date': CUTOFF-timedelta(days=40)}
    short = Snapshot(CUTOFF, s.orders, s.lines, [new])
    assert not signals(short, 'C00')['num_signals']
    without_detail = Snapshot(CUTOFF, s.orders, s.lines[:-1], list(s.customers.values()))
    assert not signals(without_detail, 'C00')['history_comparable']
    ids = {p['order_id'] for p in s.orders if p['order_id'].endswith(('-0','-1','-2'))}
    scarce = Snapshot(CUTOFF, [p for p in s.orders if p['order_id'] in ids],
                     [r for r in s.lines if r['order_id'] in ids], list(s.customers.values()))
    assert not signals(scarce, 'C00')['num_signals']


def test_arrears_rebuilt_before_later_payments_without_asserting_cause():
    s = build()
    invoice = {'invoice_id': 'F1', 'customer_id': 'C00', 'invoice_date': CUTOFF-timedelta(days=60),
               'due_date': CUTOFF-timedelta(days=40), 'total_value': 1000}
    payments = [{'invoice_id': 'F1', 'payment_date': CUTOFF-timedelta(days=30), 'value': 200},
             {'invoice_id': 'F1', 'payment_date': CUTOFF-timedelta(days=10), 'value': 800}]
    s = Snapshot(CUTOFF, s.orders, s.lines, list(s.customers.values()), [invoice], payments)
    previous, current = previous_arrears(s, 'C00')
    assert previous['overdue_balance_cop'] == 800 and previous['max_overdue_days'] == 12
    assert current['overdue_balance_cop'] == 0
    assert 'no demuestra causa' in previous['interpretation']


def test_cohorts_with_denominator_and_temporal_control_and_minimum_sample():
    s = build(customers=10, affected=3)
    gs = cohorts(s)
    assert {g['dimension'] for g in gs} == {'segment','city','channel','salesperson_id','supplier_id','line'}
    assert all(g['evaluable_customers'] == 10 and g['affected'] == 3 and g['previous_affected'] == 0 for g in gs)
    assert all(g['rate_pct'] == 30 and g['increase_pp'] == 30 and g['cause'] == 'unknown' for g in gs)
    assert not cohorts(build(customers=9, affected=3))
    assert not cohorts(build(customers=10, affected=2))
    assert not cohorts(build(values=(1000,700,490,343),customers=10,affected=3))
    assert s.query('churn_cohorts', 'C00').query_id == s.query('churn_cohorts', 'C01').query_id


def test_cohort_is_not_invented_from_salesperson_migration():
    assert not cohorts(build(values=(1000,)*4, customers=10, migration=True))


def test_whoever_stops_buying_stays_in_the_denominator():
    s = build(customers=10, affected=3)
    def keep(r):
        return r['customer_id'] != 'C03' or r['date'] <= CUTOFF-timedelta(days=56)
    s = Snapshot(CUTOFF, list(filter(keep,s.orders)), list(filter(keep,s.lines)),
                 list(s.customers.values()))
    groups = cohorts(s)
    assert groups
    assert all(g['evaluable_customers'] == 10 and g['affected'] == 4
               and g['previous_affected'] == 1 for g in groups)


def test_oscillation_is_not_labeled_as_sustained_decline():
    s = build((1000,500,1000,500))
    assert not signals(s,'C00')['num_signals']


def test_future_data_does_not_change_churn_evidence():
    s = build(customers=10, affected=3)
    p = {**s.orders[-1], 'order_id': 'FUT', 'date': CUTOFF+timedelta(days=1), 'channel': 'Otro'}
    l = {**s.lines[-1], **p, 'net_value': 999999, 'supplier_id': 'PR99'}
    other = Snapshot(CUTOFF, [*s.orders,p], [*s.lines,l], list(s.customers.values()),
                    payments=[{'invoice_id':'FUT','payment_date':p['date'],'value':9999}])
    for n in ('churn_windows','churn_signals','churn_cohorts','mix_and_migration','basket_prices','previous_arrears'):
        assert s.query(n,'C00').query_id == other.query(n,'C00').query_id


def test_one_order_neither_closes_nor_duplicates_deterioration():
    s = build(); a = Store(examples=False)
    ident, = sweep(a,s)
    p = {**s.orders[-1], 'order_id':'NEW','date':CUTOFF+timedelta(days=1)}
    l = {**s.lines[-1],**p,'net_value':100}
    new = Snapshot(p['date'],[*s.orders,p],[*s.lines,l],list(s.customers.values()))
    assert sweep(a,new) == []
    assert not a.alerts[ident].closed_by_repurchase and len(a.alerts) == 1
    assert all(qid in a.queries for qid in a.alerts[ident].evidence_refs)


def test_research_pattern_without_promises_or_duplicated_money():
    s = build(customers=10, affected=3)
    alert = next(detect(s))
    queries = CustomerEvidence(lambda cutoff:s)(alert,None)
    options = retention_alternatives({q.query_id:q for q in queries})
    pattern = next(o for o in options if o.action_id == 'pattern_research')
    assert pattern.expected_impact.amount_cop is None
    assert pattern.steps[1].depends_of == [pattern.steps[0].step_id]
    assert any('superpuestas' in r for r in pattern.constraints)
    assert all(q.parameters['formula_version'] == 'cliente-metricas-3' for q in queries)


def test_paid_price_is_not_confused_with_cheap_mix():
    s = build()
    r = prices(s,'C00')
    assert r['paid_price_index'] < 1 and r['composition_index'] == 1
    assert not r['lowest_price_basket']


def test_cheapest_basket_and_concentration_are_observable():
    s = build((1000,)*4)
    ls = []
    for r in s.lines:
        recent = r['date'] > CUTOFF-timedelta(days=28)
        for sku, price, units in [('S1',100,1 if recent else 9),('S2',10,9 if recent else 1)]:
            ls.append({**r,'sku':sku,'quantity':units,'net_value':price*units,'unit_price':price})
    mixed = Snapshot(CUTOFF,s.orders,ls,list(s.customers.values()))
    assert prices(mixed,'C00')['lowest_price_basket']
    assert prices(mixed,'C00')['paid_price_index'] == 1
    assert 'lowest_price_basket' in signals(mixed,'C00')['signals']
    concentrated = [{**r,'line': 'Hogar' if r['date'] > CUTOFF-timedelta(days=28)
                    else ['Hogar','Aseo','Bebidas'][i%3]} for i,r in enumerate(s.lines)]
    mix = Snapshot(CUTOFF,s.orders,concentrated,list(s.customers.values()))
    assert 'line_concentration' in signals(mix,'C00')['signals']
