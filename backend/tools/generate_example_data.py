"""Regenerates core/example_data.json with real queries over the kit's CSVs (DuckDB).

Usage from backend/:  KIT_DIR=../data/Kit_Equipos uv run --with duckdb python tools/generate_example_data.py
The real detectors replace this data; the script exists so that every example figure is reproducible.
"""
import glob
import hashlib
import itertools
import json
import os
from datetime import date, datetime, timezone
from pathlib import Path

import duckdb

KIT = Path(os.environ.get("KIT_DIR", "../data/Kit_Equipos")) / "datos" / "csv"
OUT = Path(__file__).resolve().parents[1] / "core" / "example_data.json"
TEST_PACKAGE = Path(__file__).resolve().parents[1] / "tests" / "data" / "package_a0001.json"
CUTOFF = "2026-09-30"
C = f"DATE '{CUTOFF}'"
NOW = datetime(2026, 10, 2, 12, 0, tzinfo=timezone.utc).isoformat()

con = duckdb.connect()
for f in glob.glob(f"{KIT}/*.csv"):
    con.execute(f"CREATE TABLE {os.path.basename(f)[:-4]} AS SELECT * FROM read_csv_auto('{f}')")
con.execute("""CREATE VIEW v_ventas AS SELECT p.pedido_id, p.fecha, p.cliente_id, c.segmento, p.vendedor_id, p.ciudad, d.sku,
 pr.linea, pr.proveedor_id, d.cantidad, d.precio_lista, d.precio_unitario, d.descuento_pct, d.aprobacion_especial, d.valor_neto,
 d.cantidad*d.costo_unitario costo_total, d.costo_unitario, p.estado FROM pedidos p JOIN pedidos_detalle d USING(pedido_id)
 JOIN clientes c USING(cliente_id) JOIN productos pr USING(sku) WHERE p.estado <> 'Cancelado'""")

queries = {}

def f(x):
    return f"{round(x, 1):g}".replace(".", ",")
seq = itertools.count(1)

def jsonable(v):
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    if hasattr(v, "__float__") and not isinstance(v, (int, float)):
        return float(v)
    return v

def run(name, parameters, sql):
    r = con.execute(sql)
    cols = [d[0] for d in r.description]
    rows = [[jsonable(x) for x in row] for row in r.fetchall()]
    qid = f"Q-{next(seq):04d}"
    queries[qid] = {
        "query_id": qid, "name": name, "parameters": parameters, "cutoff_date": CUTOFF,
        "columns": cols, "rows": rows, "trimmed": False,
        "sql_hash": hashlib.sha256(" ".join(sql.split()).encode()).hexdigest()[:16],
        "executed_at": NOW,
    }
    return qid, [dict(zip(cols, f)) for f in rows]

def alert(**kw):
    base = {"version_schema": "1.0", "grouped_alerts": 1, "policy_refs": [], "simulated_date": CUTOFF,
            "created_at": NOW}
    base.update(kw)
    base["statuses_history"] = [{"status": "new", "actor": "lookout", "at": NOW}]
    if kw["status"] != "new":
        if kw["status"] in ("in_analysis", "proposal"):
            base["statuses_history"].append({"status": "in_analysis", "actor": "orchestrator", "at": NOW})
        if kw["status"] == "proposal":
            base["statuses_history"].append({"status": "proposal", "actor": "orchestrator", "at": NOW})
    return base

alerts, packages = [], []

