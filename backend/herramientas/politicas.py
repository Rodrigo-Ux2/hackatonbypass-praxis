"""Valida el catálogo o exporta fragmentos por módulo listos para generar embeddings."""
import argparse
import json
import os
from datetime import date
from pathlib import Path

from conocimiento.catalogo import DIRECTORIO_DEFAULT, MODULOS, cargar_catalogo, seleccionar


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('comando', choices=['validar', 'exportar'])
    parser.add_argument('--directorio', type=Path)
    parser.add_argument('--corte', type=date.fromisoformat)
    parser.add_argument('--modulo', choices=MODULOS)
    parser.add_argument('--salida', type=Path)
    args = parser.parse_args()
    try:
        fragmentos = cargar_catalogo(args.directorio)
        if args.comando == 'validar':
            print(json.dumps({'fragmentos': len(fragmentos), 'por_documento': {
                c: sum(f.codigo == c for f in fragmentos) for c in sorted({f.codigo for f in fragmentos})
            }}, ensure_ascii=False, indent=2))
        else:
            if not args.corte or not args.modulo or not args.salida:
                parser.error('exportar requiere --corte, --modulo y --salida')
            filas = seleccionar(fragmentos, args.modulo, args.corte)
            if not filas:
                raise ValueError(f'No hay políticas de {args.modulo} vigentes al {args.corte}')
            origen = Path(args.directorio) if args.directorio else None
            # Una exportación contiene campos derivados y nunca debe sustituir los originales.
            origen = (origen or Path(os.getenv('POLITICAS_DIR') or DIRECTORIO_DEFAULT)).resolve()
            if args.salida.resolve().is_relative_to(origen):
                raise ValueError('La salida debe estar fuera del directorio de políticas originales')
            args.salida.parent.mkdir(parents=True, exist_ok=True)
            args.salida.write_text(''.join(f.model_dump_json() + '\n' for f in filas), encoding='utf-8')
            print(f'{len(filas)} fragmentos exportados a {args.salida.resolve()} (sin embeddings)')
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
