"""Shared test doubles: a scripted Claude and valid responses for alert A-0001."""

from typing import Any

from agents.models import Response


class FakeClaude:
    """Answers by schema name following a script; never uses the network."""

    def __init__(self, script: dict[str, list[Any]]) -> None:
        self.script = {name: list(responses) for name, responses in script.items()}
        self.calls: list[dict[str, Any]] = []

    def structured(self, *, model, system, messages, schema, max_tokens=16000):
        self.calls.append({"model": model, "schema": schema.__name__, "system": system,
                              "messages": [dict(m) for m in messages]})
        next_item = self.script[schema.__name__].pop(0)
        if isinstance(next_item, Exception):
            raise next_item
        return Response(data=schema.model_validate(next_item), model=model,
                         input_tokens=1000, output_tokens=200, cost_usd=0.004)


# Figures taken from the example queries of A-0001 (Q-0001 trend, Q-0002 aging, Q-0003 exposure).
def analysis_ok() -> dict[str, Any]:
    return {
        "what_happened": "Desde abril de 2026 los días de pago subieron mes a mes hasta 65,9 días.",
        "cause": {"text": "Deterioro sostenido del pago: de 29,8 días en diciembre a 65,9 en julio.",
                  "confidence": "high", "query_ids": ["Q-0001"]},
        "claims": [
            {"text": "En julio pagó en promedio a 65,9 días.", "values": [65.9], "query_id": "Q-0001",
             "references": [{"column": "avg_payment_days", "row": 9, "value": 65.9, "unit": "días",
                              "entity": "C0496", "cutoff_date": "2026-09-30"}]},
            {"text": "Su saldo vencido es el 14,1% del vencido total.", "values": [14.1], "query_id": "Q-0003",
             "references": [{"column": "pct_total_overdue", "row": 0, "value": 14.1, "unit": "%",
                              "entity": "C0496", "cutoff_date": "2026-09-30"}]},
        ],
        "risks_and_assumptions": ["Agosto y septiembre aún tienen facturas sin pagar."],
    }


def invented_analysis() -> dict[str, Any]:
    analysis = analysis_ok()
    analysis["claims"] = [{"text": "Hoy paga un 121% más tarde que antes.", "values": [121.0], "query_id": "Q-0001"}]
    return analysis


def drafting_ok(action: str = "required__cash_only_orders__review_credit_limit") -> dict[str, Any]:
    return {"recommended_action": action,
            "summary": "C0496 paga cada vez más tarde y tiene $ 13.929.947 en el tramo de 31 a 60 días.",
            "risks": ["Pasar a contado puede reducir sus compras."]}


def decider_ok(action: str = "cash_only_orders", probability: float = 0.82) -> dict[str, Any]:
    return {"action_id": action, "action_probability": probability, "meets_policy": True,
            "meets_probability": 0.9, "sufficient_evidence": True, "evidence_probability": 0.85,
            "urgency": "high", "excerpts_with_instructions": []}


def script_ok() -> dict[str, list[Any]]:
    return {"LlmAnalysis": [analysis_ok()], "StrategistDrafting": [drafting_ok()], "DeciderResponse": [decider_ok()]}
