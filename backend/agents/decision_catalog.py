"""Deterministic option matrix. Existing scenario functions still own financial calculations."""
from datetime import timedelta
from typing import Literal

from pydantic import BaseModel

from agents.actions import ARREARS_ACTIONS, arrears_bucket, rows
from agents.scenarios import SCENARIOS
from agents.stockout import _mandatory
from contracts.agentic import DecisionOption, OptionType
from contracts.package import ActionStep, Alternative

RECEIVABLES = {'growing_arrears', 'overdue_receivables', 'over_credit_limit', 'receivables_concentration'}
ROLES = {str(t): (['commercial', 'management'] if str(t) == 'churning_customer' else
                 ['receivables', 'management'] if str(t) in RECEIVABLES else ['management']) for t in SCENARIOS}
MANDATORY_QUERIES = {
    **{t: {'customer_exposure', 'receivables_aging', 'arrears_detection', 'arrears_rule'} for t in RECEIVABLES},
    'churning_customer': {'customer_activity', 'churn_signals', 'receivables_context', 'usual_products'},
    'discount_outside_policy': {'week_discounts_control', 'price_common_pattern'},
    'erosion_margin': {'supplier_price_review', 'price_options', 'drift_line_costs', 'kpi_line_margin', 'sku_margin_bridge'},
    'price_outside_list': {'price_outside_sku_list'},
    'stockout_stock': {'sku_replenishment', 'replenishment_options'},
}


class CatalogResult(BaseModel):
    status: Literal['available', 'no_intervention_needed', 'missing_evidence', 'policy_blocked']
    alternatives: list[Alternative] = []
    options: list[DecisionOption] = []
    obligations: list[str] = []
    evidence_refs: list[str] = []
    missing: list[str] = []


def _first(by_name, name):
    q = by_name.get(name)
    return rows(q)[0] if q is not None and q.rows else None


def _no_trigger(alert, by_name):
    """Only positive, current observations can establish absence of the trigger."""
    t = str(alert.type)
    if t == 'discount_outside_policy':
        return (_first(by_name, 'week_discounts_control') or {}).get('result') == 'PASA'
    if t == 'churning_customer':
        a, s = _first(by_name, 'customer_activity'), _first(by_name, 'churn_signals')
        return bool(a and s and a.get('violates_cadence_rule') is False and s.get('num_signals') == 0)
    if t == 'erosion_margin' and 'supplier_price_review' in by_name:
        records = rows(by_name['supplier_price_review'])
        return bool(records) and all(r.get('reviewed_list') is True and not r.get('lines_below_cost_from_rise') for r in records)
    if t == 'stockout_stock':
        r = _first(by_name, 'sku_replenishment')
        return bool(r and r.get('coverage_days') is not None and r.get('min_coverage_days') is not None
                    and r['coverage_days'] >= r['min_coverage_days'] and not r.get('overdue_po')
                    and r.get('status') not in ('critical', 'in_danger'))
    if t in RECEIVABLES:
        e = _first(by_name, 'customer_exposure')
        if not e or any(e.get(k) is None for k in ('max_overdue_days', 'open_balance_cop', 'credit_limit_cop')):
            return False
        clear = (e['max_overdue_days'] or 0) <= 0 and e['open_balance_cop'] <= e['credit_limit_cop']
        if t == 'growing_arrears':
            rule = _first(by_name, 'arrears_rule') or _first(by_name, 'arrears_detection') or {}
            return clear and (rule.get('trigger_active') is False or
                             rule.get('sufficient_history') is True and rule.get('deterioration_alert') is False or
                             rule.get('increase_pct') is not None and rule['increase_pct'] <= 50)
        return clear and (t != 'receivables_concentration' or e.get('pct_total_overdue', 100) <= 10)
    return False


