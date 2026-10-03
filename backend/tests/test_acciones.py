from datetime import date, datetime, timezone

import pytest

from agentes.acciones import alternativas_mora, tramo_mora
from contratos.consulta import ConsultaRegistrada


def _consulta(nombre: str, columnas: list[str], filas: list[list]) -> ConsultaRegistrada:
    return ConsultaRegistrada(query_id=f"Q-{nombre}", nombre=nombre, parametros={}, fecha_corte=date(2026, 9, 30),
                              columnas=columnas, filas=filas, sql_hash="0" * 16, ejecutada_en=datetime.now(timezone.utc))


def _consultas(max_dias: int, saldos: dict[str, int], abierto: int, cupo: int) -> dict[str, ConsultaRegistrada]:
    exposicion = _consulta("exposicion_cliente",
                           ["cliente_id", "cupo_cop", "saldo_abierto_cop", "max_dias_vencido"],
                           [["C0496", cupo, abierto, max_dias]])
    antiguedad = _consulta("antiguedad_cartera", ["tramo", "facturas", "saldo_cop"],
                           [[t, 1, s] for t, s in saldos.items()])
    return {c.query_id: c for c in (exposicion, antiguedad)}


@pytest.mark.parametrize("dias,tramo", [(None, None), (0, None), (1, "1_15"), (15, "1_15"), (16, "16_30"),
                                         (30, "16_30"), (31, "31_60"), (60, "31_60"), (61, "mas_60")])
def test_tramos_de_la_politica(dias, tramo):
    assert tramo_mora(dias) == tramo


def test_c0496_al_cierre():
    consultas = _consultas(34, {"1_15": 16_751_386, "16_30": 17_966_411, "31_60": 13_929_947, "al_dia": 40_813_749},
                           abierto=89_461_493, cupo=79_000_000)
    alternativas = alternativas_mora(consultas)
    assert [(a.accion_id, a.impacto_esperado.monto_cop) for a in alternativas] == [
        ("pedidos_solo_contado", 13_929_947), ("revisar_cupo", 10_461_493), ("llamada_acuerdo_pago", 17_966_411)]
    assert alternativas[0].responsable == "Jefe de cartera"
    assert alternativas[0].parametros == {"cliente_id": "C0496"}
    assert alternativas[0].impacto_esperado.query_ids == ["Q-antiguedad_cartera"]


def test_tramo_bajo_no_escala():
    alternativas = alternativas_mora(_consultas(10, {"1_15": 500_000}, abierto=500_000, cupo=1_000_000))
    assert [a.accion_id for a in alternativas] == ["recordatorio_pago"]


def test_tramo_sin_saldo_se_omite():
    alternativas = alternativas_mora(_consultas(20, {"16_30": 300_000}, abierto=300_000, cupo=1_000_000))
    assert [a.accion_id for a in alternativas] == ["llamada_acuerdo_pago"]


def test_sin_mora_no_hay_acciones():
    assert alternativas_mora(_consultas(0, {"al_dia": 900_000}, abierto=900_000, cupo=1_000_000)) == []
