"""Daily replay of the supply control over a kit, without LLM or JEV.

Advances the clock day by day like the API, with the LightGBM model in force at each cutoff (if there are artifacts), and records
which alerts appear, when they change state and the case's replenishment options in the Inbox.
"""
import argparse
import json
import os
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from data import stockout as q
from data.customers import load_csv
from core.store import Store
from lookout import stockout as lookout

EVENTS = ('change_replenishment_status', 'replenishment_normalizado')


def evaluate(kit: Path, since: date, until: date) -> dict:
    os.environ.setdefault('INVENTARIO_KIT_DIR', str(kit))
    store = Store(None, examples=False)
    created, models, day = {}, Counter(), since
    while day <= until:
        store.simulated_date = day
        s = load_csv(kit, day)
        data, model = lookout.load_inventory(day)
        models[model.metadata['trained_until'] if model else 'avg_30d'] += 1
        for ident in lookout.sweep(store, s, data, model):
            created.setdefault(ident, day)
        day += timedelta(days=1)
    inbox = [a for a in store.alerts.values() if a.inbox == 'inbox']
    options = {}
    for a in inbox:
        sku, warehouse, start = q.parts(a.episode)
        s = load_csv(kit, start)
        data, model = lookout.load_inventory(start)
        control = q.replenishment_control(s, data, model)
        row = next(f for f in control['rows'] if f['sku'] == sku and f['warehouse_id'] == warehouse)
        suppliers = q.line_suppliers(s, data, row)
        options[a.alert_id] = {'row': row, 'suppliers': suppliers, 'options': q.options(s, data, row, suppliers),
                                'salvageable': q.salvageable(row, q.options(s, data, row, suppliers))}
    return {
        'since': since.isoformat(), 'until': until.isoformat(), 'formula_version': q.VERSION,
        'detector': lookout.DETECTOR.model_dump(), 'days_by_model': dict(models),
        'inbox': [{'created': created.get(a.alert_id, '').__str__(), 'alert_id': a.alert_id, 'entity': a.entity.entity_id,
                     'final_title': a.title, 'final_severity': str(a.severity), 'initial_amount_cop': a.impact.amount_cop,
                     'final_episode_status': a.episode_status, 'at_create': options.get(a.alert_id)}
                    for a in sorted(inbox, key=lambda a: a.episode)],
        'digest': {'total': sum(a.inbox == 'digest' for a in store.alerts.values()),
                   'by_class_code': dict(Counter(a.entity.label.rsplit(' ', 1)[-1] for a in store.alerts.values()
                                             if a.inbox == 'digest'))},
        'events': [{'type': e.type, 'alert_id': e.alert_id, **e.data} for e in store.event_log if e.type in EVENTS],
        'interpretation': ('Reglas de OPE-POL-007 sobre datos sintéticos. La fecha de quiebre depende de la demanda '
                           'proyectada; el costo de un proveedor alterno es una estimación, no una cotización. La '
                           'probabilidad de éxito de cada opción la da JEV en el análisis, no este replay.')}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kit', type=Path, required=True)
    parser.add_argument('--since', type=date.fromisoformat, default=date(2026, 6, 1))
    parser.add_argument('--until', type=date.fromisoformat, default=date(2026, 9, 30))
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    text = json.dumps(evaluate(args.kit, args.since, args.until), ensure_ascii=False, indent=2, default=str)+'\n'
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding='utf-8')
        print(f'Replay guardado en {args.output}')
    else:
        print(text)