def _required_steps(alert, by_name, alternatives):
    t = str(alert.type)
    if t == 'churning_customer':
        return [], []
    if t in RECEIVABLES:
        e = _first(by_name, 'customer_exposure') or {}
        bucket = arrears_bucket(e.get('max_overdue_days'))
        required = [a.action_id for a in ARREARS_ACTIONS if a.bucket == bucket]
        if e.get('open_balance_cop', 0) > e.get('credit_limit_cop', 0):
            required.append('review_credit_limit')
        return required, []
    if t == 'stockout_stock':
        r = _first(by_name, 'sku_replenishment')
        return [], _mandatory(r) if r else []
    if alternatives:
        # Every existing variant includes its mandatory prefix. Intersection preserves those exact steps.
        common = {(p.type, p.description, p.owner) for p in alternatives[0].steps}
        for a in alternatives[1:]:
            common &= {(p.type, p.description, p.owner) for p in a.steps}
        return [], [(p.type, p.description, p.owner) for p in alternatives[0].steps
                    if (p.type, p.description, p.owner) in common]
    if t == 'discount_outside_policy':
        r = _first(by_name, 'week_discounts_control')
        if r and r.get('result') == 'NO PASA':
            return [], [('task', 'Aplicar las medidas obligatorias de COM-POL-002: notificación, registro de no conformidad, '
                         'revisión previa y escalamiento bajo costo cuando correspondan.', 'Gerencia Comercial')]
    if t == 'erosion_margin':
        r = _first(by_name, 'supplier_price_review')
        if r and not r.get('reviewed_list'):
            pending = [x for x in rows(by_name['supplier_price_review']) if not x.get('reviewed_list')]
            tasks = [('task', f"Revisar precios de {', '.join(x['sku'] for x in pending)}; respetar el plazo "
                      f"exigido por OPE-POL-007 ({pending[0].get('deadline', 'pendiente de confirmar')}).", 'Comercial')]
            if any(x.get('lines_below_cost_from_rise') for x in pending):
                tasks.append(('task', 'Escalar a Gerencia General las ventas bajo costo para verificar aprobación escrita.',
                              'Gerencia General'))
            return [], tasks
    return [], []


def _with_required(alternatives, required):
    if not required:
        return alternatives
    by_id = {a.action_id: a for a in alternatives}
    if not set(required) <= by_id.keys():
        return []
    result = []
    for original in alternatives:
        ids = list(dict.fromkeys([*required, original.action_id]))
        if len(ids) == 1 and 'review_credit_limit' not in ids:
            result.append(original)
            continue
        ident = 'required__' + '__'.join(ids) if len(ids) > 1 else ids[0]
        if any(a.action_id == ident for a in result):
            continue
        a = original.model_copy(deep=True)
        a.action_id = ident
        a.components = ids
        a.description = ' '.join(by_id[i].description for i in ids)
        a.parameters = {**a.parameters, 'note': '', 'term_days': 2}
        a.steps = [ActionStep(step_id=f'{ident}-{j}', type='commercial_condition' if i in
                   ('cash_only_orders', 'dispatches_block') else 'contact_draft' if i in
                   ('payment_reminder', 'payment_agreement_call') else 'task',
                   description=by_id[i].description, owner=by_id[i].owner,
                   depends_of=[f'{ident}-{j-1}'] if j else []) for j, i in enumerate(ids)]
        if 'review_credit_limit' in ids:
            a.steps.append(ActionStep(step_id=f'{ident}-credit', type='commercial_condition',
                description='No autorizar pedidos que excedan el cupo sin aprobación de Dirección Financiera; '
                            'la revisión no aumenta el cupo.', owner='Dirección Financiera',
                depends_of=[a.steps[-1].step_id]))
        a.expected_impact.query_ids = list(dict.fromkeys(q for i in ids for q in by_id[i].expected_impact.query_ids))
        result.append(a)
    return result[:3]


