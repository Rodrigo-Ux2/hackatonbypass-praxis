"""Efectos en borrador (sandbox) de una alternativa aprobada y verificación de resultado.

El Ejecutor de plataforma escribe estas filas en sus tablas sandbox tras pasar guardrails; nada toca las
tablas del dataset. La clave de idempotencia es alerta + acción (plan, sección 7 paso 8).
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from contratos.alerta import Alerta, TipoAlerta
from contratos.paquete import Alternativa
from precios import detectores
from precios.acciones import CATALOGO
from precios.consultas import Registro


def efectos(alerta: Alerta, alternativa: Alternativa) -> list[dict[str, Any]]:
    accion = CATALOGO[alternativa.accion_id]
    clave = f"{alerta.alert_id}:{alternativa.accion_id}"
    desde = (alerta.fecha_simulada + timedelta(days=1)).isoformat()
    p = alternativa.parametros
    filas: list[dict[str, Any]] = []
    if accion.herramienta in ("precio_lista_borrador", "descuento_maximo_borrador"):
        for x in p.get("precios", []):
            if accion.herramienta == "precio_lista_borrador" and x["precio_nuevo"] != x["precio_actual"]:
                filas.append({"tabla": "precio_lista_borrador", "fila": {
                    "sku": x["sku"], "precio_actual": x["precio_actual"], "precio_nuevo": x["precio_nuevo"],
                    "vigente_desde": desde}})
            for seg, d in x.get("descuento_maximo_pct", {}).items():
                filas.append({"tabla": "descuento_maximo_borrador", "fila": {
                    "sku": x["sku"], "segmento": seg, "descuento_maximo_pct": d, "precio_neto_piso": x["precio_neto_piso"],
                    "vigente_desde": desde}})
    elif accion.herramienta == "revision_vendedor":
        filas.append({"tabla": "revision_vendedor", "fila": {"vendedor_id": p["vendedor_id"], "desde": desde,
                                                             "revisa": accion.responsable}})
    elif accion.herramienta == "regla_cotizador":
        filas.append({"tabla": "regla_cotizador", "fila": {"vendedor_id": p["vendedor_id"], "topes_pct": p["topes_pct"],
                                                           "desde": desde}})
    else:
        filas.append({"tabla": "tarea", "fila": {"responsable": accion.responsable, "descripcion": alternativa.descripcion,
                                                 "parametros": p}})
    for f in filas:
        f.update({"alert_id": alerta.alert_id, "accion_id": alternativa.accion_id, "clave_idempotencia": clave})
    return filas


def sigue_activa(reg: Registro, alerta: Alerta, corte: date) -> bool:
    """Verificación de resultado al avanzar el reloj: ¿el detector sigue viendo la misma causa?

    Con los datos del kit el precio no cambia aunque se apruebe el borrador, así que una alerta de precio
    seguirá activa; la plataforma debe combinar esto con lo que el sandbox dice que se ejecutó."""
    detector = {
        TipoAlerta.alza_costo_sin_ajuste: detectores.alza_costo_proveedor,
        TipoAlerta.descuento_fuera_politica: detectores.descuentos_vendedor,
        TipoAlerta.precio_fuera_lista: detectores.precio_vs_lista,
    }.get(alerta.tipo)
    if detector is None:
        return False
    return any(a.clave_causa == alerta.clave_causa for a in detector(reg, corte))

