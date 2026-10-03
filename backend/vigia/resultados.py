"""Outcome Monitor: al avanzar el reloj revisa cada alerta ejecutada a 7, 30 y 60 días simulados de la ejecución.

Mora: la alerta se resuelve si el cliente pagó al menos el 90% de lo que tenía vencido el día de la ejecución Y el
detector ya no dispara. Pagar lo viejo mientras sigue atrasándose con lo nuevo no es resolver. A los 60 días, sin
cumplir eso, queda sin resolver. Cada revisión deja una etiqueta de resultado (pagó o no pagó) para aprendizaje.
"""

from collections.abc import Callable
from datetime import date, timedelta

import psycopg

from agentes.acciones import filas
from agentes.consultas import ejecutar
from contratos.alerta import Alerta, Metrica, TipoAlerta
from contratos.api import ResultadoSeguimiento, Seguimiento
from contratos.consulta import ConsultaRegistrada
from vigia.mora import consulta_deteccion, numero, pesos

HORIZONTES = (7, 30, 60)
UMBRAL_RECUPERADO_PCT = 90

Revision = tuple[Seguimiento, list[ConsultaRegistrada]]

# ponytail: una factura cuenta como pagada con cualquier pago; el kit no tiene pagos parciales.
RECUPERACION_MORA = """
WITH pagadas_al_ejecutar AS (
  SELECT DISTINCT factura_id FROM centinela.v_pagos WHERE fecha_pago <= %(ejecucion)s),
objetivo AS (
  SELECT factura_id, valor_total FROM centinela.v_facturas
  WHERE cliente_id = %(cliente_id)s AND fecha_vencimiento < %(ejecucion)s
    AND factura_id NOT IN (SELECT factura_id FROM pagadas_al_ejecutar)),
pagadas AS (SELECT DISTINCT factura_id FROM centinela.v_pagos WHERE fecha_pago <= %(corte)s)
SELECT count(*) AS facturas_vencidas_al_ejecutar,
       count(p.factura_id) AS facturas_pagadas,
       round(coalesce(sum(o.valor_total), 0))::bigint AS monto_vencido_al_ejecutar_cop,
       round(coalesce(sum(o.valor_total) FILTER (WHERE p.factura_id IS NOT NULL), 0))::bigint AS monto_recuperado_cop,
       CASE WHEN coalesce(sum(o.valor_total), 0) = 0 THEN 100
            ELSE round(100 * coalesce(sum(o.valor_total) FILTER (WHERE p.factura_id IS NOT NULL), 0)
                       / sum(o.valor_total), 1) END AS pct_recuperado
FROM objetivo o LEFT JOIN pagadas p USING (factura_id)
"""


def revisar_mora(conexion: psycopg.Connection, alerta: Alerta, ejecucion: date, horizonte: int) -> Revision:
    corte = ejecucion + timedelta(days=horizonte)
    cliente_id = alerta.entidad.entidad_id
    recuperacion = ejecutar(conexion, "recuperacion_mora", RECUPERACION_MORA,
                            {"cliente_id": cliente_id, "ejecucion": ejecucion, "corte": corte})
    deteccion = consulta_deteccion(conexion, cliente_id, corte)
    r = filas(recuperacion)[0]
    d = (filas(deteccion) or [{}])[0]  # sin fila: no hay facturas recientes que comparar, el detector no dispara
    activo = bool(d.get("supera_umbral"))
    pago = r["pct_recuperado"] >= UMBRAL_RECUPERADO_PCT
    if pago and not activo:
        resultado = ResultadoSeguimiento.resuelta
    elif horizonte == HORIZONTES[-1]:
        resultado = ResultadoSeguimiento.sin_resolver
    else:
        resultado = ResultadoSeguimiento.en_curso

    retraso = (f"sigue pagando en {numero(d['mediana_dias_pago_reciente'])} días frente a "
               f"{numero(d['mediana_dias_pago_historica'])} de su histórico" if activo
               else "el retraso ya no supera el umbral frente a su histórico")
    metricas = [
        Metrica(nombre="pct_recuperado", valor=r["pct_recuperado"], unidad="%",
                umbral=f">= {UMBRAL_RECUPERADO_PCT}% de lo vencido al ejecutar", query_id=recuperacion.query_id),
        Metrica(nombre="monto_recuperado", valor=r["monto_recuperado_cop"], linea_base=r["monto_vencido_al_ejecutar_cop"],
                unidad="COP", query_id=recuperacion.query_id),
    ]
    if d:
        metricas.append(Metrica(nombre="mediana_dias_pago", valor=d["mediana_dias_pago_reciente"],
                                linea_base=d["mediana_dias_pago_historica"], unidad="días",
                                umbral="aumento > 50% vs. histórico", query_id=deteccion.query_id))
    seguimiento = Seguimiento(
        horizonte_dias=horizonte, fecha_ejecucion=ejecucion, fecha_revision=corte, resultado=resultado,
        etiqueta="pagó" if pago else "no pagó", problema_activo=activo,
        resumen=(f"A {horizonte} días de la ejecución recuperó {pesos(r['monto_recuperado_cop'])} de "
                 f"{pesos(r['monto_vencido_al_ejecutar_cop'])} vencidos ({numero(r['pct_recuperado'])}%) y {retraso}."),
        metricas=metricas)
    return seguimiento, [recuperacion, deteccion]


VERIFICADORES: dict[TipoAlerta, Callable[[psycopg.Connection, Alerta, date, int], Revision]] = {
    TipoAlerta.mora_creciente: revisar_mora,
}
