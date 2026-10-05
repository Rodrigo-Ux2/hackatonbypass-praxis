"""Stockout detector: one alert per SKU and warehouse while the replenishment episode lasts.

OPE-POL-007 decides what is watched (minimum coverage per class, critical case, delayed order). The projection
of the stock against the next reliable arrival separates the real danger from the unmet minimum that an already
scheduled delivery solves. JEV later validates the danger and evaluates the options within the agent graph.
"""
from datetime import date, datetime, timezone

from adapters.ids import key_hash
from contracts.alert import (Alert, StatusChange, Confidence, Detector, Entity, Impact, Metric, PolicyRef,
                              AlertType)
from data import stockout as q

DETECTOR = Detector(detector_id='replenishment_control', detector_version='1.0')
SEVERITY = {'critical': 'critical', 'in_danger': 'high', 'delayed_po': 'medium', 'below_min': 'low'}
WAREHOUSE = {'BOD-MDE': 'Medellín', 'BOD-BOG': 'Bogotá'}


def alert_id(episode: str) -> str:
    return f"QS-{key_hash(episode)}"


def _day(value) -> str:
    return f'{date.fromisoformat(str(value)[:10]):%d/%m}'


def _num(value, decimals=1) -> str:
    return f'{value:,.{decimals}f}'.replace(',', '_').replace('.', ',').replace('_', '.')


def inbox_of(row: dict, decidable: bool = False) -> str:
    """Manager Inbox if the supplier fails (overdue order), if the case is critical, or if a class A SKU
    is going to run out and some replenishment option avoids or shortens it. The rest is an operational notice in the Digest:
    unmet minimum with on-time delivery (class A: expedite; class B: reorder point) or a gap that
    no option manages to cover before the already scheduled delivery."""
    if row['status'] in ('critical', 'delayed_po') or row['overdue_pos']:
        return 'inbox'
    if row['status'] == 'in_danger' and row['abc_class'] == 'A' and decidable:
        return 'inbox'
    return 'digest'


def decidable(snapshot, data, row: dict) -> bool:
    """Some replenishment option arrives before the stockout or reduces the days without stock."""
    if row['status'] != 'in_danger' or row['abc_class'] != 'A':
        return False
    options = q.options(snapshot, data, row, q.line_suppliers(snapshot, data, row))
    return q.salvageable(row, options) in ('salvageable', 'salvageable_partially')


def title(f: dict) -> str:
    base = f"{f['sku']} en {WAREHOUSE.get(f['warehouse_id'], f['warehouse_id'])}"
    arrival = f"la próxima entrega llega el {_day(f['next_arrival'])}" if f['next_arrival'] else 'no hay otra entrega programada'
    if f['status'] == 'critical':
        return (f"{base}: cobertura de {_num(f['coverage_days'])} días con {f['dispatch_pending_units']} unidades "
                f"pendientes de despacho; caso crítico de OPE-POL-007")
    if f['status'] == 'in_danger' and f['overdue_po']:
        return (f"{base}: la OC {f['overdue_po']} de {f['supplier_overdue_po']} venció el {_day(f['expected_date_overdue_po'])}; "
                f"el stock alcanza hasta el {_day(f['estimated_stockout_date'])} y {arrival}")
    if f['status'] == 'in_danger':
        return (f"{base}: cobertura de {_num(f['coverage_days'])} días (mínimo {f['min_coverage_days']}); el stock "
                f"alcanza hasta el {_day(f['estimated_stockout_date'])} y {arrival}")
    if f['status'] == 'delayed_po':
        return (f"{base}: la OC {f['overdue_po']} de {f['supplier_overdue_po']} venció el {_day(f['expected_date_overdue_po'])}; "
                f"el stock cubre hasta la entrega del {_day(f['next_arrival'])}" if f['next_arrival'] else
                f"{base}: la OC {f['overdue_po']} de {f['supplier_overdue_po']} venció el {_day(f['expected_date_overdue_po'])}")
    return (f"{base}: cobertura de {_num(f['coverage_days'])} días bajo el mínimo de {f['min_coverage_days']} "
            f"(clase {f['abc_class']}); {arrival} antes del quiebre")


