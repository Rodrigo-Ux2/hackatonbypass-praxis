"""Catalog of domain actions, alternatives with impact computed by Python and guardrails.

The Strategist (LLM) only orders and words these alternatives; it never creates one nor puts an amount.
Actions are executed as a draft (sandbox) after human approval: see prices/executor.py.
"""

from __future__ import annotations

from dataclasses import dataclass

from contracts.alert import Alert, AlertType, EntityType
from contracts.package import Alternative, ExpectedImpact
from prices import config, model
from prices.queries import Record


@dataclass(frozen=True)
class Action:
    action_id: str
    types: tuple[AlertType, ...]
    allowed_by: str
    owner: str
    tool: str          # Executor tool (sandbox)
    idempotent: bool = True


_PRICE = (AlertType.cost_rise_without_adjustment, AlertType.erosion_margin)
CATALOG = {a.action_id: a for a in [
    Action("draft_price_adjustment", _PRICE, "OPE-POL-007 sección 4: revisar el precio si el costo sube más de 5%",
           "Gerencia Comercial", "draft_list_price"),
    Action("pass_on_price_rise", _PRICE, "OPE-POL-007 sección 4: precios alineados con los costos",
           "Gerencia Comercial", "draft_list_price"),
    Action("renegotiate_supplier", _PRICE, "OPE-POL-007 secciones 3 y 4: gestión con el proveedor o alterno",
           "Compras", "task"),
    Action("fijar_sku_max_discount", _PRICE + (AlertType.sale_below_cost,),
           "OPE-POL-007 sección 4 (margen mínimo) y COM-POL-002 sección 2 (topes)", "Gerencia Comercial",
           "draft_max_discount"),
    Action("quote_authority_withdrawal", (AlertType.discount_outside_policy,),
           "COM-POL-002 sección 5: dos semanas consecutivas fuera de política", "Control Comercial", "salesperson_review"),
    Action("discount_block_over_cap", (AlertType.discount_outside_policy,),
           "COM-POL-002 secciones 2 y 3: tope por segmento salvo aprobación especial", "Control Comercial",
           "quoter_rule"),
    Action("loaded_wrongly_price_correction", (AlertType.price_outside_list,),
           "OPE-POL-007 sección 4 y COM-POL-002 sección 4: no vender bajo costo", "Gerencia Comercial", "task"),
    Action("below_cost_sales_review", (AlertType.price_outside_list, AlertType.sale_below_cost),
           "COM-POL-002 sección 4: venta bajo costo requiere aprobación escrita de Gerencia General",
           "Gerencia General", "task"),
]}


def _alt(action_id: str, description: str, parameters: dict, amount: int, formula: str, assumptions: list[str],
         query_ids: list[str], risks: list[str] | None = None) -> Alternative:
    a = CATALOG[action_id]
    return Alternative(action_id=action_id, description=description, parameters=parameters,
                       expected_impact=ExpectedImpact(amount_cop=max(int(amount), 0), formula_id=formula,
                                                        assumptions=assumptions, query_ids=list(dict.fromkeys(query_ids))),
                       allowed_by=a.allowed_by, owner=a.owner, risks=risks or [])


def _cop(x: float) -> str:
    return "$" + f"{round(x):,}".replace(",", ".")


def _pct(x: float) -> str:
    return f"{round(x, 2):g}".replace(".", ",") + "%"


# ----------------------------------------------------------------------------------------
# Price (cost rise or margin at risk)
# ----------------------------------------------------------------------------------------
def alert_skus(reg: Record, alert: Alert) -> list[str]:
    cutoff = alert.simulated_date
    if alert.entity.entity_type == EntityType.supplier:
        rows = reg.execute("cost_rise_without_adjustment", cutoff, threshold=config.COST_RISE_THRESHOLD,
                             supplier_id=alert.entity.entity_id).rows
        return [f["sku"] for f in rows]
    if alert.entity.entity_type == EntityType.sku:
        return [alert.entity.entity_id]
    return []


