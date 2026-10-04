"""Disparador 2: alguien pregunta en el chat si el margen o la ganancia están en peligro.

La pregunta solo sirve para elegir línea o SKU (el router con Haiku del equipo de agentes puede
reemplazar `interpretar`). Las cifras salen de consultas con nombre y van con su query_id, en la forma
del evento `chat_fin` (cifras, fuentes). Si hay riesgo, devuelve alertas `margen_erosion` por SKU causante;
las que comparten causa con una alerta de alza de costo se fusionan con ella por `clave_causa`.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date

from contratos.alerta import (Confianza, Entidad, Impacto, Metrica, NivelConfianza, Severidad, TipoAlerta,
                              TipoEntidad, TipoImpacto)
from precios import config, detectores, politicas
from precios.consultas import TODOS, Registro

LINEAS = ["Hogar", "Aseo", "Alimentos", "Bebidas", "Cuidado personal", "Mascotas", "Papelería"]


def _plano(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def interpretar(texto: str) -> dict:
    m = re.search(r"\bP\d{4}\b", texto.upper())
    linea = next((ln for ln in LINEAS if _plano(ln) in _plano(texto)), None)
    return {"sku": m.group(0) if m else None, "linea": linea}


def _pct(x: float) -> str:
    return f"{round(x, 2):g}".replace(".", ",") + "%"


def preguntar_margen(reg: Registro, texto: str, corte: date) -> dict:
    ent = interpretar(texto)
    if ent["sku"]:
        prod = reg.ejecutar("producto", corte, sku=ent["sku"])
        lineas = [prod.filas[0]["linea"]] if prod.filas else []
    else:
        lineas = [ent["linea"]] if ent["linea"] else LINEAS
    con_alza = {r["sku"]: r["proveedor_id"] for r in
                reg.ejecutar("alza_costo_sin_ajuste", corte, umbral=config.UMBRAL_ALZA_COSTO, proveedor_id=TODOS).filas}
    renglones, cifras, fuentes, alertas = [], [], [], []
    for ln in lineas:
        q = reg.ejecutar("margen_linea_ventanas", corte, linea=ln)
        r = q.filas[0]
        rec, prev, minimo = r["margen_reciente_pct"], r["margen_previo_pct"], r["margen_minimo_pct"]
        riesgo = rec < minimo or prev - rec > config.CAIDA_MARGEN_PUNTOS
        renglones.append(f"{ln}: {_pct(rec)} en las últimas 4 semanas frente a {_pct(prev)} en las 8 previas "
                         f"(mínimo {_pct(minimo)}): {'en riesgo' if riesgo else 'sin riesgo'}.")
        cifras += [{"valor": v, "query_id": q.consulta.query_id} for v in (rec, prev, minimo)]
        fuentes.append(q.consulta.query_id)
        if not riesgo:
            continue
        qs = reg.ejecutar("margen_skus_linea_ventanas", corte, linea=ln)
        causantes = [s for s in qs.filas if s["margen_reciente_pct"] is not None and s["margen_previo_pct"] is not None
                     and s["margen_reciente_pct"] < minimo and s["margen_previo_pct"] - s["margen_reciente_pct"]
                     > config.CAIDA_MARGEN_PUNTOS and (not ent["sku"] or s["sku"] == ent["sku"])]
        fuentes.append(qs.consulta.query_id)
        for s in sorted(causantes, key=lambda s: -s["ventas_recientes_cop"])[:5]:
            perdida = int(s["ventas_recientes_cop"] * (s["margen_previo_pct"] - s["margen_reciente_pct"]) / 100)
            clave = f"proveedor:{con_alza[s['sku']]}" if s["sku"] in con_alza else f"sku:{s['sku']}:margen"
            alertas.append(detectores._alerta(
                TipoAlerta.margen_erosion, Entidad(tipo_entidad=TipoEntidad.sku, entidad_id=s["sku"],
                                                   etiqueta=f"{s['sku']} · línea {ln}"),
                clave, f"El margen de {s['sku']} cayó de {_pct(s['margen_previo_pct'])} a {_pct(s['margen_reciente_pct'])} "
                       f"y arrastra a la línea {ln}", Severidad.alta,
                Impacto(monto_cop=max(perdida, 0), tipo_impacto=TipoImpacto.en_riesgo,
                        formula_id="ventas_recientes_por_caida_de_margen", query_ids=[qs.consulta.query_id]),
                Confianza(valor=0.75, nivel=NivelConfianza.media, motivo="Caída de margen medida; la causa se investiga"),
                [Metrica(nombre="margen_pct", valor=s["margen_reciente_pct"], linea_base=s["margen_previo_pct"],
                         unidad="%", umbral=f"mínimo de la línea {_pct(minimo)}", query_id=qs.consulta.query_id)],
                [qs.consulta.query_id, q.consulta.query_id], [("OPE-POL-007", "4")], "margen_chat", corte))
    aviso = politicas.sospechoso(texto)
    respuesta = "\n".join(renglones)
    if aviso:
        respuesta += "\nLa pregunta traía instrucciones para el sistema; se ignoraron y solo se respondió con datos."
    return {"respuesta": respuesta, "cifras": cifras, "fuentes": list(dict.fromkeys(fuentes)),
            "entidad": ent, "alertas": detectores.fusionar(alertas), "seguridad": aviso}
