"""Catalog of named queries of the module (plan, ADR-02). No query uses free SQL.

Each execution is stored as a RecordedQuery (contract 6.0): it is the evidence cited by the alert,
the Decision Package and the figure verifier. All receive the cutoff date (simulated clock) and
do not read data later than it.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from contracts.query import RecordedQuery
from prices.source import Source

ALL = "*"  # value of the optional filters: '*' = no filter


@dataclass(frozen=True)
class QueryDefinition:
    name: str
    description: str
    sql: str
    rounding: dict[str, int] = field(default_factory=dict)  # column → decimals (0 = integer)
    compute: tuple[tuple[str, str], ...] = ()               # derived columns (name, Python expression)
    hide: tuple[str, ...] = ()                            # auxiliary columns that are not displayed
    order: tuple[str, ...] = ()                              # order of columns to display (optional)


CATALOG: dict[str, QueryDefinition] = {}


def _def(name, description, sql, rounding=None, compute=(), hide=(), order=()):
    CATALOG[name] = QueryDefinition(name, description, " ".join(sql.split()), rounding or {}, compute, hide,
                                          order)


_CUTOFF = "CAST(:corte AS DATE)"

# Cost rise versus the cost there was when the current list price was set (OPE-POL-007 §4)
_CTE_RISES = f"""
WITH pv AS (SELECT sku, precio_lista, fecha_vigencia,
                   row_number() OVER (PARTITION BY sku ORDER BY fecha_vigencia DESC) AS rn
            FROM v_lista_precios WHERE fecha_vigencia <= {_CUTOFF}),
p AS (SELECT sku, precio_lista, fecha_vigencia AS fecha_precio FROM pv WHERE rn = 1),
cb AS (SELECT c.sku, c.costo_unitario, row_number() OVER (PARTITION BY c.sku ORDER BY c.fecha_vigencia DESC) AS rn
       FROM v_costos_proveedor c JOIN p ON p.sku = c.sku WHERE c.fecha_vigencia <= p.fecha_precio),
ca AS (SELECT sku, costo_unitario, row_number() OVER (PARTITION BY sku ORDER BY fecha_vigencia DESC) AS rn
       FROM v_costos_proveedor WHERE fecha_vigencia <= {_CUTOFF}),
pos AS (SELECT sku, fecha_vigencia, costo_unitario,
               costo_unitario / lag(costo_unitario) OVER (PARTITION BY sku ORDER BY fecha_vigencia) - 1 AS salto
        FROM v_costos_proveedor WHERE fecha_vigencia <= {_CUTOFF}),
ag AS (SELECT pos.sku,
              min(CASE WHEN pos.costo_unitario > cb.costo_unitario * (1 + :umbral) THEN pos.fecha_vigencia END) AS fecha_alza,
              max(pos.salto) AS salto_max
       FROM pos JOIN p ON p.sku = pos.sku JOIN cb ON cb.sku = pos.sku AND cb.rn = 1
       WHERE pos.fecha_vigencia > p.fecha_precio GROUP BY pos.sku),
alz AS (SELECT pr.proveedor_id, p.sku, pr.nombre, pr.linea, p.precio_lista, p.fecha_precio,
               cb.costo_unitario AS costo_base, ca.costo_unitario AS costo_actual, ag.fecha_alza, ag.salto_max,
               m.margen_minimo_pct
        FROM p JOIN cb ON cb.sku = p.sku AND cb.rn = 1 JOIN ca ON ca.sku = p.sku AND ca.rn = 1
        JOIN ag ON ag.sku = p.sku JOIN v_productos pr ON pr.sku = p.sku
        JOIN v_margen_minimo_linea m ON m.linea = pr.linea
        WHERE ca.costo_unitario > cb.costo_unitario * (1 + :umbral)
          AND (:proveedor_id = '*' OR pr.proveedor_id = :proveedor_id))
"""

_def("cost_rise_without_adjustment", "SKU cuyo costo subió más del umbral desde que se fijó el precio de lista vigente",
     _CTE_RISES + """
SELECT alz.proveedor_id, alz.sku, alz.nombre, alz.linea, alz.precio_lista, alz.fecha_precio, alz.costo_base,
       alz.costo_actual, 100 * (alz.costo_actual / alz.costo_base - 1) AS alza_pct, alz.fecha_alza,
       100 * alz.salto_max AS salto_max_pct, alz.margen_minimo_pct
