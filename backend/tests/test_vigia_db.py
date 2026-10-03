import os
from datetime import date, timedelta

import psycopg
import pytest

from agentes.consultas import conectar
from vigia.mora import detectar_mora
from vigia.resultados import revisar_mora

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


def _clientes(corte: date) -> list[str]:
    with conectar(URL) as conexion:
        return [d.clave_causa for d in detectar_mora(conexion, corte)]


def test_al_cierre_solo_detecta_a_c0496_con_alerta_trazable():
    with conectar(URL) as conexion:
        (deteccion,) = detectar_mora(conexion, date(2026, 9, 30))
    alerta = deteccion.armar("A-0100")
    assert alerta.clave_causa == "cliente:C0496" and alerta.severidad == "critica"
    assert alerta.impacto.monto_cop == 48_647_744
    referencias = {m.query_id for m in alerta.metricas} | set(alerta.impacto.query_ids)
    assert referencias <= {c.query_id for c in deteccion.consultas}


def test_antes_del_deterioro_visible_no_detecta_nada():
    assert _clientes(date(2026, 6, 30)) == []


def test_barrido_semanal_sin_falsos_positivos():
    corte, marcados = date(2025, 12, 1), {}
    while corte <= date(2026, 9, 30):
        for clave in _clientes(corte):
            marcados.setdefault(clave, corte)
        corte += timedelta(days=7)
    assert list(marcados) == ["cliente:C0496"]
    assert marcados["cliente:C0496"] <= date(2026, 7, 20)


def test_c0496_paga_lo_vencido_pero_sigue_atrasandose_y_queda_sin_resolver():
    with conectar(URL) as conexion:
        (deteccion,) = detectar_mora(conexion, date(2026, 7, 9))
        alerta = deteccion.armar("A-0100")
        revisiones = {h: revisar_mora(conexion, alerta, date(2026, 7, 9), h)[0] for h in (7, 30, 60)}
    assert revisiones[7].resultado == "en_curso" and revisiones[7].etiqueta == "no pagó"
    pagado = revisiones[30]
    assert pagado.etiqueta == "pagó" and pagado.problema_activo and pagado.resultado == "en_curso"
    assert {m.nombre: m.valor for m in pagado.metricas}["monto_recuperado"] == 24_468_467
    assert revisiones[60].resultado == "sin_resolver"
