"""Reproducible training and pricing simulation without LLM or commercial writes."""
import argparse
from datetime import date
import json
import os
from pathlib import Path

from contracts.pricing import PricingRequest
from pricing.data import load_csv, load_postgres, daily_panel
from pricing.model import DemandModel, train
from pricing.optimizer import simulate
from pricing.service import DEFAULT_MODELS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command',required=True)
    train_cmd = sub.add_parser('train')
    train_cmd.add_argument('--iterations',type=int,default=300)
    train_cmd.add_argument('--model',type=Path,help='Carpeta de salida; por defecto artifacts/pricing/<corte>')
    price = sub.add_parser('simulate')
    price.add_argument('--sku',required=True)
    price.add_argument('--new-cost',required=True,type=float)
    price.add_argument('--horizon',type=int,default=28)
    price.add_argument('--max-increase-pct',type=float,default=30)
    price.add_argument('--reference-elasticity',type=float,default=2.0)
    price.add_argument('--model',type=Path,default=DEFAULT_MODELS,
                        help='Artefacto, o carpeta de artefactos de la que se toma el último entrenado hasta el corte')
    for p in (train_cmd,price):
        p.add_argument('--kit',type=Path,help='Si se omite, usa DATABASE_URL y vistas de solo lectura')
        p.add_argument('--cutoff',type=date.fromisoformat,required=True)
        p.add_argument('--output',type=Path,help='Reporte JSON; los pesos del modelo se guardan aparte')
    args = parser.parse_args()
    data = load_csv(args.kit,args.cutoff) if args.kit else load_postgres(os.environ['DATABASE_URL'],args.cutoff)
    panel = daily_panel(data)
    if args.command == 'train':
        model = train(data,panel,iterations=args.iterations)
        model.save(args.model or DEFAULT_MODELS/str(args.cutoff))
        result = {k:v for k,v in model.metadata.items() if k != 'support_by_sku'}
    else:
        model = DemandModel.for_cutoff(args.model,args.cutoff)
        result = simulate(data,panel,model,PricingRequest(sku=args.sku,new_cost=args.new_cost,
            cutoff_date=args.cutoff,horizon_days=args.horizon,max_increase_pct=args.max_increase_pct,
            reference_elasticity=args.reference_elasticity)).model_dump(mode='json')
    text = json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n'
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(text,encoding='utf-8')
        print(f'Resultado guardado en {args.output}')
    else:
        print(text)


if __name__ == '__main__':
    main()