def build(snapshot, data, model, episode: str, control: dict | None = None, now=None) -> tuple[Alert, list] | None:
    """Alert and evidence of an episode at the cutoff; None if the SKU is no longer abnormal."""
    sku, warehouse, _ = q.parts(episode)
    try:
        queries = q.sku_evidence(snapshot, data, model, sku, warehouse, control)
    except ValueError:
        return None
    now = now or datetime.now(timezone.utc)
    summary = next(c for c in queries if c.name == 'sku_replenishment')
    f = dict(zip(summary.columns, summary.rows[0]))
    policies = [PolicyRef(code='OPE-POL-007', section='Cobertura mínima')]
    if f['overdue_pos']:
        policies.append(PolicyRef(code='OPE-POL-007', section='Proveedores'))
    metrics = [Metric(name='coverage_days', value=f['coverage_days'] or 0, unit='días', query_id=summary.query_id,
                        threshold=f"mínimo {f['min_coverage_days']} días para clase {f['abc_class']} (OPE-POL-007)"),
                Metric(name='days_without_stock_without_action', value=f['days_without_stock_without_action'], unit='días',
                        query_id=summary.query_id, threshold=f"en los próximos {f['horizon_days']} días"),
                Metric(name='overdue_pos', value=f['overdue_pos'], unit='órdenes', query_id=summary.query_id,
                        threshold='más de 0: contactar al proveedor el mismo día (OPE-POL-007)')]
    if f['days_until_stockout'] is not None:
        metrics.insert(1, Metric(name='days_until_stockout', value=f['days_until_stockout'], unit='días',
                                   query_id=summary.query_id))
    alert = Alert(
        alert_id=alert_id(episode), type=AlertType.stockout_stock,
        entity=Entity(entity_type='warehouse_sku', entity_id=f"{sku}:{warehouse}",
                        label=f"{sku} · {WAREHOUSE.get(warehouse, warehouse)} · {f['line']} clase {f['abc_class']}"),
        cause_key=f"warehouse_sku:{sku}:{warehouse}", episode=episode, title=title(f), severity=SEVERITY[f['status']],
        inbox=inbox_of(f, f['salvageable'] in ('salvageable', 'salvageable_partially')),
        impact=Impact(amount_cop=f['sales_in_risk_cop'] or None, impact_type='at_risk',
                        formula_id='days_without_stock_by_projected_demand_by_net_price', query_ids=[summary.query_id],
                        horizon_days=f['horizon_days'], exposure_id=f'stockout:{sku}:{warehouse}',
                        assumptions=['Ventas de los días sin existencias dentro del horizonte, con la demanda proyectada y el '
                                   'precio neto de 28 días.', 'Una orden vencida no cuenta como suministro hasta que se confirme.']),
        confidence=Confidence(level='high' if f['overdue_pos'] or f['status'] == 'critical' else 'medium',
                            nature='policy_rule',
                            reason='Cobertura y orden vencida son hechos al corte; la fecha de quiebre depende de la demanda proyectada.'),
        metrics=metrics, evidence_refs=[c.query_id for c in queries], policy_refs=policies, detector=DETECTOR,
        simulated_date=snapshot.cutoff, status='new', statuses_history=[StatusChange(status='new', actor='lookout', at=now)],
        created_at=now, data_version=snapshot.version)
    return alert, queries


def load_inventory(cutoff):
    """Inventory data and model in force at the cutoff; without a configured kit the control does not run."""
    from inventory.service import load_model, data_at_cutoff
    try:
        model = load_model(cutoff)
    except (FileNotFoundError, ValueError):
        model = None
    try:
        data = data_at_cutoff(cutoff, model.metadata['target'] if model else 'orders')
    except FileNotFoundError:
        return None, None
    return data, model


def sweep(store, snapshot, data=None, model=None) -> list[str]:
    if data is None:
        data, model = load_inventory(snapshot.cutoff)
        if data is None:
            return []
    control = q.replenishment_control(snapshot, data, model)
    if control is None:
        return []
    now = datetime.now(timezone.utc)
    new: list[str] = []
    seen = set()
    for f in control['rows']:
        key = f"{f['sku']}:{f['warehouse_id']}"
        if f['abc_class'] == 'C' and f['status'] in ('below_min', 'in_danger') and not f['overdue_pos']:
            continue  # OPE-POL-007: class C without automatic action; the overdue order and the critical case are alerted
        seen.add(key)
        active = next((a for a in store.alerts.values() if a.type == 'stockout_stock' and a.episode_status == 'active'
                       and a.entity.entity_id == key), None)
        if active is None:
            result = build(snapshot, data, model, q.episode(f['sku'], f['warehouse_id'], snapshot.cutoff), control, now)
            if result:
                alert, queries = result
                for c in queries:
                    store.queries[c.query_id] = c
                store.alerts[alert.alert_id] = alert
                store.record('detected_alert', alert.alert_id, {'type': str(alert.type), 'episode': alert.episode,
                                                                        'replenishment_status': f['status']})
                new.append(alert.alert_id)
            continue
        severity, inbox = SEVERITY[f['status']], inbox_of(f, decidable(snapshot, data, f))
        if active.severity != severity or active.inbox != inbox:
            # The episode continues: its replenishment status changes, not its evidence or its proposal.
            store.record('change_replenishment_status', active.alert_id, {
                'since': str(active.severity), 'to': severity, 'status': f['status'], 'date': str(snapshot.cutoff)})
            rose_to_inbox = active.inbox == 'digest' and inbox == 'inbox' and active.status == 'new'
            active.severity, active.title, active.inbox = severity, title(f), inbox
            if rose_to_inbox:
                new.append(active.alert_id)  # It reaches the inbox: the sweep sends it to analysis.
    for alert in store.alerts.values():
        if alert.type == 'stockout_stock' and alert.episode_status == 'active' and alert.entity.entity_id not in seen:
            alert.episode_status = 'under_observation'
            alert.title = f"{alert.entity.entity_id.replace(':', ' en ')}: cobertura y entregas normalizadas; confirmar el cierre"
            store.record('replenishment_normalizado', alert.alert_id, {'date': str(snapshot.cutoff)})
    return new
