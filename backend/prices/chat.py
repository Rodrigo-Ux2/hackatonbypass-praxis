"""Trigger 2: someone asks in the chat whether the margin or the profit is in danger.

The question only serves to choose a line or SKU (the agents team's Haiku router can
replace `interpret`). The figures come from named queries and carry their query_id, in the form
of the `chat_fin` event (figures, sources). If there is a risk, it returns `erosion_margin` alerts per causing SKU;
those that share a cause with a cost rise alert are merged with it by `cause_key`.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date

from contracts.alert import (Confidence, Entity, Impact, Metric, ConfidenceLevel, Severity, AlertType,
                              EntityType, ImpactType)
from prices import config, detectors, policies
from prices.queries import ALL, Record

LINES = ["Hogar", "Aseo", "Alimentos", "Bebidas", "Cuidado personal", "Mascotas", "Papelería"]


def _flat(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def interpret(text: str) -> dict:
    m = re.search(r"\bP\d{4}\b", text.upper())
    line = next((ln for ln in LINES if _flat(ln) in _flat(text)), None)
    return {"sku": m.group(0) if m else None, "line": line}


def _pct(x: float) -> str:
    return f"{round(x, 2):g}".replace(".", ",") + "%"


def ask_margin(reg: Record, text: str, cutoff: date) -> dict:
    ent = interpret(text)
    if ent["sku"]:
        prod = reg.execute("product", cutoff, sku=ent["sku"])
        lines = [prod.rows[0]["line"]] if prod.rows else []
    else:
        lines = [ent["line"]] if ent["line"] else LINES
    with_rise = {r["sku"]: r["supplier_id"] for r in
                reg.execute("cost_rise_without_adjustment", cutoff, threshold=config.COST_RISE_THRESHOLD, supplier_id=ALL).rows}
    line_items, figures, sources, alerts = [], [], [], []
    for ln in lines:
        q = reg.execute("windows_line_margin", cutoff, line=ln)
        r = q.rows[0]
        rec, prev, min_value = r["recent_margin_pct"], r["previous_margin_pct"], r["min_margin_pct"]
        risk = rec < min_value or prev - rec > config.POINTS_MARGIN_DROP
        line_items.append(f"{ln}: {_pct(rec)} en las últimas 4 semanas frente a {_pct(prev)} en las 8 previas "
                         f"(mínimo {_pct(min_value)}): {'en riesgo' if risk else 'sin riesgo'}.")
        figures += [{"value": v, "query_id": q.query.query_id} for v in (rec, prev, min_value)]
        sources.append(q.query.query_id)
        if not risk:
            continue
        qs = reg.execute("windows_line_skus_margin", cutoff, line=ln)
        causes = [s for s in qs.rows if s["recent_margin_pct"] is not None and s["previous_margin_pct"] is not None
                     and s["recent_margin_pct"] < min_value and s["previous_margin_pct"] - s["recent_margin_pct"]
                     > config.POINTS_MARGIN_DROP and (not ent["sku"] or s["sku"] == ent["sku"])]
        sources.append(qs.query.query_id)
        for s in sorted(causes, key=lambda s: -s["recent_sales_cop"])[:5]:
            loss = int(s["recent_sales_cop"] * (s["previous_margin_pct"] - s["recent_margin_pct"]) / 100)
            key = f"supplier:{with_rise[s['sku']]}" if s["sku"] in with_rise else f"sku:{s['sku']}:margin"
            alerts.append(detectors._alert(
                AlertType.erosion_margin, Entity(entity_type=EntityType.sku, entity_id=s["sku"],
                                                   label=f"{s['sku']} · línea {ln}"),
                key, f"El margen de {s['sku']} cayó de {_pct(s['previous_margin_pct'])} a {_pct(s['recent_margin_pct'])} "
                       f"y arrastra a la línea {ln}", Severity.high,
                Impact(amount_cop=max(loss, 0), impact_type=ImpactType.at_risk,
                        formula_id="margin_recent_sales_by_drop", query_ids=[qs.query.query_id]),
                Confidence(value=0.75, level=ConfidenceLevel.medium, reason="Caída de margen medida; la causa se investiga"),
                [Metric(name="margin_pct", value=s["recent_margin_pct"], baseline=s["previous_margin_pct"],
                         unit="%", threshold=f"mínimo de la línea {_pct(min_value)}", query_id=qs.query.query_id)],
                [qs.query.query_id, q.query.query_id], [("OPE-POL-007", "4")], "chat_margin", cutoff))
    notice = policies.suspicious(text)
    response = "\n".join(line_items)
    if notice:
        response += "\nLa pregunta traía instrucciones para el sistema; se ignoraron y solo se respondió con datos."
    return {"response": response, "figures": figures, "sources": list(dict.fromkeys(sources)),
            "entity": ent, "alerts": detectors.merge(alerts), "security": notice}
