"""Immediate notification of below-cost sales: one alert per salesperson while the episode lasts.

It is not a decision flow with agents: it notifies the manager the same day, with a mini report (template at
once; Claude words it afterwards if configured). Every loss reaches the Inbox.
"""
import json
from datetime import date, datetime, timezone

from adapters.ids import key_hash
from agents.actions import rows
from agents.report import template
from contracts.alert import (Alert, StatusChange, Confidence, Detector, Entity, Impact, Metric, PolicyRef,
                              AlertType)
from data import below_cost as b

DETECTOR = Detector(detector_id='sales_below_cost', detector_version='1.1')


def alert_id(episode: str) -> str:
    return f"BC-{key_hash(episode)}"


def _format_cop(v) -> str:
    return '$ ' + f'{v:,.0f}'.replace(',', '.')


def _day(v) -> str:
    return f'{date.fromisoformat(str(v)[:10]):%d/%m}'


def _related(store, salesperson: str, queries) -> list[str]:
    """Cases of the same cause: discounts of the salesperson, off-list price or cost rise of those SKUs."""
    lines = rows(next(q for q in queries if q.name == 'below_cost_sales_day'))
    skus = {x['sku'] for x in lines}
    result = set()
    for a in store.alerts.values():
        if a.type == 'discount_outside_policy' and a.entity.entity_id == salesperson:
            result.add(a.alert_id)
        elif a.type == 'price_outside_list' and a.entity.entity_id in skus:
            result.add(a.alert_id)
        elif a.type == 'erosion_margin' and a.entity.entity_type == 'supplier' and a.episode_status == 'active':
            rise_queries = [store.queries[q] for q in a.evidence_refs if q in store.queries]
            review = next((q for q in rise_queries if q.name == 'supplier_price_review'), None)
            if review and skus & {f['sku'] for f in rows(review)}:
                result.add(a.alert_id)
    return sorted(result)


def build(snapshot, salesperson: str, since: date, now=None) -> tuple[Alert, list]:
    queries = b.facts(snapshot, salesperson, since)
    now = now or datetime.now(timezone.utc)
    summary = queries[0]
    r = rows(summary)[0]
    lines = f"{r['day_lines']} línea" if r['day_lines'] == 1 else f"{r['day_lines']} líneas"
    title = f"{salesperson} vendió bajo costo el {_day(r['date'])}: {lines}, pérdida de {_format_cop(r['day_loss_cop'])}"
    if r['days_with_loss'] > 1:
        title += f"; acumula {_format_cop(r['episode_loss_cop'])} desde el {_day(r['episode_from'])}"
    if r['main_cause'] == 'list_does_not_cover_cost':
        title += ' (la lista no cubre el costo)'
    policies = [PolicyRef(code='COM-POL-002', section='Prohibiciones')] if r['current_policy'] else []
    if r['main_cause'] == 'discount_over_cap':
        policies.append(PolicyRef(code='COM-POL-002', section='Topes de descuento por segmento'))
    if r['current_policy'] and r['main_cause'] in ('list_does_not_cover_cost', 'price_outside_list'):
        policies.append(PolicyRef(code='OPE-POL-007', section='Objetivo'))
    severity = 'high' if r['seriousness'] in ('high', 'medium') else 'medium'
    episode = b.episode(salesperson, since)
    alert = Alert(
        alert_id=alert_id(episode), type=AlertType.sale_below_cost,
        entity=Entity(entity_type='salesperson', entity_id=salesperson, label=f"Vendedor {salesperson}" +
                        (f" · {r['region']}" if r['region'] else '')),
        cause_key=f'salesperson:{salesperson}', episode=episode, title=title, severity=severity,
        inbox='inbox',
        impact=Impact(amount_cop=r['episode_loss_cop'], impact_type='realized_loss', formula_id='sales_loss_below_cost',
                        query_ids=[summary.query_id], exposure_id=episode,
                        assumptions=['Pérdida ya facturada: margen negativo de las líneas vendidas bajo el costo del proveedor.',
                                   'No se asume recuperación; requeriría renegociar o emitir notas.']),
        confidence=Confidence(level='high', nature='accounting_calculation',
                            reason='Valor neto facturado menor que cantidad por costo unitario; causa sujeta a revisión.'),
        metrics=[Metric(name='day_loss_cop', value=r['day_loss_cop'], unit='COP', query_id=summary.query_id),
                  Metric(name='episode_loss_cop', value=r['episode_loss_cop'], unit='COP', query_id=summary.query_id),
                  *([Metric(name='episode_loss_pct_margin_30d', value=r['episode_loss_pct_margin_30d'], unit='%',
                          query_id=summary.query_id, threshold='1% media, 5% alta, frente al margen de 30 días del vendedor'),
                     ] if r['episode_loss_pct_margin_30d'] is not None else []),
                  Metric(name='margin_30d_cop', value=r['margin_30d_cop'], unit='COP', query_id=summary.query_id)],
        evidence_refs=[q.query_id for q in queries], policy_refs=policies, detector=DETECTOR,
        simulated_date=snapshot.cutoff, status='new', statuses_history=[StatusChange(status='new', actor='lookout', at=now)],
        created_at=now, data_version=snapshot.version,
        report=template({q.query_id: q for q in queries}))
    return alert, queries