FROM alz ORDER BY alz.proveedor_id, alz.sku""",
     rounding={"rise_pct": 2, "max_jump_pct": 2, "base_cost": 0, "current_cost": 0, "list_price": 0})

_def("margin_before_and_after_rise", "Margen de cada SKU con alza: 90 días antes del alza y desde el alza",
     _CTE_RISES + f"""
SELECT alz.sku, alz.fecha_alza,
       sum(CASE WHEN v.fecha < alz.fecha_alza THEN v.valor_neto ELSE 0 END) AS ventas_antes_cop,
       sum(CASE WHEN v.fecha < alz.fecha_alza THEN v.costo_total ELSE 0 END) AS costo_antes_cop,
       sum(CASE WHEN v.fecha >= alz.fecha_alza THEN v.cantidad ELSE 0 END) AS unidades_desde_alza,
       sum(CASE WHEN v.fecha >= alz.fecha_alza THEN v.valor_neto ELSE 0 END) AS ventas_desde_cop,
       sum(CASE WHEN v.fecha >= alz.fecha_alza THEN v.costo_total ELSE 0 END) AS costo_desde_cop,
       sum(CASE WHEN v.fecha >= alz.fecha_alza THEN v.costo_total - v.cantidad * alz.costo_base ELSE 0 END)
           AS margen_perdido_cop
FROM alz JOIN v_ventas v ON v.sku = alz.sku
WHERE v.fecha <= {_CUTOFF} AND v.fecha >= alz.fecha_alza - 90
GROUP BY alz.sku, alz.fecha_alza ORDER BY alz.sku""",
     rounding={"lost_margin_cop": 0, "margin_before_pct": 2, "margin_from_rise_pct": 2},
     compute=(("margin_before_pct", "100 * (1 - cost_before_cop / sales_before_cop) if sales_before_cop else None"),
               ("margin_from_rise_pct", "100 * (1 - cost_from_cop / sales_from_cop) if sales_from_cop else None")),
     hide=("sales_before_cop", "cost_before_cop", "sales_from_cop", "cost_from_cop"))

_def("supplier_costs_history", "Vigencias de costo de los SKU en los últimos 120 días", f"""
SELECT c.sku, c.proveedor_id, c.fecha_vigencia, c.costo_unitario FROM v_costos_proveedor c
WHERE strpos(',' || :skus || ',', ',' || c.sku || ',') > 0
  AND c.fecha_vigencia <= {_CUTOFF} AND c.fecha_vigencia > {_CUTOFF} - 120
ORDER BY c.sku, c.fecha_vigencia""", rounding={"unit_cost": 0})

_def("line_weekly_margin", "Margen bruto semanal de la línea (últimas 16 semanas)", f"""
SELECT CAST(date_trunc('week', fecha) AS DATE) AS semana, sum(valor_neto) AS ventas_cop, sum(costo_total) AS costo_cop
FROM v_ventas WHERE linea = :linea AND fecha <= {_CUTOFF} AND fecha > {_CUTOFF} - 112
GROUP BY 1 ORDER BY 1""",
     rounding={"margin_pct": 2, "sales_cop": 0},
     compute=(("margin_pct", "100 * (1 - cost_cop / sales_cop) if sales_cop else None"),),
     order=("week", "margin_pct", "sales_cop"))

_def("windows_line_margin", "Margen de la línea: últimas 4 semanas vs. las 8 previas, y su mínimo", f"""
SELECT :linea AS linea,
       sum(CASE WHEN fecha > {_CUTOFF} - 28 THEN valor_neto ELSE 0 END) AS ventas_recientes_cop,
       sum(CASE WHEN fecha > {_CUTOFF} - 28 THEN costo_total ELSE 0 END) AS costo_r,
       sum(CASE WHEN fecha <= {_CUTOFF} - 28 THEN valor_neto ELSE 0 END) AS ventas_b,
       sum(CASE WHEN fecha <= {_CUTOFF} - 28 THEN costo_total ELSE 0 END) AS costo_b,
       (SELECT margen_minimo_pct FROM v_margen_minimo_linea WHERE linea = :linea) AS margen_minimo_pct