# ---------- S2 growing arrears: C0496
q_tend, tend = run("payment_days_trend", {"customer_id": "C0496"}, f"""
SELECT strftime(date_trunc('month', f.fecha_factura), '%Y-%m') AS mes, round(avg(p.fecha_pago - f.fecha_factura), 1) AS dias_pago_prom,
 count(*) AS facturas_pagadas FROM facturas f JOIN pagos p USING (factura_id)
WHERE f.cliente_id = 'C0496' AND p.fecha_pago <= {C} GROUP BY 1 ORDER BY 1""")
q_age, age = run("receivables_aging", {"customer_id": "C0496"}, f"""
WITH pag AS (SELECT factura_id, sum(valor) pagado FROM pagos WHERE fecha_pago <= {C} GROUP BY 1)
SELECT CASE WHEN {C} - fecha_vencimiento <= 0 THEN 'al_dia' WHEN {C} - fecha_vencimiento <= 15 THEN '1_15'
 WHEN {C} - fecha_vencimiento <= 30 THEN '16_30' WHEN {C} - fecha_vencimiento <= 60 THEN '31_60' ELSE 'mas_60' END AS tramo,
 count(*) AS facturas, CAST(round(sum(valor_total - coalesce(pagado, 0))) AS BIGINT) AS saldo_cop
FROM facturas LEFT JOIN pag USING (factura_id)
WHERE cliente_id = 'C0496' AND fecha_factura <= {C} AND valor_total > coalesce(pagado, 0) GROUP BY 1 ORDER BY 1""")
q_exp, exp = run("customer_exposure", {"customer_id": "C0496"}, f"""
WITH pag AS (SELECT factura_id, sum(valor) pagado FROM pagos WHERE fecha_pago <= {C} GROUP BY 1),
f AS (SELECT f.*, coalesce(pagado, 0) pagado FROM facturas f LEFT JOIN pag USING (factura_id) WHERE fecha_factura <= {C}),
k AS (SELECT cliente_id, sum(valor_total - pagado) abierto, sum(CASE WHEN fecha_vencimiento < {C} THEN valor_total - pagado ELSE 0 END) vencido,
 max(CASE WHEN valor_total > pagado THEN {C} - fecha_vencimiento END) max_dias_vencido FROM f GROUP BY 1)
SELECT k.cliente_id, c.segmento, c.plazo_dias, c.cupo_credito AS cupo_cop, CAST(round(k.abierto) AS BIGINT) AS saldo_abierto_cop,
 CAST(round(k.vencido) AS BIGINT) AS saldo_vencido_cop, k.max_dias_vencido,
 round(100 * k.vencido / (SELECT sum(vencido) FROM k), 1) AS pct_vencido_total,
 (SELECT max(fecha_factura) FROM facturas WHERE cliente_id = 'C0496' AND fecha_factura <= {C}) AS ultima_factura
FROM k JOIN clientes c USING (cliente_id) WHERE k.cliente_id = 'C0496'""")
e = exp[0]
hist = [r["avg_payment_days"] for r in tend if r["month"] < "2026-04"]
base_dp = round(sum(hist) / len(hist), 1)
ult = [r for r in tend if r["month"] <= "2026-07"][-1]
tr = {r["bucket"]: r for r in age}
alerts.append(alert(
    alert_id="A-0001", type="growing_arrears",
    entity={"entity_type": "customer", "entity_id": "C0496", "label": "Cliente C0496 · Mayoristas"},
    cause_key="customer:C0496",
    title=f"C0496 pasó de pagar en {f(base_dp)} a {f(ult['avg_payment_days'])} días y concentra el {f(e['pct_total_overdue'])}% del vencido",
    severity="high", inbox="inbox",
    impact={"amount_cop": e["overdue_balance_cop"], "impact_type": "at_risk", "formula_id": "overdue_balance", "query_ids": [q_exp]},
    confidence={"value": 0.9, "level": "high", "reason": "Tendencia sostenida de cuatro meses y saldo vencido verificable"},
    metrics=[
        {"name": "avg_payment_days", "value": ult["avg_payment_days"], "baseline": base_dp, "unit": "días",
         "threshold": "aumento > 50% vs histórico", "query_id": q_tend},
        {"name": "pct_total_overdue", "value": e["pct_total_overdue"], "unit": "%", "threshold": "> 10% del vencido total", "query_id": q_exp},
        {"name": "open_balance", "value": e["open_balance_cop"], "baseline": e["credit_limit_cop"], "unit": "COP",
         "threshold": "saldo > cupo", "query_id": q_exp},
    ],
    evidence_refs=[q_tend, q_age, q_exp],
    policy_refs=[{"code": "FIN-POL-004", "section": "4"}, {"code": "FIN-POL-004", "section": "5"}],
    detector={"detector_id": "trend_arrears", "detector_version": "ejemplo-0"}, status="new"))

