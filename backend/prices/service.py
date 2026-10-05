"""Module facade for platform and agents: detect, propose, go back, edit and execute as a draft."""

from __future__ import annotations

from datetime import date

from contracts.alert import Alert
from contracts.query import RecordedQuery
from contracts.package import Alternative, DecisionPackage
from prices import actions, chat, detectors, executor, graph
from prices.queries import Record
from prices.source import Source, default_source

STRATEGY_PARAMS = ("max_rise_pct", "target_margin_pct")


class PricesModule:
    def __init__(self, source: Source | None = None):
        self.reg = Record(source or default_source())

    @property
    def queries(self) -> dict[str, RecordedQuery]:
        return self.reg.queries

    def detect(self, cutoff: date) -> list[Alert]:
        """Domain Lookout at the simulated day."""
        return detectors.detect(self.reg, cutoff)

    def propose(self, alert: Alert, external_texts: dict[str, str] | None = None) -> graph.Result:
        """Evidence → Analyst → Verifier → Strategy. The alert is ready for `proposal`."""
        return graph.process(self.reg, alert, external_texts=external_texts)

    def regenerate(self, alert: Alert, package: DecisionPackage, **constraints) -> graph.Result:
        """"Go back one step": new version of the package with other conditions (maximum rise, target margin)."""
        return graph.regenerate(self.reg, alert, package, constraints)

    def edit(self, alert: Alert, package: DecisionPackage, action_id: str,
               parameters: dict) -> tuple[Alternative | None, list[str]]:
        """"Edit" decision: applies the human's parameters to the alternative and passes the guardrails."""
        base = next((a for a in package.alternatives if a.action_id == action_id), None)
        if base is None:
            return None, [f"La acción {action_id} no está entre las alternativas"]
        if any(k in parameters for k in STRATEGY_PARAMS):
            new = self.regenerate(alert, package, **{k: parameters[k] for k in STRATEGY_PARAMS if k in parameters})
            base = next((a for a in new.package.alternatives if a.action_id == action_id), base)
        edited = base.model_copy(deep=True)
        if "prices" in parameters:
            by_sku = {p["sku"]: p for p in parameters["prices"]}
            edited.parameters["prices"] = [{**p, **by_sku.get(p["sku"], {})} for p in base.parameters.get("prices", [])]
        caps = {r["segment"]: r["discount_cap_pct"] for r in
                 self.reg.execute("caps_and_margins", alert.simulated_date).rows}
        errors = actions.validate_params(action_id, edited.parameters, base, caps)
        return (None if errors else edited), errors

    def effects(self, alert: Alert, alternative: Alternative) -> list[dict]:
        return executor.effects(alert, alternative)

    def active_follows(self, alert: Alert, cutoff: date) -> bool:
        return executor.active_follows(self.reg, alert, cutoff)

    def ask_margin(self, text: str, cutoff: date) -> dict:
        return chat.ask_margin(self.reg, text, cutoff)
