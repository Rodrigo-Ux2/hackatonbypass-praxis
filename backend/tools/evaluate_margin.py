"""Daily replay of the margin control over a kit, without LLM or credentials.

Advances the clock day by day like the API: runs the discount control (to link cases) and the margin control,
and records which alerts appear, when, and which line drops were explained by an already detected cause.
"""
import argparse
import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from data import margin as m
from data.customers import load_csv
from core.store import Store
from lookout import discounts as discounts_lookout
from lookout import margin as lookout

EVENTS = ('explained_line_margin', 'overdue_review_term', 'recorded_price_review',
           'price_outside_list_without_activity', 'price_outside_reappears_list', 'normalized_line_margin')


def evaluate(kit: Path, since: date, until: date) -> dict:
    store = Store(None, examples=False)
    created, day = {}, since
    while day <= until:
        store.simulated_date = day
        s = load_csv(kit, day)
        discounts_lookout.sweep(store, s)
        for ident in lookout.sweep(store, s):
            created[ident] = day
        day += timedelta(days=1)
    final = m.margin_control(load_csv(kit, until))
    margin = [a for a in store.alerts.values() if a.alert_id in created]
    return {
        'since': since.isoformat(), 'until': until.isoformat(), 'formula_version': m.VERSION,
        'detector': lookout.DETECTOR.model_dump(),
        'inbox': [{'created': created[a.alert_id].isoformat(), 'alert_id': a.alert_id, 'type': str(a.type),
                     'entity': a.entity.entity_id, 'final_title': a.title, 'final_severity': str(a.severity),
                     'amount_cop': a.impact.amount_cop, 'impact_type': str(a.impact.impact_type),
                     'final_episode_status': a.episode_status,
                     'related': [r for r in a.related if not r.startswith(('MG-', 'PL-'))]}
                    for a in sorted(margin, key=lambda a: created[a.alert_id]) if a.inbox == 'inbox'],
        'digest': {'total': sum(a.inbox == 'digest' for a in margin),
                   'by_class_code': dict(Counter(m.parts(a.episode)[0] for a in margin if a.inbox == 'digest')),
                   'active_at_closure': sorted(f'{m.parts(a.episode)[0]}:{a.entity.entity_id}' for a in margin
                                               if a.inbox == 'digest' and a.episode_status == 'active')},
        'events': [{'type': e.type, 'alert_id': e.alert_id, **e.data} for e in store.event_log if e.type in EVENTS],
        'lines_at_closure': [{k: l[k] for k in ('line', 'status', 'margin_7d_pct', 'base_8_windows_pct', 'drop_pp',
                                               'margin_28d_pct', 'projected_margin_pct', 'min_margin_pct')}
                             for l in final['lines']] if final else [],
        'interpretation': ('Reglas de OPE-POL-007, COM-POL-002 y metricas.yaml sobre datos sintéticos. El puente contable '
                           'es una identidad, no una prueba causal; los montos suponen volumen constante y no son '
                           'pérdidas ni recuperaciones confirmadas.')}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kit', type=Path, required=True)
    parser.add_argument('--since', type=date.fromisoformat, default=date(2026, 6, 1))
    parser.add_argument('--until', type=date.fromisoformat, default=date(2026, 9, 30))
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    text = json.dumps(evaluate(args.kit, args.since, args.until), ensure_ascii=False, indent=2, default=str)+'\n'
    if args.output:
        args.output.write_text(text, encoding='utf-8')
        print(f'Replay guardado en {args.output}')
    else:
        print(text)
