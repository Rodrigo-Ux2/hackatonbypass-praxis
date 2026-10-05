"""Out-of-policy discount detector: one alert per salesperson and week that fails the control.

The result comes from COM-POL-002 without a model. The benefit evaluation is done afterwards by the agents
and only accompanies the case that the manager receives.
"""
from datetime import date, datetime, timedelta, timezone

from adapters.ids import key_hash
from contracts.alert import (Alert, StatusChange, Confidence, Detector, Entity, Impact, Metric,
                              PolicyRef)
from data.discounts import weekly_control, salesperson_evidence, closed_week

DETECTOR = Detector(detector_id='discounts_control', detector_version='1.0')


def alert_id(salesperson: str, start: date) -> str:
    return f"D-{key_hash(f'discounts:{salesperson}:{start}')}"


def week_of(alert: Alert) -> date:
    """Sunday that closes the reviewed week; the episode is discounts:<salesperson>:<monday>."""
    return date.fromisoformat(alert.episode.rsplit(':', 1)[-1])+timedelta(days=6)


def _alert(row, control, queries, snapshot, now):
    salesperson = row['salesperson_id']; start = control['start_week']; end = control['end_week']
    episode = f'discounts:{salesperson}:{start}'
    control_q = queries[0]
    title = (f"{salesperson} no pasa el control de descuentos de la semana del {start:%d/%m} al {end:%d/%m}: "
              f"{row['lines_outside_policy']} {'línea' if row['lines_outside_policy'] == 1 else 'líneas'} fuera de política")
    if row['consecutive_weeks_not_passing'] >= 2:
        title += f" ({row['consecutive_weeks_not_passing']} semanas seguidas)"
    references = [PolicyRef(code='COM-POL-002', section=s)
                   for s in ('Topes de descuento por segmento', 'Aprobación especial', 'Monitoreo')]
    if row['lines_below_cost']:
        references.append(PolicyRef(code='COM-POL-002', section='Prohibiciones'))
    metrics = [
        Metric(name='lines_outside_policy', value=row['lines_outside_policy'], unit='líneas',
                threshold='más de 0: no pasa', query_id=control_q.query_id),
        Metric(name='consecutive_weeks_not_passing', value=row['consecutive_weeks_not_passing'], unit='weeks',
                threshold=f"{control['consecutive_weeks_threshold']} o más: pierde la facultad de cotizar sin revisión previa",
                query_id=control_q.query_id),
        Metric(name='max_discount_pct', value=row['max_discount_pct'], unit='%', query_id=control_q.query_id),
        Metric(name='lines_below_cost', value=row['lines_below_cost'], unit='líneas', query_id=control_q.query_id)]
    return Alert(
        alert_id=alert_id(salesperson, start), type='discount_outside_policy',
        entity=Entity(entity_type='salesperson', entity_id=salesperson, label=f"Vendedor {salesperson} · {row['region']}"),
        cause_key=f'salesperson:{salesperson}', episode=episode, title=title,
        severity='high' if row['loses_quote_authority'] or row['lines_below_cost'] else 'medium',
        inbox='inbox',
        impact=Impact(amount_cop=row['discount_excess_cop'], impact_type='at_risk',
                        formula_id='discount_excess_over_week_cap', query_ids=[control_q.query_id], horizon_days=7,
                        assumptions=['Margen cedido por encima del tope aplicable en la semana revisada.',
                                   'No es pérdida neta: no se sabe si la venta habría ocurrido sin ese descuento.'],
                        exposure_id=f'discounts:{salesperson}:{start}'),
        confidence=Confidence(level='high', nature='policy_rule',
                            reason='Cada línea se compara con COM-POL-002; no juzga intención ni beneficio.'),
        metrics=metrics, evidence_refs=[q.query_id for q in queries], policy_refs=references,
        detector=DETECTOR, simulated_date=snapshot.cutoff, status='new',
        statuses_history=[StatusChange(status='new', actor='lookout', at=now)], created_at=now,
        data_version=snapshot.version)


def sweep(store, snapshot) -> list[str]:
    """Reviews the last closed week once. Weeks already reviewed are not recomputed."""
    end = str(closed_week(snapshot.cutoff)[1])
    # Only counts what was reviewed since the last restart: the persistent event log survives it.
    for event in reversed(store.event_log):
        if event.type == 'restarted_simulation':
            break
        if event.type == 'weekly_discounts_control' and event.data.get('end_week') == end:
            return []
    control = weekly_control(snapshot)
    if control is None:
        return []
    new, not_pass = [], []
    now = datetime.now(timezone.utc)
    for row in control['salespeople']:
        if row['result'] == 'PASA':
            continue
        not_pass.append(row['salesperson_id'])
        queries = salesperson_evidence(snapshot, row['salesperson_id'], control['end_week'])
        alert = _alert(row, control, queries, snapshot, now)
        if alert.alert_id in store.alerts:
            continue
        for q in queries:
            store.queries[q.query_id] = q
        alert.related = sorted(a.alert_id for a in store.alerts.values()
                                     if a.type == alert.type and a.entity.entity_id == alert.entity.entity_id)
        store.alerts[alert.alert_id] = alert
        new.append(alert.alert_id)
        store.record('detected_alert', alert.alert_id, {'type': str(alert.type), 'episode': alert.episode})
    store.record('weekly_discounts_control', None, {
        'start_week': str(control['start_week']), 'end_week': end, 'policy': control['policy'],
        'salespeople': len(control['salespeople']), 'not_pass': not_pass})
    return new
