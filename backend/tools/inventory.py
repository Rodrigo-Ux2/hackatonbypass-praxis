"""Reproducible training and monthly planning without LLM or PO mutations."""
import argparse
import json
from datetime import date
from pathlib import Path

from inventory.data import load_csv
from inventory.model import DemandModel, train
from inventory.planning import build_plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    training = sub.add_parser('train')
    training.add_argument('--target', choices=['orders', 'outflows'], default='orders')
    training.add_argument('--folds', type=int, default=3)
    training.add_argument('--iterations', type=int, default=160)
    plan = sub.add_parser('build_plan')
    plan.add_argument('--output', type=Path, required=True)
    for command in (training, plan):
        command.add_argument('--kit', type=Path, required=True)
        command.add_argument('--cutoff', type=date.fromisoformat, required=True)
        command.add_argument('--months', type=int, default=3)
        command.add_argument('--model', type=Path, default=Path('artifacts/inventory'))
    args = parser.parse_args()
    try:
        if args.command == 'train':
            data = load_csv(args.kit, cutoff=args.cutoff, target=args.target)
            if data.end.date() != args.cutoff:
                raise ValueError('El corte debe tener inventario diario observado')
            print(f'Entrenando con {len(data.daily)} registros diarios hasta {args.cutoff}...', flush=True)
            model, evaluation = train(data, args.months, args.folds, args.iterations)
            model.save(args.model)
            evaluation[['sku', 'warehouse_id', 'origin', 'start', 'end', 'horizon', 'real',
                        'forecast', 'baseline']].to_csv(args.model / 'backtest.csv', index=False)
            report = model.metadata['validation']
            (args.model / 'validation.json').write_text(json.dumps(report, ensure_ascii=False,
                indent=2, allow_nan=False), encoding='utf-8')
            print(json.dumps({'artifact': str(args.model.resolve()), 'model': report['global'],
                'baseline_30d': report['baseline_30d'], 'exceeds_baseline_mae': report['exceeds_baseline_mae']},
                ensure_ascii=False, indent=2))
        else:
            model = DemandModel.load(args.model)
            data = load_csv(args.kit, cutoff=args.cutoff, target=model.metadata['target'])
            forecast = model.forecast(data, args.cutoff, args.months)
            result = build_plan(data, forecast, model.metadata, args.cutoff)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(result.model_dump_json(indent=2), encoding='utf-8')
            print(f'Plan guardado en {args.output.resolve()} ({len(result.results)} series)')
    except (ValueError, FileNotFoundError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