def prices_simulation(reg: Record, alert: Alert, constraints: dict | None = None) -> dict:
    """Runs the model for each SKU of the alert and records the options table as a citable calculation."""
    r = constraints or {}
    rise = r.get("max_rise_pct")
    cutoff = alert.simulated_date
    sims = [model.propose_price(reg, s, cutoff, max_rise=rise / 100 if rise is not None else None,
                                   target_margin=r.get("target_margin_pct")) for s in alert_skus(reg, alert)]
    columns = ["sku", "option", "list_price", "price_change_pct", "expected_margin_pct", "change_units_pct",
                "utility_bruta_month_cop", "utility_difference_vs_keep_cop", "min_difference_cop",
                "max_difference_cop", "max_discount_pct", "floor_net_price", "elasticity"]
    rows = []
    for s in sims:
        for o in s["options"].values():
            dmax = min(v["max_discount_pct"] for v in o["discounts_control"]["by_segment"].values())
            rows.append([s["sku"], o["option"], o["list_price"], o["price_change_pct"], o["expected_margin_pct"],
                          o["change_units_pct"], o["utility_bruta_month_cop"], o["utility_difference_vs_keep_cop"],
                          *o["range_utility_difference_cop"], dmax, o["discounts_control"]["floor_net_price"], s["elasticity"]["used"]])
    inputs = sorted({q for s in sims for q in s["query_ids"]})
    query = reg.record_calculation(
        "price_simulation", cutoff, {"alert_id": alert.alert_id, **{k: v for k, v in r.items() if v is not None},
                                     "input_queries": inputs},
        columns, rows, model.FORMULA_ID + "@" + config.DETECTOR_VERSION)
    return {"skus": sims, "query_id": query.query_id, "inputs": inputs, "constraints": r}


def price_alternatives(sim: dict) -> list[Alternative]:
    sims, qid = sim["skus"], sim["query_id"]
    qids = [qid]  # the simulation lists its input queries in its parameters
    if not sims:
        return []
    el = sims[0]["elasticity"]
    assumptions = [
        f"Elasticidad precio-demanda {el['used']} (estimada en datos {el['data_estimated']}, a priori {el['a_priori']})",
        f"Demanda base de los últimos {config.DEMAND_DAYS} días y la misma mezcla de segmentos y descuentos",
        "Utilidad bruta mensual frente a mantener el precio actual",
    ]

    e_low, e_high = sims[0]["sensitivity_elasticity"]
    assumptions.append(f"Prueba de sensibilidad con elasticidad entre {e_low} y {e_high}")
    few = [s["sku"] for s in sims if s["demand_with_few_data"]]
    if few:
        assumptions.append(f"Demanda base con pocas ventas en {', '.join(few)}: la proyección es menos confiable")

    def sensitivity(option_by_sku) -> list[str]:
        low = sum(s["options"][option_by_sku(s)]["range_utility_difference_cop"][0] for s in sims)
        high = sum(s["options"][option_by_sku(s)]["range_utility_difference_cop"][1] for s in sims)
        note = f"Según la elasticidad, la utilidad mensual frente a mantener va de {_cop(low)} a {_cop(high)}"
        return [note + (": con la elasticidad más alta esta opción pierde utilidad" if low < 0 else "")]

    def prices(option_by_sku):
        rows, total = [], 0
        for s in sims:
            o = s["options"][option_by_sku(s)]
            total += o["utility_difference_vs_keep_cop"]
            rows.append({"sku": s["sku"], "option": o["option"], "current_price": s["current_list_price"],
                          "new_price": o["list_price"], "change_pct": o["price_change_pct"],
                          "expected_margin_pct": o["expected_margin_pct"],
                          "max_discount_pct": {k: v["max_discount_pct"]
                                                   for k, v in o["discounts_control"]["by_segment"].items()},
                          "floor_net_price": o["discounts_control"]["floor_net_price"],
                          "current_cost": s["current_cost"]})
        return rows, total

    base = {"max_rise_pct": sims[0]["max_rise_pct"], "target_margin_pct": sims[0]["target_margin_pct"]}
    out = []
    sug, total_sug = prices(lambda s: s["suggested_option"])
    change = [p for p in sug if p["new_price"] != p["current_price"]]
    if change:
        staggered = [p["sku"] for p in sug if p["option"] == "D"]
        desc = "Subir en borrador el precio de lista de " + ", ".join(
            f"{p['sku']} a {_cop(p['new_price'])} (+{_pct(p['change_pct'])})" for p in change)
        desc += " y fijar el descuento máximo por segmento"
        if staggered:
            desc += f"; {', '.join(staggered)} sube en dos pasos y se revisa en 30 días"
        risks = [f"{s['sku']}: llegar al margen mínimo exige +{_pct(s['options']['A']['price_change_pct'])}"
                   for s in sims if s["suggested_option"] == "D"]
        out.append(_alt("draft_price_adjustment", desc, {**base, "prices": sug}, total_sug,
                        model.FORMULA_ID, assumptions, qids, risks + sensitivity(lambda s: s["suggested_option"])))
        after, total_after = prices(lambda s: "B")
        if any(p["new_price"] != q["new_price"] for p, q in zip(after, sug)):
            out.append(_alt("pass_on_price_rise", "Trasladar toda el alza de costo al precio de lista: " + ", ".join(
                f"{p['sku']} a {_cop(p['new_price'])} (+{_pct(p['change_pct'])})" for p in after),
                {**base, "prices": after}, total_after, model.FORMULA_ID, assumptions, qids,
                ["Mayor riesgo de perder volumen frente a la competencia"] + sensitivity(lambda s: "B")))
        recup = sum(s["base_month_units"] * (s["current_cost"] - s["cost_when_price_was_set"]) for s in sims)
        prov = sims[0]["supplier_id"]
        out.append(_alt("renegotiate_supplier", f"Pedir a {prov} volver al costo anterior o cotizar un proveedor alterno, "
                        "sin cambiar todavía el precio de venta",
                        {"supplier_id": prov, "target_costs": {s["sku"]: s["cost_when_price_was_set"] for s in sims}},
                        recup, "monthly_recoverable_margin_if_cost_returns",
                        ["Unidades del mes base por la diferencia entre el costo actual y el anterior"], qids,
                        ["Mientras se negocia, las ventas siguen con el margen reducido"]))
    else:
        out.append(_alt("fijar_sku_max_discount", "Mantener el precio y fijar el descuento máximo por segmento: " + ", ".join(
            f"{p['sku']} hasta {_pct(min(p['max_discount_pct'].values()))}" for p in sug),
            {**base, "prices": sug}, 0, model.FORMULA_ID, assumptions, qids,
            ["El precio actual ya cumple el margen con la mezcla de descuentos reciente"]))
    return out[:3]