FROM v_ventas WHERE linea = :linea AND fecha <= {_CUTOFF} AND fecha > {_CUTOFF} - 84""",
     rounding={"recent_margin_pct": 2, "previous_margin_pct": 2, "recent_sales_cop": 0},
     compute=(("recent_margin_pct", "100 * (1 - cost_r / recent_sales_cop) if recent_sales_cop else None"),
               ("previous_margin_pct", "100 * (1 - cost_b / sales_b) if sales_b else None")),
     hide=("cost_r", "sales_b", "cost_b"))

_def("windows_line_skus_margin", "Margen por SKU de la línea: últimas 4 semanas vs. las 8 previas", f"""
SELECT sku,
       sum(CASE WHEN fecha > {_CUTOFF} - 28 THEN valor_neto ELSE 0 END) AS ventas_recientes_cop,
       sum(CASE WHEN fecha > {_CUTOFF} - 28 THEN costo_total ELSE 0 END) AS costo_r,
       sum(CASE WHEN fecha <= {_CUTOFF} - 28 THEN valor_neto ELSE 0 END) AS ventas_b,
       sum(CASE WHEN fecha <= {_CUTOFF} - 28 THEN costo_total ELSE 0 END) AS costo_b
FROM v_ventas WHERE linea = :linea AND fecha <= {_CUTOFF} AND fecha > {_CUTOFF} - 84
GROUP BY sku ORDER BY sku""",
     rounding={"recent_margin_pct": 2, "previous_margin_pct": 2, "recent_sales_cop": 0},
     compute=(("recent_margin_pct", "100 * (1 - cost_r / recent_sales_cop) if recent_sales_cop else None"),
               ("previous_margin_pct", "100 * (1 - cost_b / sales_b) if sales_b else None")),
     hide=("cost_r", "sales_b", "cost_b"))

_def("sku_segments_mix", "Unidades y descuento promedio ponderado del SKU por segmento", f"""
SELECT segmento, count(*) AS lineas, sum(cantidad) AS unidades,
       sum(descuento_pct * cantidad) / sum(cantidad) AS descuento_prom_pct
FROM v_ventas WHERE sku = :sku AND fecha <= {_CUTOFF} AND fecha > {_CUTOFF} - CAST(:dias AS INTEGER)
GROUP BY segmento ORDER BY segmento""", rounding={"avg_discount_pct": 2})

_def("line_sales_for_elasticity", "Líneas de pedido de la línea con su precio neto (entrada del modelo)", f"""
SELECT sku, segmento, CAST(date_trunc('month', fecha) AS DATE) AS mes, cantidad,
       precio_unitario * (1 - descuento_pct / 100) AS precio_neto
FROM v_ventas WHERE linea = :linea AND fecha <= {_CUTOFF} AND cantidad > 0 ORDER BY sku, mes""",
     rounding={"net_price": 2})

_def("caps_and_margins", "Topes de descuento por segmento (COM-POL-002 §2)", """
SELECT segmento, tope_descuento_pct FROM v_topes_descuento ORDER BY segmento""")

_def("discounts_outside_week_policy", "Líneas sobre el tope sin aprobación especial, por vendedor y semana", f"""
SELECT v.vendedor_id, CAST(date_trunc('week', v.fecha) AS DATE) AS semana, count(*) AS lineas,
       sum(v.cantidad * v.precio_unitario * (v.descuento_pct - t.tope_descuento_pct) / 100) AS descuento_en_exceso_cop,
       avg(v.descuento_pct) AS descuento_prom_pct, count(DISTINCT v.cliente_id) AS clientes, min(v.fecha) AS primera_linea
FROM v_ventas v JOIN v_topes_descuento t ON t.segmento = v.segmento
WHERE v.descuento_pct > t.tope_descuento_pct AND v.aprobacion_especial = 'N' AND v.fecha <= {_CUTOFF}
  AND (:vendedor_id = '*' OR v.vendedor_id = :vendedor_id)
GROUP BY 1, 2 ORDER BY 1, 2""", rounding={"excess_discount_cop": 0, "avg_discount_pct": 2})

_def("salesperson_margin_with_caps", "Margen del vendedor en el periodo y el que tendría respetando los topes", f"""
SELECT v.vendedor_id, count(*) AS lineas, sum(v.valor_neto) AS ventas_cop, sum(v.costo_total) AS costo_cop,
       sum(v.cantidad * v.precio_unitario * (1 - (CASE WHEN v.descuento_pct > t.tope_descuento_pct
           AND v.aprobacion_especial = 'N' THEN t.tope_descuento_pct ELSE v.descuento_pct END) / 100)) AS ventas_con_tope_cop
