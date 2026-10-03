import os
from datetime import date

import psycopg
import pytest

from agentes.consultas import conectar, consultas_mora
from agentes.riesgo_mora import riesgo_mora
from datos.clientes import cargar_postgres

URL = os.environ.get("DATABASE_URL")


def _disponible() -> bool:
    if not URL:
        return False
    try:
        with psycopg.connect(URL, connect_timeout=3):
            return True
    except psycopg.Error:
        return False


pytestmark = [pytest.mark.db, pytest.mark.skipif(not _disponible(), reason="Postgres con el kit no disponible")]


def _por_nombre(consultas):
    return {c.nombre: [dict(zip(c.columnas, f)) for f in c.filas] for c in consultas}


def test_mora_c0496_al_cierre_coincide_con_lo_verificado():
    with conectar(URL) as conexion:
        datos = _por_nombre(consultas_mora(conexion, "C0496", date(2026, 9, 30)))
    exposicion = datos["exposicion_cliente"][0]
    assert exposicion["max_dias_vencido"] == 34
    assert exposicion["pct_vencido_total"] == 14.1
    assert exposicion["saldo_vencido_cop"] == 48_647_744
    assert exposicion["saldo_abierto_cop"] == 89_461_493
    assert exposicion["cupo_cop"] == 79_000_000
    tendencia = {f["mes"]: f["dias_pago_prom"] for f in datos["tendencia_dias_pago"]}
    assert tendencia["2025-10"] == 29.9 and tendencia["2026-07"] == 65.9
    assert {f["tramo"]: f["saldo_cop"] for f in datos["antiguedad_cartera"]}["31_60"] == 13_929_947


def test_corte_anterior_no_ve_pagos_posteriores():
    with conectar(URL) as conexion:
        datos = _por_nombre(consultas_mora(conexion, "C0496", date(2026, 6, 30)))
    assert max(f["mes"] for f in datos["tendencia_dias_pago"]) <= "2026-06"


def test_consulta_registrada_trae_huella_y_parametros():
    with conectar(URL) as conexion:
        consulta = consultas_mora(conexion, "C0496", date(2026, 9, 30))[0]
    assert len(consulta.sql_hash) == 16
    assert consulta.parametros == {"cliente_id": "C0496", "corte": "2026-09-30"}
    assert consulta.fecha_corte == date(2026, 9, 30)


def test_modelo_de_riesgo_ubica_a_c0496_primero_al_cierre():
    with conectar(URL) as conexion:
        datos = _por_nombre(riesgo_mora(conexion, "C0496", date(2026, 9, 30)))
    riesgo = datos["riesgo_mora_ml"][0]
    assert riesgo["puesto_riesgo"] == 1 and riesgo["auc_validacion"] > 0.8
    assert len(datos["factores_riesgo_ml"]) == 7


def test_dimensiones_churn_desde_vistas_solo_lectura():
    s = cargar_postgres(URL, date(2026,9,30))
    assert all(p.get('canal') for p in s.pedidos)
    assert all(r.get('proveedor_id') and r.get('canal') and r.get('vendedor_id') for r in s.lineas)
    assert s.consulta('senales_churn','C0061').fecha_corte == s.corte
    assert s.consulta('cohortes_churn','C0061').nombre == 'cohortes_churn'
