"""Motor de impacto de precios (Python, nunca el modelo de lenguaje).

1. Elasticidad precio-demanda por línea: regresión log-log de unidades contra precio neto con efectos
   fijos de SKU, segmento y mes, combinada con un valor a priori (encogimiento bayesiano). El precio
   neto varía por el alza de lista de enero y por los descuentos.
2. Opciones de precio para un SKU con costo nuevo:
     A · ajuste mínimo   : menor precio que devuelve el margen esperado al mínimo de la línea + colchón
     B · trasladar alza  : mismo margen que cuando se fijó el precio vigente
     C · mantener        : sin cambio (referencia para medir el impacto)
     D · escalonado      : el máximo recomendado de una vez, si A lo supera
   Para cada una proyecta unidades, ventas y utilidad bruta mensual.
3. Control de descuentos: con el precio elegido, descuento máximo por segmento que respeta el margen
   mínimo (nunca mayor que el tope de COM-POL-002) y precio neto piso.
"""

from __future__ import annotations

import math
from datetime import date

import numpy as np

from precios import config
from precios.consultas import Registro

FORMULA_ID = "utilidad_mensual_vs_mantener_elasticidad"


def elasticidad_linea(reg: Registro, linea: str, corte: date) -> dict:
    res = reg.ejecutar("ventas_linea_para_elasticidad", corte, max_filas=20, linea=linea)
    filas = [f for f in res.filas if f["cantidad"] > 0 and f["precio_neto"] > 0]
    est, se = float("nan"), float("inf")
    if len(filas) > 200:
        y = np.log([f["cantidad"] for f in filas])
        lp = np.log([f["precio_neto"] for f in filas])
        columnas = [lp, np.ones(len(filas))]
        for clave in ("sku", "segmento", "mes"):
            niveles = sorted({f[clave] for f in filas})[1:]  # el primero queda como referencia
            columnas += [np.array([f[clave] == n for f in filas], dtype=float) for n in niveles]
        X = np.column_stack(columnas)
        beta, *_ = np.linalg.lstsq(X, y, rcond=None)
        resid = y - X @ beta
        gl = max(len(y) - np.linalg.matrix_rank(X), 1)
        cov = np.linalg.pinv(X.T @ X) * (resid @ resid / gl)
        est, se = float(beta[0]), float(math.sqrt(max(cov[0, 0], 0)))
    w_prior = 1 / config.ELASTICIDAD_PRIOR_SD**2
    w_dato = 1 / se**2 if math.isfinite(se) and se > 0 else 0.0
    descartada = math.isfinite(est) and est > 0  # subir precio no aumenta ventas: el dato no es creíble
    if descartada:
        w_dato = 0.0
    post = (config.ELASTICIDAD_PRIOR * w_prior + (est * w_dato if w_dato else 0)) / (w_prior + w_dato)
    return {"linea": linea, "query_id": res.consulta.query_id,
            "estimada_datos": round(est, 3) if math.isfinite(est) else None,
            "error_estandar": round(se, 3) if math.isfinite(se) else None,
            "dato_descartado_por_signo": descartada, "a_priori": config.ELASTICIDAD_PRIOR,
            "usada": round(float(np.clip(post, *config.ELASTICIDAD_RANGO)), 3),
            "peso_datos_pct": round(100 * w_dato / (w_prior + w_dato), 1), "observaciones": len(filas)}


def _arriba(p: float, paso: int = 10) -> int:
    return int(math.ceil(p / paso) * paso)


def descuentos_maximos(precio: float, costo: float, m_min: float, topes: dict[str, float],
                       mezcla: dict[str, dict] | None = None) -> dict:
    piso = costo / (1 - m_min / 100)
    d_margen = max(0.0, 100 * (1 - piso / precio))
    seg = {}
    for s, tope in topes.items():
        dmax = math.floor(min(tope, d_margen) * 10) / 10
        seg[s] = {"tope_politica_pct": tope, "descuento_maximo_pct": dmax}
        if mezcla and s in mezcla:
            seg[s]["descuento_promedio_actual_pct"] = mezcla[s]["descuento_prom_pct"]
    return {"precio_neto_piso": int(round(piso)), "por_segmento": seg}


