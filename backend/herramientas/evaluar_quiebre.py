"""Replay diario del control de abastecimiento sobre un kit, sin LLM ni JEV.

Avanza el reloj día a día como la API, con el modelo LightGBM vigente en cada corte (si hay artefactos), y guarda
qué alertas aparecen, cuándo cambian de estado y las opciones de reposición del caso en Bandeja.
"""
import argparse
import json
import os
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from datos import quiebre as q
from datos.clientes import cargar_csv
from plataforma.almacen import Almacen
from vigia import quiebre as vigia

EVENTOS = ('estado_abastecimiento_cambio', 'abastecimiento_normalizado')


def evaluar(kit: Path, desde: date, hasta: date) -> dict:
    os.environ.setdefault('INVENTARIO_KIT_DIR', str(kit))
    almacen = Almacen(None, ejemplos=False)
    creadas, modelos, dia = {}, Counter(), desde
    while dia <= hasta:
        almacen.fecha_simulada = dia
        s = cargar_csv(kit, dia)
        datos, modelo = vigia.cargar_inventario(dia)
        modelos[modelo.metadata['entrenado_hasta'] if modelo else 'promedio_30d'] += 1
        for ident in vigia.barrer(almacen, s, datos, modelo):
            creadas.setdefault(ident, dia)
        dia += timedelta(days=1)
    bandeja = [a for a in almacen.alertas.values() if a.bandeja == 'bandeja']
    opciones = {}
    for a in bandeja:
        sku, bodega, inicio = q.partes(a.episodio)
        s = cargar_csv(kit, inicio)
        datos, modelo = vigia.cargar_inventario(inicio)
        control = q.control_abastecimiento(s, datos, modelo)
        fila = next(f for f in control['filas'] if f['sku'] == sku and f['bodega_id'] == bodega)
        proveedores = q.proveedores_linea(s, datos, fila)
        opciones[a.alert_id] = {'fila': fila, 'proveedores': proveedores, 'opciones': q.opciones(s, datos, fila, proveedores),
                                'salvable': q.salvable(fila, q.opciones(s, datos, fila, proveedores))}
    return {
        'desde': desde.isoformat(), 'hasta': hasta.isoformat(), 'formula_version': q.VERSION,
        'detector': vigia.DETECTOR.model_dump(), 'dias_por_modelo': dict(modelos),
        'bandeja': [{'creada': creadas.get(a.alert_id, '').__str__(), 'alert_id': a.alert_id, 'entidad': a.entidad.entidad_id,
                     'titulo_final': a.titulo, 'severidad_final': str(a.severidad), 'monto_inicial_cop': a.impacto.monto_cop,
                     'estado_episodio_final': a.estado_episodio, 'al_crear': opciones.get(a.alert_id)}
                    for a in sorted(bandeja, key=lambda a: a.episodio)],
        'digest': {'total': sum(a.bandeja == 'digest' for a in almacen.alertas.values()),
                   'por_clase': dict(Counter(a.entidad.etiqueta.rsplit(' ', 1)[-1] for a in almacen.alertas.values()
                                             if a.bandeja == 'digest'))},
        'eventos': [{'tipo': e.tipo, 'alert_id': e.alert_id, **e.datos} for e in almacen.bitacora if e.tipo in EVENTOS],
        'interpretacion': ('Reglas de OPE-POL-007 sobre datos sintéticos. La fecha de quiebre depende de la demanda '
                           'proyectada; el costo de un proveedor alterno es una estimación, no una cotización. La '
                           'probabilidad de éxito de cada opción la da JEV en el análisis, no este replay.')}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kit', type=Path, required=True)
    parser.add_argument('--desde', type=date.fromisoformat, default=date(2026, 6, 1))
    parser.add_argument('--hasta', type=date.fromisoformat, default=date(2026, 9, 30))
    parser.add_argument('--salida', type=Path)
    args = parser.parse_args()
    texto = json.dumps(evaluar(args.kit, args.desde, args.hasta), ensure_ascii=False, indent=2, default=str)+'\n'
    if args.salida:
        args.salida.parent.mkdir(parents=True, exist_ok=True)
        args.salida.write_text(texto, encoding='utf-8')
        print(f'Replay guardado en {args.salida}')
    else:
        print(texto)
