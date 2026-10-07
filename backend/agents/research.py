"""Bounded harness: adaptive tool selection, per-snapshot cache, no free SQL."""
from agents.errors import AgentFailure

TOOLS=('receivables_context','usual_products','purchases_history',
             'mix_and_migration','basket_prices','previous_arrears')
SCENARIO_TOOLS = {
    **{t: ('arrears_detection','arrears_rule','payment_days_trend','receivables_aging','customer_exposure')
       for t in ('growing_arrears','overdue_receivables','over_credit_limit','receivables_concentration')},
    'discount_outside_policy': ('week_discounts_control','price_common_pattern'),
    'erosion_margin': ('supplier_price_review','price_options','drift_line_costs','kpi_line_margin','sku_margin_bridge'),
    'price_outside_list': ('price_outside_sku_list',),
    'stockout_stock': ('sku_replenishment','replenishment_options'),
}
CHURN_EVIDENCE=('customer_activity','commercial_exposure','churn_windows','churn_signals','churn_cohorts')


class CustomerEvidence:
    def __init__(self, source, backing=None):
        self.source=source; self.backing=backing

    def __call__(self,alert,scenario):
        if alert.type!='churning_customer':
            if scenario.from_snapshot and not (scenario.prefers_sql and self.backing):
                return scenario.from_snapshot(self.source(alert.simulated_date),alert)
            if self.backing is None: raise AgentFailure('data_unavailable','La fuente no soporta este escenario')
            return self.backing(alert,scenario)
        s=self.source(alert.simulated_date)
        return [s.query(n,alert.entity.entity_id) for n in (*CHURN_EVIDENCE, 'receivables_context', 'usual_products')]

    def available_tools(self, alert, queries):
        known = {q.name for q in queries.values()}
        names = TOOLS if alert.type == 'churning_customer' else SCENARIO_TOOLS.get(str(alert.type), ())
        return [n for n in names if n not in known]

    def run_tool(self, alert, name):
        from agents.scenarios import SCENARIOS
        names = TOOLS if alert.type == 'churning_customer' else SCENARIO_TOOLS.get(str(alert.type), ())
        if name not in names:
            raise AgentFailure('tool_not_allowed', 'La herramienta no pertenece al escenario')
        if alert.type == 'churning_customer':
            return [self.source(alert.simulated_date).query(name, alert.entity.entity_id)]
        return [q for q in self(alert, SCENARIOS[alert.type]) if q.name == name]

    def revalidate(self, alert, scenario, dependencies):
        if refresh := getattr(self.source, 'refresh', None):
            refresh()
        queries = (self.backing.revalidate(alert, scenario, dependencies) if scenario.prefers_sql and
                   self.backing and hasattr(self.backing, 'revalidate') else self(alert, scenario))
        known = {q.name for q in queries}
        for dependency in dependencies:
            # The offer and the related cases are rebuilt by their owners (offers module and decision graph).
            if dependency.name not in known and dependency.name not in ('retention_offer', 'related_alerts'):
                queries.extend(self.run_tool(alert, dependency.name))
                known.add(dependency.name)
        return queries