def build_catalog(alert, queries, *, force_missing=None):
    scenario = SCENARIOS[alert.type]
    by_name = {q.name: q for q in queries.values()}
    refs = [q.query_id for q in queries.values() if q.name in MANDATORY_QUERIES[str(alert.type)]]
    missing = list(force_missing or [])
    t = str(alert.type)
    required_queries = ({'customer_exposure', 'receivables_aging'} if t in RECEIVABLES else
        {'customer_activity', 'churn_signals', 'receivables_context', 'usual_products'} if t == 'churning_customer' else
        {'week_discounts_control', 'price_common_pattern'} if t == 'discount_outside_policy' else
        {'sku_replenishment', 'replenishment_options'} if t == 'stockout_stock' else
        {'price_outside_sku_list'} if t == 'price_outside_list' else
        {'supplier_price_review', 'price_options'} if 'supplier_price_review' in by_name else
        {'drift_line_costs'} if 'drift_line_costs' in by_name else {'kpi_line_margin', 'sku_margin_bridge'})
    missing += [f'Consulta obligatoria ausente: {n}' for n in sorted(required_queries - by_name.keys())]
    missing += [f'Consulta incompleta u obsoleta: {q.name}' for q in queries.values()
                if q.name in MANDATORY_QUERIES[t] and (q.trimmed or q.cutoff_date != alert.simulated_date)]
    no_trigger = _no_trigger(alert, by_name) and not missing
    alternatives = []
    blocked = False
    if not no_trigger:
        try:
            alternatives = scenario.alternatives(queries)
        except ValueError as exc:
            blocked = True
            missing.append(f'Restricción de política: {exc}')
        except (KeyError, IndexError) as exc:
            missing.append(f'Evidencia requerida ausente: {exc}')
    required, steps = _required_steps(alert, by_name, alternatives)
    obligations = [*required, *(description for _, description, _ in steps)] if not no_trigger else []
    alternatives = _with_required(alternatives, required)
    if not alternatives and steps and not missing and not no_trigger:
        from contracts.package import ExpectedImpact
        # Known, executable duties survive absence of a quantified commercial alternative.
        ident = 'apply_mandatory_measures'
        parameters = {'note': '', 'term_days': 1}
        if t == 'stockout_stock':
            row = _first(by_name, 'sku_replenishment')
            parameters.update(sku=row['sku'], warehouse_id=row['warehouse_id'])
        alternatives = [Alternative(action_id=ident, description='Cumplir las gestiones obligatorias pendientes.',
            parameters=parameters, allowed_roles=ROLES[t], allowed_by='Obligaciones del escenario vigente',
            owner='Gerencia', steps=[ActionStep(step_id=f'{ident}-{i}', type=kind, description=description,
                owner=owner, depends_of=[f'{ident}-{i-1}'] if i else []) for i,(kind,description,owner) in enumerate(steps)],
            expected_impact=ExpectedImpact(formula_id='mandatory_tasks_without_quantified_benefit',
                query_ids=refs, nature='not_quantified'))]
    if blocked:
        status = 'policy_blocked'
        alternatives = []
    elif missing:
        status = 'missing_evidence'
        alternatives = []
    elif no_trigger:
        status = 'no_intervention_needed'
        alternatives = []
    elif alternatives:
        status = 'available'
    else:
        status = 'policy_blocked' if obligations else 'missing_evidence'
        missing.append('No hay alternativas verificables; esto no demuestra que no corresponda actuar.')
    options = [DecisionOption(option_id=a.action_id, decision_type=OptionType.ACT, action_id=a.action_id,
        rationale=a.description, parameters=a.parameters, evidence_refs=list(dict.fromkeys([*refs, *a.expected_impact.query_ids])),
        allowed_roles=ROLES[str(alert.type)], constraints=a.constraints, obligations=obligations) for a in alternatives]
    kinds = ([OptionType.NO_ACTION] if no_trigger else
             [OptionType.ESCALATE] if obligations and not alternatives else
             [] if obligations else [OptionType.INVESTIGATE, OptionType.REQUEST_INFORMATION, OptionType.ESCALATE])
    if not obligations and status in ('available', 'no_intervention_needed'):
        kinds += [OptionType.WAIT, OptionType.MONITOR]
    for kind in kinds:
        review = alert.simulated_date + timedelta(days=7) if kind in (OptionType.WAIT, OptionType.MONITOR) else None
        options.append(DecisionOption(option_id=kind.value.lower(), decision_type=kind,
            rationale={'NO_ACTION': 'La evidencia actual acredita que no corresponde una intervención adicional.',
                       'WAIT': 'Esperar y revisar al vencimiento.', 'MONITOR': 'Monitorizar y revisar al vencimiento.'}.get(
                           kind.value, 'Solicitar revisión de la evidencia pendiente sin levantar restricciones.'),
            allowed_roles=ROLES[str(alert.type)], evidence_refs=refs, uncertainties=missing,
            obligations=obligations, review_on=review))
    return CatalogResult(status=status, alternatives=alternatives, options=options, obligations=obligations,
                         evidence_refs=refs, missing=missing)