alt = lambda aid, desc, bucket, rule, resp: {
    "action_id": aid, "description": desc, "parameters": {"customer_id": "C0496"},
    "expected_impact": {"amount_cop": tr[bucket]["balance_cop"], "formula_id": f"saldo_tramo_{bucket}",
                         "assumptions": ["Monto del tramo según la antigüedad de facturas abiertas al día simulado"], "query_ids": [q_age]},
    "allowed_by": rule, "owner": resp, "risks": []}
packages.append({
    "version_schema": "1.0", "alert_id": "A-0001", "package_version": 1,
    "summary": f"C0496 paga cada vez más tarde: de {f(base_dp)} a {f(ult['avg_payment_days'])} días, y sigue comprando con el saldo sobre su cupo.",
    "what_happened": f"Desde abril de 2026 los días de pago del cliente subieron mes a mes. Hoy tiene un saldo vencido que es el {f(e['pct_total_overdue'])}% de toda la cartera vencida y su factura más atrasada lleva {e['max_overdue_days']} días vencida.",
    "cause": {"text": "Deterioro progresivo del comportamiento de pago, no un atraso puntual: el aumento es sostenido mes a mes y el cliente mantiene compras.",
              "confidence": {"value": 0.85, "level": "high", "reason": "Cuatro meses consecutivos de aumento"}, "query_ids": [q_tend, q_exp]},
    "claims": [
        {"text": f"Entre octubre y marzo pagaba en promedio a {f(base_dp)} días; en julio, a {f(ult['avg_payment_days'])} días.",
         "values": [base_dp, ult["avg_payment_days"]], "query_id": q_tend},
        {"text": f"Su saldo vencido es el {f(e['pct_total_overdue'])}% del vencido total de la empresa.",
         "values": [e["pct_total_overdue"]], "query_id": q_exp},
        {"text": f"El saldo abierto de {e['open_balance_cop']:,} supera el cupo de {e['credit_limit_cop']:,}.".replace(",", "."),
         "values": [e["open_balance_cop"], e["credit_limit_cop"]], "query_id": q_exp},
    ],
    "applicable_policy": [
        {"code": "FIN-POL-004", "section": "4", "chunk_id": "FIN-POL-004#4",
         "excerpt": "31 a 60 días vencido: Pedidos nuevos solo de contado. Responsable: Jefe de cartera.", "flagged_suspicious": False},
        {"code": "FIN-POL-004", "section": "5", "chunk_id": "FIN-POL-004#5",
         "excerpt": "Se considera señal de alerta que un cliente aumente su tiempo promedio de pago en más de 50% frente a su histórico, aunque aún no supere el plazo, o que concentre más del 10% de la cartera vencida total.",
         "flagged_suspicious": False},
    ],
    "alternatives": [
        alt("cash_only_orders", "Pasar los pedidos nuevos de C0496 a contado hasta normalizar la cartera.", "31_60",
            "FIN-POL-004 sección 4, tramo 31 a 60 días", "Jefe de cartera"),
        alt("payment_agreement_call", "Llamar al cliente, acordar un plan de pago y alertar al vendedor.", "16_30",
            "FIN-POL-004 sección 4, tramo 16 a 30 días", "Analista de cartera y vendedor"),
        alt("payment_reminder", "Enviar recordatorio de pago por escrito con copia al vendedor.", "1_15",
            "FIN-POL-004 secciones 4 y 6", "Analista de cartera"),
    ],
    "recommendation": {"action_strategist_id": "cash_only_orders", "decider": None, "discrepancy": False,
                      "global_confidence": {"value": 0.85, "level": "high"}},
    "risks_and_assumptions": ["Los meses de agosto y septiembre aún tienen facturas sin pagar, por eso no entran en la tendencia",
                            "Pasar a contado puede reducir las compras del cliente"],
    "applied_memory": [],
    "verification": {"verified_figures": 6, "unverified_figures": [], "result": "ok"},
    "traces": None, "created_at": NOW})

