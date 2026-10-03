"""Entrenamiento reproducible y simulación de pricing sin LLM ni escrituras comerciales."""
import argparse
from datetime import date
import json
import os
from pathlib import Path

from contratos.pricing import SolicitudPricing
from pricing.datos import cargar_csv, cargar_postgres, panel_diario
from pricing.modelo import ModeloDemanda, entrenar
from pricing.optimizador import simular
from pricing.servicio import MODELOS_DEFAULT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='comando',required=True)
    train = sub.add_parser('entrenar')
    train.add_argument('--iteraciones',type=int,default=300)
    train.add_argument('--modelo',type=Path,help='Carpeta de salida; por defecto artifacts/pricing/<corte>')
    precio = sub.add_parser('simular')
    precio.add_argument('--sku',required=True)
    precio.add_argument('--nuevo-costo',required=True,type=float)
    precio.add_argument('--horizonte',type=int,default=28)
    precio.add_argument('--aumento-max-pct',type=float,default=30)
    precio.add_argument('--elasticidad-referencia',type=float,default=2.0)
    precio.add_argument('--modelo',type=Path,default=MODELOS_DEFAULT,
                        help='Artefacto, o carpeta de artefactos de la que se toma el último entrenado hasta el corte')
    for p in (train,precio):
        p.add_argument('--kit',type=Path,help='Si se omite, usa DATABASE_URL y vistas de solo lectura')
        p.add_argument('--corte',type=date.fromisoformat,required=True)
        p.add_argument('--salida',type=Path,help='Reporte JSON; los pesos del modelo se guardan aparte')
    args = parser.parse_args()
    datos = cargar_csv(args.kit,args.corte) if args.kit else cargar_postgres(os.environ['DATABASE_URL'],args.corte)
    panel = panel_diario(datos)
    if args.comando == 'entrenar':
        modelo = entrenar(datos,panel,iteraciones=args.iteraciones)
        modelo.guardar(args.modelo or MODELOS_DEFAULT/str(args.corte))
        resultado = {k:v for k,v in modelo.metadata.items() if k != 'soporte_por_sku'}
    else:
        modelo = ModeloDemanda.para_corte(args.modelo,args.corte)
        resultado = simular(datos,panel,modelo,SolicitudPricing(sku=args.sku,nuevo_costo=args.nuevo_costo,
            fecha_corte=args.corte,horizonte_dias=args.horizonte,aumento_max_pct=args.aumento_max_pct,
            elasticidad_referencia=args.elasticidad_referencia)).model_dump(mode='json')
    texto = json.dumps(resultado,ensure_ascii=False,indent=2,allow_nan=False)+'\n'
    if args.salida:
        args.salida.parent.mkdir(parents=True,exist_ok=True)
        args.salida.write_text(texto,encoding='utf-8')
        print(f'Resultado guardado en {args.salida}')
    else:
        print(texto)


if __name__ == '__main__':
    main()
