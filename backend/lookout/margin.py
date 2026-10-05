"""Margin detector: one alert per cause (cost rise, off-list price) and the line drop as a symptom.

The policy (OPE-POL-007, COM-POL-002) decides what a cause is and its term; the metricas.yaml rule decides
when a line's margin drops. If an already detected cause explains the drop, no other alert is created: it is noted
in the event log. The cumulative drift and structural minimum reviews go to the Digest, once per month.
"""
from datetime import date, datetime, timezone

from adapters.ids import key_hash
from contracts.alert import (Alert, StatusChange, Confidence, Detector, Entity, Impact, Metric, PolicyRef,
                              AlertType)
from data import margin as m

DETECTOR = Detector(detector_id='margin_control', detector_version='1.0')
PREFIX = {AlertType.erosion_margin: 'MG', AlertType.price_outside_list: 'PL'}
ACTIVE = ('active', 'under_observation')


def alert_id(type: str, episode: str) -> str:
    return f"{PREFIX[AlertType(type)]}-{key_hash(episode)}"


def type_of(episode: str) -> AlertType:
    return AlertType.price_outside_list if m.parts(episode)[0] == 'price' else AlertType.erosion_margin


def cause_alert(episode: str) -> str | None:
    """Margin alert of one cause; None for the discount control one, which has cases per salesperson."""
    return alert_id(type_of(episode), episode) if episode.startswith('margin:') else None


def _num(value, decimals=1) -> str:
    text = f'{value:,.{decimals}f}'.replace(',', '_').replace('.', ',').replace('_', '.')
    return text


def _format_cop(value) -> str:
    return '$ ' + _num(value, 0)


def _q(queries, name):
    return next(q for q in queries if q.name == name)


def _row(query, i=0) -> dict:
    return dict(zip(query.columns, query.rows[i])) if query.rows else {}


def _base(type, episode, entity, title, severity, inbox, impact, confidence, metrics, queries, policies,
          snapshot, now, cause_key, grouped=1, episode_status='active') -> Alert:
    return Alert(alert_id=alert_id(type, episode), type=type, entity=entity, cause_key=cause_key,
                  grouped_alerts=grouped, episode=episode, title=title, severity=severity, inbox=inbox,
                  impact=impact, confidence=confidence, metrics=metrics, evidence_refs=[q.query_id for q in queries],
                  policy_refs=policies, detector=DETECTOR, simulated_date=snapshot.cutoff, status='new',
                  statuses_history=[StatusChange(status='new', actor='lookout', at=now)], created_at=now,
                  data_version=snapshot.version, episode_status=episode_status)


def rise_title(e: dict) -> str:
    rises = {f['rise_pct'] for f in e['rows']}
    percentage = f"{_num(e['max_rise_pct'])}%" if len(rises) == 1 else f"hasta {_num(e['max_rise_pct'])}%"
    base = f"{e['supplier_id']} subió {percentage} el costo de {len(e['skus'])} SKU de {', '.join(e['lines'])}"
    if e['status'] == 'reviewed':
        return f"{base}: la lista ya se revisó; confirmar el cierre"
    if e['status'] == 'overdue':
        return f"{base} y la revisión de precio venció el {e['deadline']:%d/%m} sin ajuste de lista"
    return f"{base} sin ajuste de lista: la revisión de precio vence el {e['deadline']:%d/%m}"


