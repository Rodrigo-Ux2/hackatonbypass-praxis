"""Receivables and payments at the cutoff, shared by CSV, PostgreSQL, Lookout and agents."""
from collections import defaultdict
from decimal import Decimal

from data.customers import decimal, evidence, date


def total_receivables(s):
    if ('total_receivables', '') in s.cache:
        return s.cache['total_receivables', '']
    paid = defaultdict(Decimal)
    by_invoice = defaultdict(list)
    for p in s.payments:
        paid[p['invoice_id']] += decimal(p['value'])
        by_invoice[p['invoice_id']].append(p)
    rows = {}
    for cid, c in s.customers.items():
        rows[cid] = dict(customer_id=cid, segment=c['segment'], term_days=int(c['term_days']),
            credit_limit_cop=decimal(c['credit_limit']), open_balance_cop=Decimal(0),
            overdue_balance_cop=Decimal(0), max_overdue_days=0, last_invoice=None,
            buckets=defaultdict(lambda: {'invoices': 0, 'balance_cop': Decimal(0)}), months=defaultdict(list))
    for f in s.invoices:
        cid = f['customer_id']
        if cid not in rows:
            continue
        r = rows[cid]; ff = date(f['invoice_date'])
        r['last_invoice'] = max(r['last_invoice'] or ff, ff)
        balance = max(Decimal(0), decimal(f['total_value'])-paid[f['invoice_id']])
        days = (s.cutoff-date(f['due_date'])).days
        if balance:
            bucket = 'on_time' if days <= 0 else '1_15' if days <= 15 else '16_30' if days <= 30 else '31_60' if days <= 60 else 'over_60'
            r['buckets'][bucket]['balance_cop'] += balance
            r['buckets'][bucket]['invoices'] += 1
            r['open_balance_cop'] += balance
            if days > 0:
                r['overdue_balance_cop'] += balance
                r['max_overdue_days'] = max(r['max_overdue_days'], days)
        # Same semantics as v_dias_pago_mensual: one observation per payment.
        for p in by_invoice[f['invoice_id']]:
            r['months'][ff.strftime('%Y-%m')].append((date(p['payment_date'])-ff).days)
    total = sum(r['overdue_balance_cop'] for r in rows.values())
    for r in rows.values():
        r['pct_total_overdue'] = round(100*float(r['overdue_balance_cop']/total), 1) if total else 0
    s.cache['total_receivables', ''] = rows
    return rows


def metrics(s, cid):
    r = total_receivables(s)[cid]
    # Latest closed invoice month with observed payments versus all the earlier ones.
    months = sorted(m for m in r['months'] if m < s.cutoff.strftime('%Y-%m'))
    recent = months[-1] if months else None
    base = [d for m in months[:-1] for d in r['months'][m]]
    current = r['months'][recent] if recent else []
    avg = sum(base)/len(base) if base else None
    avg_current = sum(current)/len(current) if current else None
    increase = (avg_current/avg-1)*100 if avg and avg_current is not None else None
    return {k: v for k, v in r.items() if k not in ('buckets', 'months')} | {
        'recent_month': recent, 'base_months': ', '.join(months[:-1]),
        'base_payments': len(base), 'recent_payments': len(current),
        'base_payment_days': avg, 'recent_payment_days': avg_current,
        'increase_pct': increase, 'sufficient_history': increase is not None,
        'due_date_alert': r['max_overdue_days'] > 15,
        'credit_limit_alert': r['open_balance_cop'] > r['credit_limit_cop'],
        'deterioration_alert': increase is not None and increase > 50,
        'formula': 'Media por pago, agrupada por mes de factura; último mes cerrado observado / media de pagos de meses anteriores - 1.',
        'limitation': 'Pagos observados al corte: los impagos no entran al promedio. Pagos parciales cuentan como observaciones; cupo es foto final.'}


def queries(s, alert):
    cid = alert.entity.entity_id
    r = total_receivables(s)[cid]
    parameters = {'customer_id': cid}
    trends = [{'month': m, 'avg_payment_days': round(sum(ds)/len(ds), 1), 'paid_invoices': len(ds)}
                  for m, ds in sorted(r['months'].items())]
    buckets = [{'bucket': t, **v} for t, v in sorted(r['buckets'].items())]
    exposure = {k: v for k, v in r.items() if k not in ('buckets', 'months')}
    return [evidence(n, s.cutoff, fs, parameters) for n, fs in [
        ('payment_days_trend', trends), ('receivables_aging', buckets),
        ('customer_exposure', [exposure]), ('arrears_rule', [metrics(s, cid)])]]