# ----------------------------------------------------------------------------------------
# Discounts, off-list price and below-cost sale
# ----------------------------------------------------------------------------------------
def discount_alternatives(reg: Record, alert: Alert) -> list[Alternative]:
    vid, cutoff = alert.entity.entity_id, alert.simulated_date
    q = reg.execute("discounts_outside_week_policy", cutoff, salesperson_id=vid)
    q_caps = reg.execute("caps_and_margins", cutoff)
    last = q.rows[-4:]
    monthly = sum(r["excess_discount_cop"] for r in last) / max(len(last), 1) * 4
    streak = next((m.value for m in alert.metrics if m.name == "consecutive_weeks"), 0)
    assumptions = ["Promedio semanal del descuento en exceso de las últimas 4 semanas con líneas fuera de política, por 4"]
    caps = {r["segment"]: r["discount_cap_pct"] for r in q_caps.rows}
    out = []
    if streak >= config.PENALTY_CONSECUTIVE_WEEKS:
        out.append(_alt("quote_authority_withdrawal", f"Quitar a {vid} la facultad de cotizar sin revisión previa de Control "
                        "Comercial", {"salesperson_id": vid, "since": cutoff.isoformat()}, monthly, "avoided_monthly_excess",
                        assumptions, [q.query.query_id]))
    out.append(_alt("discount_block_over_cap", f"Bloquear en el cotizador de {vid} todo descuento sobre el tope del "
                    "segmento sin aprobación especial", {"salesperson_id": vid, "caps_pct": caps}, monthly,
                    "avoided_monthly_excess", assumptions, [q.query.query_id, q_caps.query.query_id]))
    return out


