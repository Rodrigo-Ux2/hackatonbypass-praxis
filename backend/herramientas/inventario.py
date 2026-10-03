"""Entrenamiento reproducible y planificación mensual sin LLM ni mutaciones de las OC."""
import argparse
import json
from datetime import date
from pathlib import Path

from inventario.datos import cargar_csv
from inventario.modelo import ModeloDemanda, entrenar
from inventario.planificacion import planificar


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='comando', required=True)
    entrenamiento = sub.add_parser('entrenar')
    entrenamiento.add_argument('--objetivo', choices=['pedidos', 'salidas'], default='pedidos')
    entrenamiento.add_argument('--folds', type=int, default=3)
    entrenamiento.add_argument('--iteraciones', type=int, default=160)
    plan = sub.add_parser('planificar')
    plan.add_argument('--salida', type=Path, required=True)
    for comando in (entrenamiento, plan):
        comando.add_argument('--kit', type=Path, required=True)
        comando.add_argument('--corte', type=date.fromisoformat, required=True)
        comando.add_argument('--meses', type=int, default=3)
        comando.add_argument('--modelo', type=Path, default=Path('artifacts/inventario'))
    args = parser.parse_args()
    try:
        if args.comando == 'entrenar':
            datos = cargar_csv(args.kit, corte=args.corte, objetivo=args.objetivo)
            if datos.fin.date() != args.corte:
                raise ValueError('El corte debe tener inventario diario observado')
            print(f'Entrenando con {len(datos.diario)} registros diarios hasta {args.corte}...', flush=True)
            modelo, evaluacion = entrenar(datos, args.meses, args.folds, args.iteraciones)
            modelo.guardar(args.modelo)
            evaluacion[['sku', 'bodega_id', 'origen', 'inicio', 'fin', 'horizonte', 'real',
                        'pronostico', 'baseline']].to_csv(args.modelo / 'backtest.csv', index=False)
            reporte = modelo.metadata['validacion']
            (args.modelo / 'validacion.json').write_text(json.dumps(reporte, ensure_ascii=False,
                indent=2, allow_nan=False), encoding='utf-8')
            print(json.dumps({'artefacto': str(args.modelo.resolve()), 'modelo': reporte['global'],
                'baseline_30d': reporte['baseline_30d'], 'supera_baseline_mae': reporte['supera_baseline_mae']},
                ensure_ascii=False, indent=2))
        else:
            modelo = ModeloDemanda.cargar(args.modelo)
            datos = cargar_csv(args.kit, corte=args.corte, objetivo=modelo.metadata['objetivo'])
            pronostico = modelo.pronosticar(datos, args.corte, args.meses)
            resultado = planificar(datos, pronostico, modelo.metadata, args.corte)
            args.salida.parent.mkdir(parents=True, exist_ok=True)
            args.salida.write_text(resultado.model_dump_json(indent=2), encoding='utf-8')
            print(f'Plan guardado en {args.salida.resolve()} ({len(resultado.resultados)} series)')
    except (ValueError, FileNotFoundError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