# ---------- S1 Home margin
q_marg, marg = run("line_margin_history", {"line": "Hogar", "weeks": 12}, f"""
SELECT strftime(date_trunc('week', fecha), '%Y-%m-%d') AS semana, round(100 * (1 - sum(costo_total) / sum(valor_neto)), 2) AS margen_pct
FROM v_ventas WHERE linea = 'Hogar' AND fecha <= {C} GROUP BY 1 ORDER BY 1 DESC LIMIT 12""")
q_rise, rise = run("cost_rise_without_adjustment", {"supplier_id": "PR08"}, f"""
WITH c AS (SELECT sku, fecha_vigencia, costo_unitario, lag(costo_unitario) OVER (PARTITION BY sku ORDER BY fecha_vigencia) costo_previo FROM costos_proveedor)
SELECT c.sku, strftime(c.fecha_vigencia, '%Y-%m-%d') AS fecha_alza, c.costo_previo, c.costo_unitario,
 round(100 * (c.costo_unitario / c.costo_previo - 1), 1) AS alza_pct
FROM c JOIN productos p USING (sku) WHERE p.proveedor_id = 'PR08' AND c.costo_unitario / c.costo_previo - 1 > 0.05 AND c.fecha_vigencia <= {C}
AND NOT EXISTS (SELECT 1 FROM lista_precios l WHERE l.sku = c.sku AND l.fecha_vigencia BETWEEN c.fecha_vigencia AND c.fecha_vigencia + 14) ORDER BY 1""")
skus = [r["sku"] for r in rise]
rise_date = rise[0]["rise_date"]
sk = ",".join(f"'{s}'" for s in skus)
q_perd, perd = run("lost_margin_by_rise", {"skus": skus, "since": rise_date}, f"""
WITH prev AS (SELECT sku, costo_unitario AS costo_previo FROM (SELECT sku, costo_unitario, row_number() OVER (PARTITION BY sku ORDER BY fecha_vigencia DESC) rn
 FROM costos_proveedor WHERE fecha_vigencia < DATE '{rise_date}') WHERE rn = 1)
SELECT CAST(round(sum(v.cantidad * (v.costo_unitario - prev.costo_previo))) AS BIGINT) AS margen_perdido_cop
FROM v_ventas v JOIN prev USING (sku) WHERE v.sku IN ({sk}) AND v.fecha >= DATE '{rise_date}' AND v.fecha <= {C}""")
last = marg[:3]
base_rows = marg[3:11]
base_m = round(sum(r["margin_pct"] for r in base_rows) / len(base_rows), 1)
act_m = last[0]["margin_pct"]
alerts.append(alert(
    alert_id="A-0002", type="erosion_margin",
    entity={"entity_type": "line", "entity_id": "Hogar", "label": "Línea Hogar"},
    cause_key="supplier:PR08",
    title=f"El margen de Hogar bajó a {f(act_m)}% frente a {f(base_m)}% de base; el proveedor PR08 subió costos en {len(skus)} SKU",
    severity="high", inbox="inbox",
    impact={"amount_cop": perd[0]["lost_margin_cop"], "impact_type": "recoverable", "formula_id": "lost_margin_by_rise", "query_ids": [q_perd]},
    confidence={"value": 0.9, "level": "high", "reason": "Alza de costo registrada y precio de lista sin cambio"},
    metrics=[{"name": "margin_pct", "value": act_m, "baseline": base_m, "unit": "%",
               "threshold": "caída > 3 puntos vs. 8 semanas previas o bajo 25%", "query_id": q_marg}],
    evidence_refs=[q_marg, q_rise, q_perd],
    policy_refs=[{"code": "OPE-POL-007", "section": "4"}],
    grouped_alerts=len(skus),
    detector={"detector_id": "line_margin", "detector_version": "ejemplo-0"}, status="in_analysis"))