def _rise_alert(snapshot, e: dict, queries, now) -> Alert:
    review, projection = _q(queries, 'supplier_price_review'), _q(queries, 'line_projected_margin')
    r = m.rules(e['rise_date'])
    metrics = [
        Metric(name='max_cost_rise_pct', value=e['max_rise_pct'], unit='%', query_id=review.query_id,
                threshold=f'más de {_num(r.rise_threshold_pct, 0)}%: revisar el precio en {r.business_days_term} días hábiles'),
        Metric(name='affected_skus', value=len(e['skus']), unit='SKU', query_id=review.query_id),
        Metric(name='remaining_business_days', value=e['remaining_business_days'], unit='días hábiles',
                threshold=f"vence el {e['deadline']:%d/%m/%Y}", query_id=review.query_id),
        Metric(name='month_lost_margin_cop', value=e['month_lost_margin_cop'], unit='COP',
                query_id=review.query_id)]
    for i, row in enumerate(projection.rows):
        p = dict(zip(projection.columns, row))
        if p['projected_margin_pct'] is not None:
            metrics.append(Metric(name=f"margen_proyectado_{p['line']}_pct", value=p['projected_margin_pct'],
                                    baseline=p['margin_28d_pct'], unit='%', query_id=projection.query_id,
                                    threshold=f"mínimo {_num(p['min_margin_pct'], 0)}% (OPE-POL-007)"))
    policies = [PolicyRef(code='OPE-POL-007', section='Revisión de precios')]
    if e['sales_below_cost']:
        policies.append(PolicyRef(code='COM-POL-002', section='Prohibiciones'))
    episode = m.rise_episode(e['supplier_id'], e['rise_date'])
    return _base(
        AlertType.erosion_margin, episode,
        Entity(entity_type='supplier', entity_id=e['supplier_id'],
                label=f"Proveedor {e['supplier_id']} · {', '.join(e['lines'])}"),
        rise_title(e), 'critical' if e['status'] == 'overdue' else 'high', 'inbox',
        Impact(amount_cop=e['month_lost_margin_cop'], impact_type='recoverable', formula_id='cost_rise_by_units_30d',
                query_ids=[review.query_id], horizon_days=30, exposure_id=episode,
                assumptions=['Margen mensual que el alza le quita al precio actual, con el ritmo de unidades de los últimos 28 días.',
                           'Volumen constante: no incluye la reacción de la demanda a un cambio de precio.']),
        Confidence(level='high', nature='policy_rule',
                  reason='El alza y la falta de ajuste de la lista son hechos registrados; la pérdida mensual supone volumen constante.'),
        metrics, queries, policies, snapshot, now, f"supplier:{e['supplier_id']}", len(e['skus']),
        'under_observation' if e['status'] == 'reviewed' else 'active')


def _price_alert(snapshot, episode: str, queries, now) -> Alert:
    q = _q(queries, 'price_outside_sku_list')
    p = _row(q)
    active = p['last_active_7_days']
    since = date.fromisoformat(str(p['since'])[:10])
    title = (f"{p['sku']} se facturó a {_format_cop(p['unit_price_cop'])} con lista de {_format_cop(p['current_list_cop'])} "
              f"y sin descuento registrado: {p['lines']} líneas de {p['num_salespeople']} "
              f"{'vendedor' if p['num_salespeople'] == 1 else 'vendedores'} desde el {since:%d/%m}")
    if p['lines_below_cost']:
        title += f"; {p['lines_below_cost']} bajo costo"
    if not active:
        title += '. Sin ventas a ese precio en los últimos 7 días: confirmar el cierre'
    policies = [PolicyRef(code='OPE-POL-007', section='Objetivo')]
    if p['lines_below_cost']:
        policies.append(PolicyRef(code='COM-POL-002', section='Prohibiciones'))
    metrics = [
        Metric(name='lines_outside_list', value=p['lines'], unit='líneas', query_id=q.query_id,
                threshold='precio unitario distinto de la lista vigente sin descuento registrado'),
        Metric(name='num_salespeople', value=p['num_salespeople'], unit='salespeople', query_id=q.query_id,
                threshold='2 o más: posible precio mal cargado'),
        Metric(name='effective_discount_pct', value=p['effective_discount_pct'], unit='%', query_id=q.query_id),
        Metric(name='lines_below_cost', value=p['lines_below_cost'], unit='líneas', query_id=q.query_id,
                threshold='más de 0: requiere aprobación escrita de Gerencia General')]
    return _base(
        AlertType.price_outside_list, episode,
        Entity(entity_type='sku', entity_id=p['sku'], label=f"{p['sku']} · {p['line']}"),
        title, 'high' if p['lines_below_cost'] or p['num_salespeople'] >= 2 else 'medium', 'inbox',
        Impact(amount_cop=p['monthly_leak_cop'], impact_type='at_risk', formula_id='price_leak_outside_list_7d_per_30',
                query_ids=[q.query_id], horizon_days=30, exposure_id=episode,
                assumptions=['Diferencia entre la lista con el descuento registrado y lo facturado, al ritmo de los últimos 7 días.',
                           'No es pérdida neta: no se sabe si esas ventas habrían ocurrido al precio de lista.']),
        Confidence(level='high', nature='policy_rule',
                  reason='El precio facturado difiere de la lista vigente sin descuento registrado; si fue un precio '
                         'mal cargado o una negociación debe verificarse.'),
        metrics, queries, policies, snapshot, now, f"sku:{p['sku']}", 1, 'active' if active else 'under_observation')


