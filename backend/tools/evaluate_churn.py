"""Reproducible replay without LLM, credentials or changes to the kit."""
import argparse
import json
from collections import Counter
from datetime import date
from pathlib import Path

from data.churn import cohorts, signals
from data.customers import VERSION, load_csv
from lookout.customers import detect


def evaluate(kit, cutoff):
    s = load_csv(kit, cutoff)
    alerts = list(detect(s))
    partial = [a for a in alerts if a.detector.detector_id == 'customer_deterioration']
    return {'cutoff': cutoff.isoformat(), 'formula_version': VERSION, 'data_version': s.version,
        'customers': len(s.customers), 'orders_at_cutoff': len(s.orders),
        'alerts': len(alerts), 'detectors': dict(Counter(a.detector.detector_id for a in alerts)),
        'inbox': [a.entity.entity_id for a in alerts if a.inbox == 'inbox'],
        'digest': sum(a.inbox == 'digest' for a in alerts),
        'signals_in_customers': dict(Counter(x for cid in s.customers
            for x in signals(s, cid)['signals'].split(', ') if x)),
        'new_reviews': [signals(s, a.entity.entity_id) for a in partial],
        'detected_cohorts': cohorts(s),
        'interpretation': 'Resultados exploratorios sobre datos sintéticos. No son bajas confirmadas, '
            'probabilidades calibradas, precisión validada ni causas demostradas. '
            'Sin coincidencias que superen umbrales no se afirma un patrón colectivo.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kit', type=Path, required=True)
    parser.add_argument('--cutoff', type=date.fromisoformat, default=date(2026, 9, 30))
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    text = json.dumps(evaluate(args.kit, args.cutoff), ensure_ascii=False, indent=2)+'\n'
    if args.output:
        args.output.write_text(text, encoding='utf-8')
        print(f'Replay guardado en {args.output}')
    else:
        print(text)
