"""Replay reproducible sin LLM, credenciales ni modificaciones al kit."""
import argparse
import json
from collections import Counter
from datetime import date
from pathlib import Path

from datos.churn import cohortes, senales
from datos.clientes import VERSION, cargar_csv
from vigia.clientes import detectar


def evaluar(kit, corte):
    s = cargar_csv(kit, corte)
    alertas = list(detectar(s))
    parciales = [a for a in alertas if a.detector.detector_id == 'deterioro_cliente']
    return {'corte': corte.isoformat(), 'formula_version': VERSION, 'data_version': s.version,
        'clientes': len(s.clientes), 'pedidos_al_corte': len(s.pedidos),
        'alertas': len(alertas), 'detectores': dict(Counter(a.detector.detector_id for a in alertas)),
        'bandeja': [a.entidad.entidad_id for a in alertas if a.bandeja == 'bandeja'],
        'digest': sum(a.bandeja == 'digest' for a in alertas),
        'senales_en_clientes': dict(Counter(x for cid in s.clientes
            for x in senales(s, cid)['senales'].split(', ') if x)),
        'nuevas_revisiones': [senales(s, a.entidad.entidad_id) for a in parciales],
        'cohortes_detectadas': cohortes(s),
        'interpretacion': 'Resultados exploratorios sobre datos sintéticos. No son bajas confirmadas, '
            'probabilidades calibradas, precisión validada ni causas demostradas. '
            'Sin coincidencias que superen umbrales no se afirma un patrón colectivo.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kit', type=Path, required=True)
    parser.add_argument('--corte', type=date.fromisoformat, default=date(2026, 9, 30))
    parser.add_argument('--salida', type=Path)
    args = parser.parse_args()
    texto = json.dumps(evaluar(args.kit, args.corte), ensure_ascii=False, indent=2)+'\n'
    if args.salida:
        args.salida.write_text(texto, encoding='utf-8')
        print(f'Replay guardado en {args.salida}')
    else:
        print(texto)