def _line_alert(snapshot, episode: str, queries, now) -> Alert:
    class_code = m.parts(episode)[0]
    q = _q(queries, 'kpi_line_margin')
    k = _row(q)
    line = k['line']
    if class_code == 'line':
        title = (f"El margen de {line} cayó {_num(k['drop_pp'], 2)} puntos: {_num(k['margin_7d_pct'], 2)}% en 7 días "
                  f"frente a {_num(k['base_8_windows_pct'], 2)}% de las 8 semanas previas, sin una causa única detectada")
        severity = 'high' if k['margin_7d_pct'] < k['min_margin_pct'] else 'medium'
        impact = Impact(amount_cop=k['month_lost_margin_cop'], impact_type='at_risk',
                          formula_id='drop_pp_by_sales_7d_per_30', query_ids=[q.query_id], horizon_days=30,
                          exposure_id=f'margin:line:{line}',
                          assumptions=['Puntos perdidos aplicados a las ventas de los últimos 7 días, llevados a 30 días.'])
        confidence = Confidence(level='medium', nature='metrics_rule',
                              reason='La caída cumple la regla de metricas.yaml; el puente contable no la atribuye a una causa detectada.')
        inbox = 'inbox'
    else:
        title = (f"El margen de {line} en 28 días ({_num(k['margin_28d_pct'], 2)}%) está bajo el mínimo de "
                  f"{_num(k['min_margin_pct'], 0)}% sin una caída reciente")
        severity, inbox = 'low', 'digest'
        impact = Impact(amount_cop=k['monthly_min_gap_cop'], impact_type='at_risk',
                          formula_id='min_gap_by_sales_28d_per_30', query_ids=[q.query_id], horizon_days=30,
                          exposure_id=f'margin:line:{line}',
                          assumptions=['Puntos que faltan para el mínimo de la línea sobre las ventas de 28 días, llevados a 30 días.'])
        confidence = Confidence(level='medium', nature='policy_rule',
                              reason='Margen agregado de la línea frente al mínimo de OPE-POL-007; es estructural, no una caída nueva.')
    metrics = [Metric(name='drop_pp', value=k['drop_pp'] or 0, unit='points', query_id=q.query_id,
                        threshold='más de 3 puntos frente al promedio de 8 semanas (metricas.yaml)'),
                Metric(name='margin_7d_pct', value=k['margin_7d_pct'], baseline=k['base_8_windows_pct'],
                        unit='%', query_id=q.query_id),
                Metric(name='margin_28d_pct', value=k['margin_28d_pct'], unit='%', query_id=q.query_id,
                        threshold=f"mínimo {_num(k['min_margin_pct'], 0)}% (OPE-POL-007)")]
    return _base(AlertType.erosion_margin, episode, Entity(entity_type='line', entity_id=line, label=f'Línea {line}'),
                 title, severity, inbox, impact, confidence, metrics, queries,
                 [PolicyRef(code='OPE-POL-007', section='Revisión de precios')], snapshot, now, f'line:{line}')


