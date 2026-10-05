"""Independent comparison of rules and seeds. It never passes labels to the detector."""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from collections import defaultdict
from datetime import date as Date
from pathlib import Path

from data.customers import load_csv, date, VERSION
from data.discounts import weekly_control
from lookout.customers import detect
from lookout.snapshot_arrears import detect as detect_arrears


def evaluate(kit, cutoff):
    s=load_csv(kit,cutoff)
    # Independent oracle: date difference multiplied by n-1, unrounded.
    purchases=defaultdict(list)
    for p in s.orders:
        if p['status']!='Cancelado': purchases[p['customer_id']].append(date(p['date']))
    expected=set(); insufficient=[]
    for cid in s.customers:
        ds=sorted(purchases[cid])
        if len(ds)<10 or ds[0]==ds[-1]:
            insufficient.append(cid)
        elif (cutoff-ds[-1]).days*(len(ds)-1)>3*(ds[-1]-ds[0]).days:
            expected.add(cid)
    alerts=list(detect(s)); arrears=list(detect_arrears(s)); control=weekly_control(s)
    detected={a.entity.entity_id for a in alerts if a.detector.detector_id=='customer_cadence'}
    return {'cutoff':str(cutoff),'formula_version':VERSION,'data_version':s.version,
        'churn_rule':{'expected':sorted(expected),'detected':sorted(detected),
            'missing':sorted(expected-detected),'additional':sorted(detected-expected),
            'insufficient_history':len(insufficient),'matches':expected==detected},
        'exploratorios_churn':[a.entity.entity_id for a in alerts if a.detector.detector_id=='customer_deterioration'],
        'detected_arrears':[a.entity.entity_id for a in arrears],
        'discounts_not_pass':[v['salesperson_id'] for v in control['salespeople'] if v['result']=='NO PASA'] if control else [],
        'commercial_precision':None,
        'interpretation':'Coincidir con la fórmula acredita reglas. Encontrar una entidad sembrada acredita ese escenario sintético. Ninguno mide precisión comercial, recuperación ni causalidad.'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--kit',type=Path,required=True)
    p.add_argument('--cutoffs',nargs='+',type=Date.fromisoformat,default=[Date(2026,6,30),Date(2026,8,31),Date(2026,9,30)])
    p.add_argument('--seeds',nargs='*',type=int,default=[])
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    report={'origin':'kit oficial y generador local sin modificar','suppliers':'sin modelos',
             'official':[evaluate(args.kit,c) for c in args.cutoffs],'alternative':[]}
    for seed in args.seeds:
        # Explicit OUTPUT: it never writes to the kit or over the official dataset.
        with tempfile.TemporaryDirectory(prefix=f'centinela-semilla-{seed}-') as temporary:
            root=Path(temporary); labels=root/'labels.json'
            env={**os.environ,'SEMILLA':str(seed),'SALIDA':str(root/'datos/csv'),
                     'GUARDAR_ESCENARIOS':str(labels)}
            subprocess.run([sys.executable,str(args.kit.resolve()/'generador/generar_dataset.py')],
                env=env,check=True,capture_output=True,text=True)
            evaluations=[evaluate(root,c) for c in args.cutoffs]
            # Read labels only after all detection has finished.
            seeded=json.loads(labels.read_text(encoding='utf-8'))
            for e in evaluations:
                e['seeded_scenarios']={
                    'churn':{'entity':seeded['s5_customer'],'detected':seeded['s5_customer'] in e['churn_rule']['detected']},
                    'arrears':{'entity':seeded['s2_customer'],'detected':seeded['s2_customer'] in e['detected_arrears']},
                    'discounts':{'entity':seeded['s4_salesperson'],'detected':seeded['s4_salesperson'] in e['discounts_not_pass']}}
            report['alternative'].append({'seed':seed,'evaluations':evaluations})
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f'Informe guardado en {args.output}')
    all_items=[*report['official'],*(e for a in report['alternative'] for e in a['evaluations'])]
    return 0 if all(e['churn_rule']['matches'] for e in all_items) else 1


if __name__=='__main__':
    raise SystemExit(main())
