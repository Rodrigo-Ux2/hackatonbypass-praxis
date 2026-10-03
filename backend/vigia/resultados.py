"""Outcome Monitor: al avanzar el reloj revisa cada alerta ejecutada a 7, 30 y 60 días simulados de la ejecución.

Cartera: la alerta se resuelve si el cliente pagó al menos el 90% de lo que tenía vencido el día de la ejecución Y
el problema que la disparó ya no está (tendencia, tramo de más de 15 días, sobrecupo o concentración, según el tipo).
Pagar lo viejo mientras sigue atrasándose con lo nuevo no es resolver. A los 60 días, sin cumplir eso, queda sin
resolver. Cada revisión deja una etiqueta de resultado (pagó o no pagó) para aprendizaje.
"""

from collections.abc import Callable
from datetime import date, timedelta

import psycopg

from agentes.acciones import filas
from agentes.consultas import ejecutar
from contratos.alerta import Alerta, Metrica, TipoAlerta
from contratos.api import ResultadoSeguimiento, VerificacionResultado
from contratos.consulta import ConsultaRegistrada
from vigia.cartera import ESTADO_CARTERA, UMBRALES as UMBRALES_CARTERA
from vigia.mora import consulta_deteccion, numero, pesos

HORIZONTES = (7, 30, 60)
UMBRAL_RECUPERADO_PCT = 90

Revision = tuple[VerificacionResultado, list[ConsultaRegistrada]]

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


Problema = tuple[bool, str, list[Metrica], ConsultaRegistrada]


def _tendencia(conexion: psycopg.Connection, cliente_id: str, corte: date) -> Problema:
    deteccion = consulta_deteccion(conexion, cliente_id, corte)
    d = (filas(deteccion) or [{}])[0]  # sin fila: no hay facturas recientes que comparar, el detector no dispara
    if not d:
        return False, "el retraso ya no supera el umbral frente a su histórico", [], deteccion
    activo = bool(d["supera_umbral"])
    texto = (f"sigue pagando en {numero(d['mediana_dias_pago_reciente'])} días frente a "
             f"{numero(d['mediana_dias_pago_historica'])} de su histórico" if activo
             else "el retraso ya no supera el umbral frente a su histórico")
    return activo, texto, [Metrica(nombre="mediana_dias_pago", valor=d["mediana_dias_pago_reciente"],
                                   linea_base=d["mediana_dias_pago_historica"], unidad="días",
                                   umbral="aumento > 50% vs. histórico", query_id=deteccion.query_id)], deteccion


def _estado_cartera(conexion: psycopg.Connection, tipo: TipoAlerta, cliente_id: str, corte: date) -> Problema:
    estado = ejecutar(conexion, "estado_cartera", ESTADO_CARTERA, {"corte": corte, "cliente_id": cliente_id})
    e = (filas(estado) or [{}])[0]  # sin fila: no tiene facturas abiertas
    q = estado.query_id
    if tipo == TipoAlerta.sobrecupo:
        activo = bool(e) and e["saldo_abierto_cop"] > e["cupo_cop"]
        texto = (f"su saldo de {pesos(e['saldo_abierto_cop'])} sigue sobre el cupo de {pesos(e['cupo_cop'])}"
                 if activo else "su saldo ya está dentro del cupo")
        metricas = [Metrica(nombre="saldo_abierto", valor=e["saldo_abierto_cop"], linea_base=e["cupo_cop"],
                            unidad="COP", umbral="saldo > cupo", query_id=q)] if e else []
    elif tipo == TipoAlerta.concentracion_cartera:
        activo = bool(e) and (e["pct_vencido_total"] or 0) > UMBRALES_CARTERA.pct_concentracion
        texto = (f"concentra el {numero(e['pct_vencido_total'])}% de la cartera vencida" if activo
                 else "ya no concentra más del 10% de la cartera vencida")
        metricas = [Metrica(nombre="concentracion_cartera", valor=e["pct_vencido_total"] or 0, unidad="%",
                            umbral="> 10% del vencido total", query_id=q)] if e else []
    else:
        activo = bool(e) and (e["max_dias_vencido"] or 0) > UMBRALES_CARTERA.dias_vencido_alerta
        texto = (f"todavía tiene facturas con {e['max_dias_vencido']} días de vencidas" if activo
                 else "ya no tiene facturas con más de 15 días de vencidas")
        metricas = [Metrica(nombre="max_dias_vencido", valor=e["max_dias_vencido"], unidad="días",
                            umbral="> 15 días", query_id=q)] if e else []
    return activo, texto, metricas, estado


def revisar_cartera(conexion: psycopg.Connection, alerta: Alerta, ejecucion: date, horizonte: int) -> Revision:
    corte = ejecucion + timedelta(days=horizonte)
    cliente_id = alerta.entidad.entidad_id
    recuperacion = ejecutar(conexion, "recuperacion_mora", RECUPERACION_MORA,
                            {"cliente_id": cliente_id, "ejecucion": ejecucion, "corte": corte})
    activo, problema, metricas_problema, prueba = (
        _tendencia(conexion, cliente_id, corte) if alerta.tipo == TipoAlerta.mora_creciente
        else _estado_cartera(conexion, alerta.tipo, cliente_id, corte))
    r = filas(recuperacion)[0]
    pago = r["pct_recuperado"] >= UMBRAL_RECUPERADO_PCT
    if pago and not activo:
        resultado = ResultadoSeguimiento.resuelta
    elif horizonte == HORIZONTES[-1]:
        resultado = ResultadoSeguimiento.sin_resolver
    else:
        resultado = ResultadoSeguimiento.en_curso

    metricas = [
        Metrica(nombre="pct_recuperado", valor=r["pct_recuperado"], unidad="%",
                umbral=f">= {UMBRAL_RECUPERADO_PCT}% de lo vencido al ejecutar", query_id=recuperacion.query_id),
        Metrica(nombre="monto_recuperado", valor=r["monto_recuperado_cop"], linea_base=r["monto_vencido_al_ejecutar_cop"],
                unidad="COP", query_id=recuperacion.query_id),
    ]
    metricas += metricas_problema
    seguimiento = VerificacionResultado(
        horizonte_dias=horizonte, fecha_ejecucion=ejecucion, fecha_revision=corte, resultado=resultado,
        etiqueta="pagó" if pago else "no pagó", problema_activo=activo,
        resumen=(f"A {horizonte} días de la ejecución recuperó {pesos(r['monto_recuperado_cop'])} de "
                 f"{pesos(r['monto_vencido_al_ejecutar_cop'])} vencidos ({numero(r['pct_recuperado'])}%) y {problema}."),
        metricas=metricas)
    return seguimiento, [recuperacion, prueba]


VERIFICADORES: dict[TipoAlerta, Callable[[psycopg.Connection, Alerta, date, int], Revision]] = {
    tipo: revisar_cartera for tipo in (TipoAlerta.mora_creciente, TipoAlerta.cartera_vencida, TipoAlerta.sobrecupo,
                                       TipoAlerta.concentracion_cartera)
}