def _drift_alert(snapshot, episode: str, queries, now) -> Alert:
    q = _q(queries, 'drift_line_costs')
    rows = [dict(zip(q.columns, f)) for f in q.rows]
    line = rows[0]['line']
    r = m.rules(snapshot.cutoff)
    below_min = sum(f['list_margin_pct'] < f['min_margin_pct'] for f in rows)
    amount = sum(f['month_lost_margin_cop'] for f in rows)
    title = (f"{len(rows)} SKU de {line} acumulan alzas de costo de más de {_num(r.rise_threshold_pct, 0)}% desde su "
              f"última lista: revisar precios (OPE-POL-007)")
    if below_min:
        title += f"; {below_min} ya con la lista bajo el margen mínimo"
    return _base(
        AlertType.erosion_margin, episode, Entity(entity_type='line', entity_id=line, label=f'Línea {line}'),
        title, 'medium' if below_min else 'low', 'digest',
        Impact(amount_cop=amount, impact_type='recoverable', formula_id='drift_cost_by_units_30d',
                query_ids=[q.query_id], horizon_days=30, exposure_id=f'margin:line:{line}',
                assumptions=['Alza acumulada del costo por las unidades de los últimos 28 días llevadas a 30.',
                           'Lectura acumulada de la regla: costo vigente frente al costo del día de la última lista.']),
        Confidence(level='medium', nature='policy_rule',
                  reason='La política no precisa si el 5% es un salto o un acumulado; esta revisión aplica la lectura acumulada.'),
        [Metric(name='skus_with_drift', value=len(rows), unit='SKU', query_id=q.query_id,
                 threshold=f'costo más de {_num(r.rise_threshold_pct, 0)}% sobre el de la última lista'),
         Metric(name='list_skus_below_min', value=below_min, unit='SKU', query_id=q.query_id)],
        queries, [PolicyRef(code='OPE-POL-007', section='Revisión de precios')], snapshot, now,
        f'line:{line}', len(rows))


def build(snapshot, episode: str, now=None) -> tuple[Alert, list] | None:
    """Alert and evidence of an episode at the cutoff; None if the cause no longer has evidence."""
    now = now or datetime.now(timezone.utc)
    class_code, entity, value = m.parts(episode)
    try:
        queries = m.episode_evidence(snapshot, episode)
    except ValueError:
        return None
    if class_code == 'cost':
        e = next(x for x in m.rises(snapshot) if x['supplier_id'] == entity and str(x['rise_date']) == value)
        return _rise_alert(snapshot, e, queries, now), queries
    if class_code == 'price':
        return _price_alert(snapshot, episode, queries, now), queries
    if class_code == 'drift':
        return _drift_alert(snapshot, episode, queries, now), queries
    return _line_alert(snapshot, episode, queries, now), queries


def _recorded(store, type: str, **data) -> bool:
    """Event already noted since the last restart: the persistent event log survives it."""
    for event in reversed(store.event_log):
        if event.type == 'restarted_simulation':
            return False
        if event.type == type and all(event.data.get(k) == v for k, v in data.items()):
            return True
    return False


def _save(store, alert: Alert, queries) -> None:
    for q in queries:
        store.queries[q.query_id] = q
    store.alerts[alert.alert_id] = alert
    store.record('detected_alert', alert.alert_id, {'type': str(alert.type), 'episode': alert.episode})


def _create(store, snapshot, episode: str, now, new: list[str]) -> Alert | None:
    ident = alert_id(type_of(episode), episode)
    if ident in store.alerts:
        return store.alerts[ident]
    result = build(snapshot, episode, now)
    if result is None:
        return None
    alert, queries = result
    _save(store, alert, queries)
    new.append(ident)
    return alert


def _relate_price(store, alert: Alert, pattern: dict) -> None:
    """The measures for each salesperson stay in the discount control; the cases are linked in both directions."""
    salespeople = set(pattern['salespeople'].split(', '))
    for other in store.alerts.values():
        if (other.type == 'discount_outside_policy' and other.entity.entity_id in salespeople
                and other.simulated_date >= pattern['since']):
            if other.alert_id not in alert.related:
                alert.related = sorted({*alert.related, other.alert_id})
            if alert.alert_id not in other.related:
                other.related = sorted({*other.related, alert.alert_id})


def _observe(store, alert: Alert, title: str, event: str, data: dict) -> None:
    alert.episode_status = 'under_observation'
    alert.title = title
    store.record(event, alert.alert_id, data)


