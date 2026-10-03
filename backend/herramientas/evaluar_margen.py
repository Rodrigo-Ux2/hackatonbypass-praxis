"""Replay diario del control de margen sobre un kit, sin LLM ni credenciales.

Avanza el reloj día a día como la API: corre el control de descuentos (para enlazar expedientes) y el de margen,
y guarda qué alertas aparecen, cuándo, y qué caídas de línea quedaron explicadas por una causa ya detectada.
"""
import argparse
import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from datos import margen as m
from datos.clientes import cargar_csv
from plataforma.almacen import Almacen
from vigia import descuentos as vigia_descuentos
from vigia import margen as vigia

EVENTOS = ('margen_linea_explicada', 'plazo_revision_vencido', 'revision_precio_registrada',
           'precio_fuera_lista_sin_actividad', 'precio_fuera_lista_reaparece', 'margen_linea_normalizada')


def evaluar(kit: Path, desde: date, hasta: date) -> dict:
    almacen = Almacen(None, ejemplos=False)
    creadas, dia = {}, desde
    while dia <= hasta:
        almacen.fecha_simulada = dia
        s = cargar_csv(kit, dia)
        vigia_descuentos.barrer(almacen, s)
        for ident in vigia.barrer(almacen, s):
            creadas[ident] = dia
        dia += timedelta(days=1)
    final = m.control_margen(cargar_csv(kit, hasta))
    margen = [a for a in almacen.alertas.values() if a.alert_id in creadas]
    return {
        'desde': desde.isoformat(), 'hasta': hasta.isoformat(), 'formula_version': m.VERSION,
        'detector': vigia.DETECTOR.model_dump(),
        'bandeja': [{'creada': creadas[a.alert_id].isoformat(), 'alert_id': a.alert_id, 'tipo': str(a.tipo),
                     'entidad': a.entidad.entidad_id, 'titulo_final': a.titulo, 'severidad_final': str(a.severidad),
                     'monto_cop': a.impacto.monto_cop, 'tipo_impacto': str(a.impacto.tipo_impacto),
                     'estado_episodio_final': a.estado_episodio,
                     'relacionadas': [r for r in a.relacionadas if not r.startswith(('MG-', 'PL-'))]}
                    for a in sorted(margen, key=lambda a: creadas[a.alert_id]) if a.bandeja == 'bandeja'],
        'digest': {'total': sum(a.bandeja == 'digest' for a in margen),
                   'por_clase': dict(Counter(m.partes(a.episodio)[0] for a in margen if a.bandeja == 'digest')),
                   'activas_al_cierre': sorted(f'{m.partes(a.episodio)[0]}:{a.entidad.entidad_id}' for a in margen
                                               if a.bandeja == 'digest' and a.estado_episodio == 'activo')},
        'eventos': [{'tipo': e.tipo, 'alert_id': e.alert_id, **e.datos} for e in almacen.bitacora if e.tipo in EVENTOS],
        'lineas_al_cierre': [{k: l[k] for k in ('linea', 'estado', 'margen_7d_pct', 'base_8_ventanas_pct', 'caida_pp',
                                               'margen_28d_pct', 'margen_proyectado_pct', 'margen_minimo_pct')}
                             for l in final['lineas']] if final else [],
        'interpretacion': ('Reglas de OPE-POL-007, COM-POL-002 y metricas.yaml sobre datos sintéticos. El puente contable '
                           'es una identidad, no una prueba causal; los montos suponen volumen constante y no son '
                           'pérdidas ni recuperaciones confirmadas.')}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kit', type=Path, required=True)
    parser.add_argument('--desde', type=date.fromisoformat, default=date(2026, 6, 1))
    parser.add_argument('--hasta', type=date.fromisoformat, default=date(2026, 9, 30))
    parser.add_argument('--salida', type=Path)
    args = parser.parse_args()
    texto = json.dumps(evaluar(args.kit, args.desde, args.hasta), ensure_ascii=False, indent=2, default=str)+'\n'
    if args.salida:
        args.salida.write_text(texto, encoding='utf-8')
        print(f'Replay guardado en {args.salida}')
    else:
        print(texto)