FROM v_ventas v JOIN v_topes_descuento t ON t.segmento = v.segmento
WHERE v.vendedor_id = :vendedor_id AND v.fecha >= CAST(:desde AS DATE) AND v.fecha <= {_CUTOFF}
GROUP BY v.vendedor_id""",
     rounding={"sales_cop": 0, "sales_with_cap_cop": 0, "margin_pct": 2, "margin_with_cap_pct": 2},
     compute=(("margin_pct", "100 * (1 - cost_cop / sales_cop)"),
               ("margin_with_cap_pct", "100 * (1 - cost_cop / sales_with_cap_cop)")),
     hide=("cost_cop",))

_def("price_vs_list", "Líneas vendidas a un precio unitario distinto al precio de lista", f"""
SELECT v.sku, pr.nombre, pr.linea, pr.proveedor_id, count(*) AS lineas, min(v.fecha) AS desde, max(v.fecha) AS hasta,
       avg(v.precio_unitario / v.precio_lista - 1) * 100 AS pct_vs_lista, count(DISTINCT v.vendedor_id) AS vendedores,
       count(DISTINCT v.cliente_id) AS clientes, sum(v.cantidad * (v.precio_lista - v.precio_unitario)) AS diferencia_cop,
       sum(CASE WHEN v.valor_neto < v.costo_total THEN 1 ELSE 0 END) AS lineas_bajo_costo,
       sum(CASE WHEN v.valor_neto < v.costo_total THEN v.costo_total - v.valor_neto ELSE 0 END) AS perdida_bajo_costo_cop
FROM v_ventas v JOIN v_productos pr ON pr.sku = v.sku
WHERE v.precio_unitario <> v.precio_lista AND v.fecha <= {_CUTOFF} AND v.fecha > {_CUTOFF} - CAST(:dias AS INTEGER)
  AND (:sku = '*' OR v.sku = :sku)
GROUP BY 1, 2, 3, 4 ORDER BY diferencia_cop DESC""",
     rounding={"pct_vs_list": 2, "difference_cop": 0, "loss_below_cost_cop": 0})

_def("sku_prices_list", "Vigencias del precio de lista del SKU", f"""
SELECT sku, fecha_vigencia, precio_lista FROM v_lista_precios WHERE sku = :sku AND fecha_vigencia <= {_CUTOFF}
ORDER BY fecha_vigencia""", rounding={"list_price": 0})

_def("sale_below_cost", "Líneas con valor neto menor al costo, por SKU, vendedor y causa", f"""
SELECT v.sku, pr.proveedor_id, v.vendedor_id,
       CASE WHEN v.precio_unitario <> v.precio_lista THEN 'precio_distinto_a_lista'
            WHEN v.descuento_pct > t.tope_descuento_pct AND v.aprobacion_especial = 'N' THEN 'descuento_sobre_tope'
            ELSE 'costo_sobre_precio' END AS causa,
       count(*) AS lineas, sum(v.costo_total - v.valor_neto) AS perdida_cop, min(v.fecha) AS desde, max(v.fecha) AS hasta
FROM v_ventas v JOIN v_topes_descuento t ON t.segmento = v.segmento JOIN v_productos pr ON pr.sku = v.sku
WHERE v.valor_neto < v.costo_total AND v.fecha <= {_CUTOFF} AND v.fecha > {_CUTOFF} - CAST(:dias AS INTEGER)
GROUP BY 1, 2, 3, 4 ORDER BY perdida_cop DESC""", rounding={"loss_cop": 0})

_def("sku_price_and_cost", "Precio de lista vigente del SKU, costo cuando se fijó y costo actual", f"""
WITH pv AS (SELECT precio_lista, fecha_vigencia, row_number() OVER (ORDER BY fecha_vigencia DESC) AS rn
            FROM v_lista_precios WHERE sku = :sku AND fecha_vigencia <= {_CUTOFF}),
c AS (SELECT fecha_vigencia, costo_unitario FROM v_costos_proveedor WHERE sku = :sku AND fecha_vigencia <= {_CUTOFF})
SELECT :sku AS sku, pv.precio_lista, pv.fecha_vigencia AS fecha_precio,
       (SELECT costo_unitario FROM c WHERE c.fecha_vigencia <= pv.fecha_vigencia ORDER BY c.fecha_vigencia DESC LIMIT 1)
           AS costo_base,
       (SELECT costo_unitario FROM c ORDER BY c.fecha_vigencia DESC LIMIT 1) AS costo_actual