# ---------- S3 stockout P0119 BOD-MDE
q_cob, cob = run("inventory_status", {"sku": "P0119", "warehouse_id": "BOD-MDE"}, f"""
WITH dem AS (SELECT avg(salidas) d FROM inventario_diario WHERE sku = 'P0119' AND bodega_id = 'BOD-MDE' AND fecha > {C} - 30 AND fecha <= {C})
SELECT i.sku, p.nombre, p.clase_abc, i.existencia_final AS existencia, round(dem.d, 1) AS demanda_prom_30d,
 round(i.existencia_final / dem.d, 1) AS cobertura_dias
FROM inventario_diario i JOIN productos p USING (sku), dem WHERE i.sku = 'P0119' AND i.bodega_id = 'BOD-MDE' AND i.fecha = {C}""")
q_po, po = run("delayed_po", {"sku": "P0119", "warehouse_id": "BOD-MDE"}, f"""
SELECT oc_id, proveedor_id, strftime(fecha_oc, '%Y-%m-%d') fecha_oc, strftime(fecha_esperada, '%Y-%m-%d') fecha_esperada, cantidad,
 {C} - fecha_esperada AS dias_retraso
FROM ordenes_compra WHERE sku = 'P0119' AND bodega_id = 'BOD-MDE' AND fecha_esperada < {C} AND (fecha_recibida IS NULL OR fecha_recibida > {C})""")
q_pending, pending = run("pending_orders", {"sku": "P0119", "warehouse_id": "BOD-MDE"}, f"""
SELECT count(*) AS lineas, sum(d.cantidad) AS unidades, CAST(round(sum(d.valor_neto)) AS BIGINT) AS valor_cop
FROM pedidos p JOIN pedidos_detalle d USING (pedido_id)
WHERE d.sku = 'P0119' AND p.estado = 'Pendiente de despacho' AND p.ciudad IN ('Medellín','Pereira','Barranquilla','Cartagena')""")
cb = cob[0]
alerts.append(alert(
    alert_id="A-0003", type="stockout_stock",
    entity={"entity_type": "warehouse_sku", "entity_id": "P0119@BOD-MDE", "label": f"{cb['name']} · Bodega Medellín"},
    cause_key="po:" + po[0]["po_id"],
    title=f"{cb['name']} tiene {f(cb['coverage_days'])} días de cobertura en Medellín y la orden {po[0]['po_id']} lleva {po[0]['delay_days']} días de retraso",
    severity="critical", inbox="inbox",
    impact={"amount_cop": pending[0]["value_cop"], "impact_type": "at_risk", "formula_id": "pending_orders_value", "query_ids": [q_pending]},
    confidence={"value": 0.95, "level": "high", "reason": "Existencia y orden retrasada registradas"},
    metrics=[{"name": "coverage_days", "value": cb["coverage_days"], "baseline": 10, "unit": "días",
               "threshold": "< 5 días con pedidos pendientes (crítico)", "query_id": q_cob}],
    evidence_refs=[q_cob, q_po, q_pending],
    policy_refs=[{"code": "OPE-POL-007", "section": "2"}, {"code": "OPE-POL-007", "section": "3"}],
    detector={"detector_id": "inventory_coverage", "detector_version": "ejemplo-0"}, status="new"))