def proponer_precio(reg: Registro, sku: str, corte: date, alza_maxima: float | None = None,
                    margen_objetivo: float | None = None) -> dict:
    """Simulación de opciones de precio para un SKU. Devuelve cifras y los query_id de sus entradas."""
    prod = reg.ejecutar("producto", corte, sku=sku)
    pc = reg.ejecutar("precio_y_costo_sku", corte, sku=sku)
    topes_q = reg.ejecutar("topes_y_margenes", corte)
    p_info, c_info = prod.filas[0], pc.filas[0]
    m_min = float(p_info["margen_minimo_pct"])
    objetivo = margen_objetivo if margen_objetivo is not None else m_min + config.COLCHON_MARGEN_PUNTOS
    alza_max = config.ALZA_MAXIMA_PRECIO if alza_maxima is None else alza_maxima
    p0, c, c_base = float(c_info["precio_lista"]), float(c_info["costo_actual"]), float(c_info["costo_base"])
    topes = {f["segmento"]: float(f["tope_descuento_pct"]) for f in topes_q.filas}

    mezcla_q = None
    for dias in (config.DIAS_DEMANDA, 180, 365):
        mezcla_q = reg.ejecutar("mezcla_segmentos_sku", corte, sku=sku, dias=dias)
        if sum(f["unidades"] for f in mezcla_q.filas) > 0:
            break
    unidades = sum(f["unidades"] for f in mezcla_q.filas) or 1
    mezcla = {f["segmento"]: f for f in mezcla_q.filas}
    f_neto = sum(f["unidades"] / unidades * (1 - f["descuento_prom_pct"] / 100) for f in mezcla_q.filas) or 1.0
    q0 = unidades / int(mezcla_q.consulta.parametros["dias"]) * 30
    el = elasticidad_linea(reg, p_info["linea"], corte)
    e = el["usada"]
    peor_desc = max(topes.values()) + config.PUNTOS_APROBACION_ESPECIAL
    techo = _arriba(p0 * (1 + alza_max))

    def evaluar(precio: float, opcion: str) -> dict:
        q = q0 * (precio / p0) ** e
        neto = precio * f_neto
        return {"opcion": opcion, "precio_lista": int(precio), "cambio_precio_pct": round(100 * (precio / p0 - 1), 2),
                "margen_esperado_pct": round(100 * (1 - c / neto), 2), "unidades_mes": int(round(q)),
                "cambio_unidades_pct": round(100 * ((precio / p0) ** e - 1), 2),
                "utilidad_bruta_mes_cop": int(round(q * (neto - c))),
                "cumple_margen_minimo": 100 * (1 - c / neto) >= m_min - 1e-9,
                "sobre_costo_con_descuento_maximo": precio * (1 - peor_desc / 100) >= c,
                "supera_alza_maxima": precio > techo,
                "control_descuentos": descuentos_maximos(precio, c, m_min, topes, mezcla)}

    p_a = max(int(p0), _arriba(max(c / (f_neto * (1 - objetivo / 100)), c / (1 - peor_desc / 100))))
    p_b = max(int(p0), _arriba(p0 * c / c_base))
    opciones = {"A": evaluar(p_a, "A"), "B": evaluar(p_b, "B"), "C": evaluar(p0, "C")}
    if p_a > techo:
        opciones["D"] = evaluar(techo, "D")
    for o in opciones.values():
        o["diferencia_utilidad_vs_mantener_cop"] = o["utilidad_bruta_mes_cop"] - opciones["C"]["utilidad_bruta_mes_cop"]
    sugerida = "C" if p_a == int(p0) else ("A" if p_a <= techo else "D")
    return {"sku": sku, "producto": p_info["nombre"], "linea": p_info["linea"], "proveedor_id": p_info["proveedor_id"],
            "precio_lista_actual": int(p0), "fecha_precio_vigente": c_info["fecha_precio"], "costo_actual": int(c),
            "costo_cuando_se_fijo_el_precio": int(c_base), "margen_minimo_linea_pct": m_min,
            "margen_objetivo_pct": objetivo, "alza_maxima_pct": round(100 * alza_max, 1),
            "factor_precio_neto": round(f_neto, 4), "unidades_mes_base": int(round(q0)), "elasticidad": el,
            "opciones": opciones, "opcion_sugerida": sugerida,
            "query_ids": [prod.consulta.query_id, pc.consulta.query_id, topes_q.consulta.query_id,
                          mezcla_q.consulta.query_id, el["query_id"]]}