def sweep(store, snapshot) -> list[str]:
    control = m.margin_control(snapshot)
    if control is None:
        return []
    now = datetime.now(timezone.utc)
    new: list[str] = []
    cutoff = snapshot.cutoff

    # Cause 1: cost rise (jump). One alert per supplier and date, with business-day term follow-up.
    for e in control['reviews']:
        episode = m.rise_episode(e['supplier_id'], e['rise_date'])
        ident = alert_id(AlertType.erosion_margin, episode)
        alert = store.alerts.get(ident)
        if alert is None:
            if e['status'] != 'reviewed':
                _create(store, snapshot, episode, now, new)
            continue
        if alert.episode_status != 'active':
            continue
        if e['status'] == 'reviewed':
            _observe(store, alert, rise_title(e), 'recorded_price_review',
                      {'supplier_id': e['supplier_id'], 'rise_date': str(e['rise_date']), 'skus': e['skus']})
        elif e['status'] == 'overdue' and alert.severity != 'critical':
            alert.severity = 'critical'
            alert.title = rise_title(e)
            store.record('overdue_review_term', ident, {'supplier_id': e['supplier_id'],
                              'deadline': str(e['deadline']), 'skus': e['skus']})

    # Cause 3: off-list price. One alert per SKU and price; Discounts keeps the measures per salesperson.
    seen = set()
    for p in control['prices_outside_list']:
        episode = m.price_episode(p['sku'], p['unit_price_cop'])
        ident = alert_id(AlertType.price_outside_list, episode)
        seen.add(ident)
        alert = _create(store, snapshot, episode, now, new)
        if alert is None:
            continue
        if alert.episode_status == 'under_observation' and ident not in new:
            alert.episode_status = 'active'
            store.record('price_outside_reappears_list', ident, {'sku': p['sku'], 'date': str(cutoff)})
        _relate_price(store, alert, p)
    for alert in list(store.alerts.values()):
        if (alert.type == 'price_outside_list' and alert.episode_status == 'active' and alert.alert_id not in seen
                and (alert.episode or '').startswith('margin:price:')):
            _observe(store, alert, f'{alert.entity.entity_id}: sin ventas fuera de lista en los últimos 7 días; '
                      'confirmar el cierre', 'price_outside_list_without_activity', {'sku': alert.entity.entity_id})

    # Symptom: line margin drop (metricas.yaml) attributed with the accounting bridge.
    for line in control['lines']:
        name = line['line']
        active = next((a for a in store.alerts.values() if a.type == 'erosion_margin' and a.episode_status == 'active'
                       and (a.episode or '').startswith(f'margin:line:{name}:')), None)
        if line['status'] == 'drop':
            cause = line['explained_by_episode']
            if cause:
                main = cause_alert(cause)
                main = main if main in store.alerts else None
                if not _recorded(store, 'explained_line_margin', line=name, cause=main or cause):
                    store.record('explained_line_margin', main, {
                        'line': name, 'cause': main or cause, 'drop_pp': float(line['drop_pp']),
                        'explained_part': float(line['explained_part']), 'date': str(cutoff),
                        'causes': [{**c, 'alert_id': a if (a := cause_alert(c['episode'])) in store.alerts else None}
                                   for c in line['explanation_causes']]})
            elif active is None:
                _create(store, snapshot, m.line_episode(name, cutoff), now, new)
            continue
        if active is not None:
            _observe(store, active, f'El margen de {name} ya no cumple la regla de caída; confirmar el cierre',
                      'normalized_line_margin', {'line': name, 'date': str(cutoff)})
        if line['status'] == 'below_min' and not line['explained_by_episode']:
            _monthly(store, snapshot, m.min_episode(name, cutoff), now, new)

    # Cause 2: cumulative drift since the last list. Monthly digest per line.
    for name in sorted({d['line'] for d in control['drift']}):
        _monthly(store, snapshot, m.drift_episode(name, cutoff), now, new)
    return new


def _monthly(store, snapshot, episode: str, now, new: list[str]) -> None:
    """Digest review of the month; the one from the previous month of the same line is closed and replaced."""
    ident = alert_id(AlertType.erosion_margin, episode)
    if ident in store.alerts:
        return
    if _create(store, snapshot, episode, now, new) is None:
        return
    prefix = episode.rsplit(':', 1)[0]+':'
    for alert in store.alerts.values():
        if (alert.alert_id != ident and (alert.episode or '').startswith(prefix) and alert.episode_status in ACTIVE):
            alert.episode_status = 'closed'
            alert.reason_closure = f'Reemplazada por la revisión de {episode.rsplit(":", 1)[1]}'
            alert.date_closure = snapshot.cutoff