# ---------- S4 discounts V03
q_desc, desc = run("discounts_by_salesperson", {"salesperson_id": "V03"}, f"""
SELECT v.vendedor_id, count(*) AS lineas, count(DISTINCT date_trunc('week', v.fecha)) AS semanas, strftime(min(v.fecha), '%Y-%m-%d') AS desde,
 CAST(round(sum(v.cantidad * v.precio_unitario * (v.descuento_pct - t.tope_descuento_pct) / 100)) AS BIGINT) AS descuento_en_exceso_cop
FROM v_ventas v JOIN ref_topes_descuento t USING (segmento)
WHERE v.descuento_pct > t.tope_descuento_pct AND v.aprobacion_especial = 'N' AND v.vendedor_id = 'V03' AND v.fecha <= {C} GROUP BY 1""")
d4 = desc[0]
alerts.append(alert(
    alert_id="A-0004", type="discount_outside_policy",
    entity={"entity_type": "salesperson", "entity_id": "V03", "label": "Vendedor V03 · Caribe"},
    cause_key="salesperson:V03",
    title=f"El vendedor V03 dio {d4['lines']} descuentos sobre el tope sin aprobación en {d4['weeks']} semanas",
    severity="medium", inbox="inbox",
    impact={"amount_cop": d4["excess_discount_cop"], "impact_type": "recoverable", "formula_id": "excess_discount", "query_ids": [q_desc]},
    confidence={"value": 0.95, "level": "high", "reason": "Incumplimiento directo de la política"},
    metrics=[{"name": "lines_outside_policy", "value": d4["lines"], "unit": "líneas", "threshold": "cualquier línea", "query_id": q_desc}],
    evidence_refs=[q_desc], policy_refs=[{"code": "COM-POL-002", "section": "2"}, {"code": "COM-POL-002", "section": "5"}],
    grouped_alerts=d4["weeks"],
    detector={"detector_id": "salesperson_discounts", "detector_version": "ejemplo-0"}, status="new"))

# ---------- S5 churning customer C0061
q_act, act = run("customer_activity", {"customer_id": "C0061"}, f"""
WITH p AS (SELECT fecha, fecha - lag(fecha) OVER (ORDER BY fecha) g FROM pedidos WHERE cliente_id = 'C0061' AND estado <> 'Cancelado' AND fecha <= {C})
SELECT count(*) AS pedidos, round(avg(g), 1) AS intervalo_prom_dias, round(stddev(g) / avg(g), 2) AS coef_variacion,
 strftime(max(fecha), '%Y-%m-%d') AS ultima_compra, {C} - max(fecha) AS dias_sin_comprar,
 round(({C} - max(fecha)) / avg(g), 1) AS veces_intervalo_habitual FROM p""")
q_v5, v5 = run("customer_sales_12m", {"customer_id": "C0061"}, f"""
SELECT CAST(round(sum(valor_neto)) AS BIGINT) AS ventas_12m_cop, CAST(round(sum(valor_neto) / 12) AS BIGINT) AS ventas_mes_prom_cop
FROM v_ventas WHERE cliente_id = 'C0061' AND fecha <= {C}""")
a5 = act[0]
alerts.append(alert(
    alert_id="A-0005", type="churning_customer",
    entity={"entity_type": "customer", "entity_id": "C0061", "label": "Cliente C0061 · Mayoristas"},
    cause_key="customer:C0061",
    title=f"C0061 compraba cada {f(a5['avg_interval_days'])} días y lleva {a5['days_without_purchase']} sin comprar",
    severity="high", inbox="inbox",
    impact={"amount_cop": v5[0]["avg_month_sales_cop"], "impact_type": "at_risk", "formula_id": "avg_month_sales", "query_ids": [q_v5]},
    confidence={"value": 0.85, "level": "high", "reason": "Comprador muy regular, silencio de más de diez intervalos"},
    metrics=[{"name": "times_usual_interval", "value": a5["times_usual_interval"], "baseline": 3, "unit": "times",
               "threshold": "> 3 veces en compradores regulares", "query_id": q_act}],
    evidence_refs=[q_act, q_v5],
    detector={"detector_id": "customer_activity", "detector_version": "ejemplo-0"}, status="new"))