def list_price_alternatives(reg: Record, alert: Alert) -> list[Alternative]:
    sku, cutoff = alert.entity.entity_id, alert.simulated_date
    q = reg.execute("price_vs_list", cutoff, days=config.PRICE_WINDOW_DAYS, sku=sku)
    q_lp = reg.execute("sku_prices_list", cutoff, sku=sku)
    h, list_price = q.rows[0], q_lp.rows[-1]["list_price"]
    out = [_alt("loaded_wrongly_price_correction", f"Revisar y corregir el precio cargado de {sku} para que vuelva al de "
                f"lista ({_cop(list_price)}) y confirmar si hubo una promoción autorizada",
                {"sku": sku, "current_list_price": list_price}, h["difference_cop"], "difference_vs_list",
                [f"Diferencia frente a la lista en los últimos {config.PRICE_WINDOW_DAYS} días"],
                [q.query.query_id, q_lp.query.query_id])]
    if h["lines_below_cost"]:
        out.append(_alt("below_cost_sales_review", f"Escalar a Gerencia General las {h['lines_below_cost']} líneas de "
                        f"{sku} vendidas bajo el costo", {"sku": sku}, h["loss_below_cost_cop"], "loss_below_cost",
                        ["Diferencia entre costo y valor neto de las líneas bajo costo"], [q.query.query_id]))
    return out


def below_cost_alternatives(reg: Record, alert: Alert) -> list[Alternative]:
    q = reg.execute("sale_below_cost", alert.simulated_date, days=config.PRICE_WINDOW_DAYS)
    ent = alert.entity.entity_id
    rows = [r for r in q.rows if ent in (r["sku"], r["salesperson_id"], r["supplier_id"])]
    loss = sum(r["loss_cop"] for r in rows)
    return [_alt("below_cost_sales_review", f"Escalar a Gerencia General las ventas bajo costo de {ent}",
                 {"entity": ent}, loss, "loss_below_cost", ["Pérdida registrada en la ventana"],
                 [q.query.query_id])]


def build(reg: Record, alert: Alert, constraints: dict | None = None) -> tuple[list[Alternative], dict | None]:
    """Allowed alternatives for the alert (1 to 3) and, if applicable, the price simulation."""
    if alert.type in _PRICE:
        sim = prices_simulation(reg, alert, constraints)
        return price_alternatives(sim), sim
    if alert.type == AlertType.discount_outside_policy:
        return discount_alternatives(reg, alert), None
    if alert.type == AlertType.price_outside_list:
        return list_price_alternatives(reg, alert), None
    return below_cost_alternatives(reg, alert), None


# ----------------------------------------------------------------------------------------
# Guardrails for "edit" (plan, section 7 step 8)
# ----------------------------------------------------------------------------------------
def validate_params(action_id: str, parameters: dict, alternative: Alternative, caps: dict[str, float]) -> list[str]:
    """Errors that prevent approving the edited parameters (empty = it can be executed as a draft)."""
    errors = []
    if action_id not in CATALOG:
        return [f"La acción {action_id} no está en el catálogo"]
    if action_id in ("draft_price_adjustment", "pass_on_price_rise", "fijar_sku_max_discount"):
        original = {p["sku"]: p for p in alternative.parameters.get("prices", [])}
        for p in parameters.get("prices", []):
            o = original.get(p.get("sku"))
            if not o:
                errors.append(f"El SKU {p.get('sku')} no es parte de esta alerta")
                continue
            new = float(p.get("new_price", o["new_price"]))
            if new < o["current_price"]:
                errors.append(f"{o['sku']}: el borrador no puede bajar el precio de lista")
            worst = (max(caps.values()) + config.SPECIAL_APPROVAL_POINTS) / 100
            if new * (1 - worst) < o["current_cost"]:
                errors.append(f"{o['sku']}: con el descuento máximo aprobable ({round(100 * worst)}%) quedaría bajo el costo")
            for seg, d in (p.get("max_discount_pct") or {}).items():
                if seg in caps and float(d) > caps[seg]:
                    errors.append(f"{o['sku']}: el descuento máximo de {seg} supera el tope de la política ({caps[seg]}%)")
    return errors