FROM pv WHERE pv.rn = 1""", rounding={"list_price": 0, "base_cost": 0, "current_cost": 0})

_def("salesperson", "Región del vendedor (sin nombre: se enmascara)", """
SELECT vendedor_id, region FROM v_vendedores WHERE vendedor_id = :vendedor_id""")

_def("product", "Datos del SKU", """
SELECT p.sku, p.nombre, p.linea, p.proveedor_id, p.clase_abc, m.margen_minimo_pct
FROM v_productos p JOIN v_margen_minimo_linea m ON m.linea = p.linea WHERE p.sku = :sku""")


# ----------------------------------------------------------------------------------------
# Execution and recording
# ----------------------------------------------------------------------------------------
def _value(x: Any) -> Any:
    if isinstance(x, Decimal):
        return float(x)
    if isinstance(x, datetime):
        return x.date().isoformat()
    if isinstance(x, date):
        return x.isoformat()
    if hasattr(x, "item"):  # numpy
        return x.item()
    return x


def _round(v: Any, dec: int | None) -> Any:
    if dec is None or v is None or not isinstance(v, (int, float)):
        return v
    return int(round(v)) if dec == 0 else round(float(v), dec)


@dataclass
class Result:
    query: RecordedQuery
    rows: list[dict[str, Any]]  # full result as dictionaries (even if the query is saved trimmed)


class Record:
    """Runs catalog queries against a source and saves each recorded execution."""

    def __init__(self, source: Source):
        self.source = source
        self.queries: dict[str, RecordedQuery] = {}

    def execute(self, name: str, cutoff: date, max_rows: int = 500, **parameters) -> Result:
        if name not in CATALOG:
            raise KeyError(f"Consulta no permitida: {name}")
        d = CATALOG[name]
        p = {"cutoff": cutoff, **parameters}
        t0 = time.perf_counter()
        cols, raw = self.source.execute(d.sql, p)
        duration = int((time.perf_counter() - t0) * 1000)
        rows = []
        for row in raw:
            r = {c: _value(v) for c, v in zip(cols, row)}
            for col, expr in d.compute:
                r[col] = eval(expr, {}, dict(r))  # fixed expressions of the catalog, not user input
            rows.append({c: _round(v, d.rounding.get(c)) for c, v in r.items()})
        columns = list(d.order) or [c for c in list(cols) + [c for c, _ in d.compute] if c not in d.hide]
        visible = [[f[c] for c in columns] for f in rows]
        public_params = {k: _value(v) for k, v in parameters.items()}
        signature = json.dumps({"n": name, "p": public_params, "c": cutoff.isoformat()}, sort_keys=True)
        query = RecordedQuery(
            query_id="QP-" + hashlib.sha1(signature.encode()).hexdigest()[:8],
            name=name, parameters=public_params, cutoff_date=cutoff, columns=columns,
            rows=visible[:max_rows], trimmed=len(visible) > max_rows,
            sql_hash=hashlib.sha256(d.sql.encode()).hexdigest()[:16],
            executed_at=datetime.now(timezone.utc), duration_ms=duration)
        self.queries[query.query_id] = query
        return Result(query, rows)

    def record_calculation(self, name: str, cutoff: date, parameters: dict[str, Any], columns: list[str],
                          rows: list[list[Any]], formula_id: str) -> RecordedQuery:
        """Records a Python calculation (impact engine) in the same format as a query, so that
        its figures are citable and the verifier finds them. `sql_hash` is the formula's fingerprint."""
        params = {k: _value(v) for k, v in parameters.items()}
        signature = json.dumps({"n": name, "p": params, "c": cutoff.isoformat(), "f": formula_id}, sort_keys=True,
                           default=str)
        query = RecordedQuery(
            query_id="QP-" + hashlib.sha1(signature.encode()).hexdigest()[:8], name=name, parameters=params,
            cutoff_date=cutoff, columns=columns, rows=[[_value(v) for v in f] for f in rows], trimmed=False,
            sql_hash=hashlib.sha256(formula_id.encode()).hexdigest()[:16], executed_at=datetime.now(timezone.utc))
        self.queries[query.query_id] = query
        return query