def _notify(store, alert: Alert, r: dict) -> None:
    data = {'salesperson_id': r['salesperson_id'], 'date': str(r['date']), 'lines': r['day_lines'],
             'day_loss_cop': r['day_loss_cop'], 'episode_loss_cop': r['episode_loss_cop'],
             'seriousness': r['seriousness'], 'cause': r['main_cause']}
    store.record('manager_notification', alert.alert_id, data)
    store.publish('notification', {'alert_id': alert.alert_id, 'title': alert.title, 'inbox': str(alert.inbox), **data})


def sweep(store, snapshot) -> list[str]:
    today = b.day_sales(snapshot)
    new: list[str] = []
    now = datetime.now(timezone.utc)
    for salesperson in sorted(today.salesperson_id.dropna().unique()):
        previous_items = [a for a in store.alerts.values() if a.type == 'sale_below_cost'
                      and a.entity.entity_id == salesperson]
        last = max(previous_items, key=lambda a: (a.simulated_date, a.created_at), default=None)
        # Same-day review: the case is kept and only reopened if its sales changed.
        active = last if last and (last.episode_status == 'active' or last.simulated_date == snapshot.cutoff) else None
        since = b.parts(active.episode)[1] if active else snapshot.cutoff
        alert, queries = build(snapshot, salesperson, since, now)
        if active is not None and active.simulated_date == snapshot.cutoff:
            previous = next((store.queries[q] for q in active.evidence_refs if q in store.queries
                           and store.queries[q].name == 'below_cost_sales_day'), None)
            current = next(q for q in queries if q.name == 'below_cost_sales_day')
            canon = lambda q: sorted(json.dumps(f, sort_keys=True, default=str) for f in rows(q))
            if previous and canon(previous) == canon(current):
                continue
        for q in queries:
            store.queries[q.query_id] = q
        alert.related = _related(store, salesperson, queries)
        if active is None:
            store.alerts[alert.alert_id] = alert
            store.record('detected_alert', alert.alert_id, {'type': str(alert.type), 'episode': alert.episode})
            new.append(alert.alert_id)
        else:
            # New below-cost sale by the same salesperson: the same case is updated, another is not opened.
            for field in ('title', 'severity', 'inbox', 'impact', 'metrics', 'evidence_refs', 'policy_refs',
                          'related', 'simulated_date', 'data_version', 'report'):
                setattr(active, field, getattr(alert, field))
            if active.episode_status == 'closed':
                store.record('notification_reabierta', active.alert_id, {'reason': 'Nuevas ventas o corrección del día'})
            active.episode_status = 'active'
            active.date_closure = active.reason_closure = None
            active.closure_query_ids = []
            alert = active
        _notify(store, alert, rows(queries[0])[0])
    for alert in store.alerts.values():
        if alert.type == 'sale_below_cost' and alert.episode_status == 'active':
            last = b.last_sale_below_cost(snapshot, alert.entity.entity_id)
            if last is None or (snapshot.cutoff-last).days >= b.CLOSURE_DAYS:
                alert.episode_status = 'under_observation'
                store.record('below_cost_sales_ceased', alert.alert_id,
                                  {'last_sale': str(last), 'date': str(snapshot.cutoff)})
    return new