# ---------- Hidden candidate: P0097 price off the list
q_pfl, pfl = run("price_vs_list", {"sku": "P0097"}, f"""
SELECT d.sku, pr.nombre, count(*) AS lineas, strftime(min(p.fecha), '%Y-%m-%d') AS desde, strftime(max(p.fecha), '%Y-%m-%d') AS hasta,
 round(avg(d.precio_unitario / d.precio_lista - 1) * 100, 1) AS pct_vs_lista, count(DISTINCT p.vendedor_id) AS vendedores,
 count(DISTINCT p.cliente_id) AS clientes, CAST(round(sum(d.cantidad * (d.precio_lista - d.precio_unitario))) AS BIGINT) AS diferencia_cop
FROM pedidos_detalle d JOIN pedidos p USING (pedido_id) JOIN productos pr USING (sku)
WHERE d.precio_unitario <> d.precio_lista AND d.sku = 'P0097' AND p.fecha <= {C} GROUP BY 1, 2""")
h = pfl[0]
alerts.append(alert(
    alert_id="A-0006", type="price_outside_list",
    entity={"entity_type": "sku", "entity_id": "P0097", "label": h["name"]},
    cause_key="sku:P0097:price",
    title=f"{h['name']} se vendió {f(abs(h['pct_vs_list']))}% bajo el precio de lista en {h['lines']} líneas",
    severity="high", inbox="inbox",
    impact={"amount_cop": h["difference_cop"], "impact_type": "recoverable", "formula_id": "difference_vs_list", "query_ids": [q_pfl]},
    confidence={"value": 0.8, "level": "medium", "reason": "La lista de precios no cambió; falta confirmar si hubo una promoción"},
    metrics=[{"name": "pct_vs_list", "value": h["pct_vs_list"], "baseline": 0, "unit": "%", "threshold": "precio distinto a lista", "query_id": q_pfl}],
    evidence_refs=[q_pfl], policy_refs=[{"code": "COM-POL-002", "section": "4"}],
    detector={"detector_id": "price_vs_list", "detector_version": "ejemplo-0"}, status="new"))

# ---------- Digest: routine overdue receivables C0063
q_dg, dg = run("customer_exposure", {"customer_id": "C0063"}, f"""
WITH pag AS (SELECT factura_id, sum(valor) pagado FROM pagos WHERE fecha_pago <= {C} GROUP BY 1)
SELECT f.cliente_id, CAST(round(sum(CASE WHEN fecha_vencimiento < {C} THEN valor_total - coalesce(pagado, 0) ELSE 0 END)) AS BIGINT) AS saldo_vencido_cop,
 max(CASE WHEN valor_total > coalesce(pagado, 0) THEN {C} - fecha_vencimiento END) AS max_dias_vencido
FROM facturas f LEFT JOIN pag USING (factura_id) WHERE f.cliente_id = 'C0063' AND fecha_factura <= {C} GROUP BY 1""")
g = dg[0]
alerts.append(alert(
    alert_id="A-0007", type="overdue_receivables",
    entity={"entity_type": "customer", "entity_id": "C0063", "label": "Cliente C0063 · Grandes superficies"},
    cause_key="customer:C0063",
    title=f"C0063 tiene facturas con {g['max_overdue_days']} días de vencidas",
    severity="medium", inbox="digest",
    impact={"amount_cop": g["overdue_balance_cop"], "impact_type": "at_risk", "formula_id": "overdue_balance", "query_ids": [q_dg]},
    confidence={"value": 0.95, "level": "high", "reason": "Saldo vencido registrado"},
    metrics=[{"name": "max_overdue_days", "value": g["max_overdue_days"], "baseline": 60, "unit": "días", "threshold": "> 60 días", "query_id": q_dg}],
    evidence_refs=[q_dg], policy_refs=[{"code": "FIN-POL-004", "section": "4"}],
    detector={"detector_id": "overdue_receivables", "detector_version": "ejemplo-0"}, status="new"))

json.dump({"notice": "Datos de ejemplo generados con consultas reales sobre el dataset del kit al 2026-09-30. Los detectores reales los reemplazan.",
           "cutoff_date": CUTOFF, "alerts": alerts, "packages": [], "queries": list(queries.values())},
          open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
TEST_PACKAGE.parent.mkdir(parents=True, exist_ok=True)
json.dump(packages[0], open(TEST_PACKAGE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for a in alerts:
    print(a["alert_id"], a["type"], a["impact"]["amount_cop"], "|", a["title"])
