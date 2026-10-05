"""Margin alternatives computed in Python and bounded by OPE-POL-007 and COM-POL-002.

Every alternative includes the steps the policy requires (review the price on time, escalate below-cost sales,
verify a wrongly loaded price) and no proposed price falls below cost ÷ (1 − the line's minimum margin).
The Analyst and the Strategist explain and choose; they do not set prices or figures.
"""
import os
from datetime import date

from agents.actions import rows, by_name
from contracts.package import Alternative, ExpectedImpact, ActionStep
from data import margin as m
from data.customers import evidence as record

MARGIN_CONTEXT = (
    "Control de margen de OPE-POL-007 y de la regla de metricas.yaml. Las cifras y la causa las calculó el sistema: "
    "el puente contable reparte la variación del margen entre costo, lista, precio fuera de lista, descuento hasta el "
    "tope, descuento sobre el tope y mezcla, y su suma es exacta. Explica qué pasó con esas cifras. Un alza registrada "
    "en los costos del proveedor sin una nueva vigencia de lista es un hecho observado, no una hipótesis. La reacción "
    "de la demanda a un cambio de precio no está medida en el kit: la banda con elasticidad 1 y 2 es un supuesto "
    "declarado y la simulación de pricing, si aparece, tiene confianza baja y sirve solo de contraste. Los precios de "
    "las alternativas ya cumplen el margen mínimo de la línea; no propongas precios ni cifras nuevas. Si el plazo de "
    "revisión de precio de la política venció, dilo. Una venta bajo costo exige aprobación escrita de Gerencia General, "
    "que el sistema no registra. Si la caída de una línea no tiene causa única, preséntala como diagnóstico pendiente y "
    "no inventes una causa.")

PRICE_CONTEXT = (
    "Ventas de un SKU a un precio unitario menor que la lista vigente sin descuento registrado. OPE-POL-007 pide "
    "precios alineados con los costos y COM-POL-002 prohíbe vender bajo costo sin aprobación escrita de Gerencia "
    "General. Si varios vendedores usan el mismo precio, preséntalo como posible precio mal cargado que debe "
    "verificarse, no como falta de un vendedor. Las medidas a cada vendedor las fija el control semanal de descuentos "
    "en su propio expediente y aquí no se duplican. Explica la fuga de margen con las cifras de la evidencia, sin "
    "afirmar intención ni causalidad.")

PRICE_CONSTRAINTS = ['Ningún precio propuesto queda bajo costo ÷ (1 − margen mínimo de la línea) de OPE-POL-007.',
                        'La lista nueva es un borrador: no se publica sin aprobación.']


def _format_cop(value) -> str:
    return '$ ' + f'{value:,.0f}'.replace(',', '.')


def _pct(value) -> str:
    return f'{value:.1f}'.replace('.', ',') + '%'


def _day(value) -> date:
    return date.fromisoformat(str(value)[:10])


def evidence(snapshot, alert):
    queries = m.episode_evidence(snapshot, alert.episode)
    if m.parts(alert.episode)[0] == 'cost' and os.getenv('MARGEN_SIMULACION_PRICING', '1') != '0':
        queries.append(pricing_simulation(snapshot, queries))
    return queries


def pricing_simulation(snapshot, queries):
    """Optional annex with the CatBoost simulator; if the artifact or the source is missing, it records the reason."""
    review = by_name({q.query_id: q for q in queries}, 'supplier_price_review')
    results = []
    for f in rows(review):
        if f['reviewed_list']:
            continue
        base = {'sku': f['sku'], 'rise_date': f['rise_date'], 'new_cost_cop': f['new_cost_cop']}
        try:
            from pricing.service import simulate_rise
            r = simulate_rise(f['sku'], _day(f['rise_date']), f['new_cost_cop'])
            results.append({**base, 'status': r.status, 'current_price_cop': r.current_price,
                               'recommended_price_cop': r.recommended_price,
                               'viable_min_price_cop': r.viable_min_price,
                               'margin_min_price_cop': r.margin_min_price,
                               'current_demand': r.current_demand, 'estimated_demand': r.estimated_demand,
                               'demand_drop_pct': r.demand_drop_pct, 'current_gain_cop': r.current_gain,
                               'estimated_gain_cop': r.estimated_gain,
                               'used_elasticity': r.curve.used_elasticity, 'data_weight': r.curve.data_weight,
                               'confidence': r.confidence.level, 'indicator_confidence': r.confidence.indicator,
                               'model_id': r.model_id, 'reason': r.reason})
        except Exception as exc:  # the annex never blocks the deterministic alternatives
            results.append({**base, 'status': 'NO_DISPONIBLE', 'reason': f'{type(exc).__name__}: {exc}'[:300]})
    return record('pricing_simulation', snapshot.cutoff, results,
                     {**review.parameters, 'scope': 'Contraste de baja confianza: la elasticidad no está identificada en el kit.'})


def _steps(ident, steps):
    return [ActionStep(step_id=f'{ident}-{i}', type=t, description=d, owner=r,
                       depends_of=[f'{ident}-{i-1}'] if i else []) for i, (t, d, r) in enumerate(steps)]


def margin_alternatives(queries):
    names = {q.name for q in queries.values()}
    if 'supplier_price_review' in names:
        return _rise_alternatives(queries)
    if 'price_outside_sku_list' in names:
        return _price_alternatives(queries)
    if 'drift_line_costs' in names:
        return _drift_alternatives(queries)
    if 'kpi_line_margin' in names:
        return _line_alternatives(queries)
    return []


def _rise_alternatives(queries):
    review = by_name(queries, 'supplier_price_review')
    options_q = by_name(queries, 'price_options')
    pending_items = [f for f in rows(review) if not f['reviewed_list']]
    options = [o for o in rows(options_q) if o['sku'] in {f['sku'] for f in pending_items}]
    if not pending_items or not options:
        return []  # the list was already reviewed or there are no recent sales to estimate: no measures are kept
    for o in options:
        if o['floor_margin_pct'] < o['min_margin_pct']-0.01 or o['previous_margin_pct'] < o['min_margin_pct']-0.01:
            raise ValueError(f"El precio propuesto para {o['sku']} incumple el margen mínimo")
    supplier = review.parameters['supplier_id']
    rise_date = _day(review.parameters['rise_date'])
    r = m.rules(rise_date)
    limit = _day(pending_items[0]['deadline'])
    overdue = pending_items[0]['review_status'] == 'overdue'
    skus = ', '.join(f['sku'] for f in pending_items)
    lines = sorted({o['line'] for o in options})
    term = max(1, min(30, (limit-review.cutoff_date).days)) if not overdue else 1
    if overdue:
        review_task = (f"La revisión del precio de {skus} venció el {limit:%d/%m/%Y}: revisarla de inmediato y registrar el "
                   f"incumplimiento del plazo de {r.business_days_term} días hábiles de OPE-POL-007.")
    else:
        review_task = (f"Revisar el precio de venta de {skus} antes del {limit:%d/%m/%Y}: {supplier} subió el costo más de "
                   f"{_pct(r.rise_threshold_pct)} y OPE-POL-007 exige la revisión en {r.business_days_term} días hábiles.")
    mandatory = [('task', review_task, 'Comercial')]
    below_cost = [f for f in pending_items if f['lines_below_cost_from_rise']]
    if below_cost:
        n = sum(f['lines_below_cost_from_rise'] for f in below_cost)
        mandatory.append(('task', f"Escalar a Gerencia General las {n} ventas bajo costo de "
                             f"{', '.join(f['sku'] for f in below_cost)} desde el alza para confirmar la aprobación escrita; "
                             'sin ella incumplen la prohibición de COM-POL-002.', 'Gerencia General'))
    allowed = 'OPE-POL-007: revisión de precios tras un alza de costo y margen mínimo de la línea'
    if below_cost:
        allowed += '; COM-POL-002: prohibición de vender bajo costo'

    def list_price(key):
        return '; '.join(f"{o['sku']} a {_format_cop(o[f'{key}_list_cop'])} ({'+' if o[f'{key}_increase_pct'] >= 0 else ''}"
                         f"{_pct(o[f'{key}_increase_pct'])}, margen {_pct(o[f'{key}_margin_pct'])})" for o in options)

    def impact(key, nature='estimated_recoverable_margin'):
        total = sum(o[f'{key}_recovery_month_cop'] for o in options)
        band = {e: sum(o[f'{key}_recovery_e{e:g}_month_cop'] for o in options) for e in m.ELASTICITIES}
        return ExpectedImpact(amount_cop=max(0, total), formula_id=f'list_recovery_{key}_constant_volume',
            query_ids=[options_q.query_id, review.query_id], nature=nature, horizon_days=30,
            assumptions=['Margen mensual adicional frente a no ajustar, con el volumen de los últimos 28 días (cota superior).',
                       *(f'Con elasticidad {e:g}: {_format_cop(v)} al mes. Es un supuesto de sensibilidad, no una estimación de los datos.'
                         for e, v in band.items())])

    def alternative(ident, description, key, extra, risks, constraints=()):
        return Alternative(
            action_id=ident, description=description,
            parameters={'supplier_id': supplier, 'skus': [o['sku'] for o in options],
                        'list_prices': {o['sku']: o[f'{key}_list_cop'] for o in options}, 'note': '', 'term_days': term},
            expected_impact=impact(key), allowed_by=allowed, owner='Gerencia Comercial',
            allowed_roles=['management'], constraints=[*PRICE_CONSTRAINTS, *constraints], risks=risks,
            steps=_steps(ident, [*mandatory, *extra]))

    def draft(key):
        return ('commercial_condition', f"Preparar en borrador la nueva lista de {', '.join(lines)}: {list_price(key)}.", 'Comercial')

    notice = ('contact_draft', 'Informar a la fuerza de ventas y a los clientes de mayor volumen el ajuste de lista y su '
             'fecha de vigencia.', 'Gerencia Comercial')
    result = [alternative(
        'adjust_margin_floor_list', f'Ajustar la lista al menor precio que cumple el margen mínimo de {", ".join(lines)}.',
        'floor', [draft('floor'), notice],
        ['Un aumento de esta magnitud puede reducir el volumen; el kit no permite medir cuánto.'])]
    if any(o['previous_list_cop'] > o['floor_list_cop'] for o in options):
        result.append(alternative(
            'restore_previous_margin', 'Ajustar la lista para recuperar el margen que tenía cada SKU antes del alza.',
            'previous', [draft('previous'), notice],
            ['Es el mayor aumento: más riesgo de perder volumen que con el piso de la política.']))
    target = '; '.join(f"{o['sku']} a {_format_cop(o['target_cost_cop'])} (hoy {_format_cop(o['current_cost_cop'])})" for o in options)
    result.append(alternative(
        'floor_and_renegotiate', f'Ajustar la lista al piso de margen y pedir a {supplier} revertir o moderar el alza.', 'floor',
        [draft('floor'), ('contact_draft', f"Solicitar a {supplier} revertir el alza o un costo que permita el margen "
                            f"mínimo al precio actual: {target}.", 'Compras'), notice],
        ['La negociación puede no prosperar; el ajuste de lista sigue siendo necesario para cumplir la política.'],
        ['Si la renegociación prospera, revisar de nuevo la lista antes de publicarla.']))
    return result


def _price_alternatives(queries):
    summary_q = by_name(queries, 'price_outside_sku_list')
    p = rows(summary_q)[0]
    sku, price, list_price = p['sku'], _format_cop(p['unit_price_cop']), _format_cop(p['current_list_cop'])
    mandatory = [('task', f"Verificar con Control Comercial el precio cargado de {sku}: se facturó a {price} con lista "
                     f"vigente de {list_price} y sin descuento registrado.", 'Control Comercial')]
    if p['lines_below_cost']:
        mandatory.append(('task', f"Escalar a Gerencia General las {p['lines_below_cost']} ventas bajo costo de {sku} "
                             'para confirmar la aprobación escrita; sin ella incumplen la prohibición de COM-POL-002.',
                             'Gerencia General'))
    correct = ('commercial_condition', f"Restablecer el precio de lista de {sku} ({list_price}) y bloquear la facturación por "
                'debajo de la lista sin descuento registrado o aprobación especial.', 'Control Comercial')
    allowed = 'OPE-POL-007: precios alineados con los costos'
    if p['lines_below_cost']:
        allowed += '; COM-POL-002: prohibición de vender bajo costo'
    active = p['last_active_7_days']
    impact = ExpectedImpact(
        amount_cop=p['monthly_leak_cop'] if active else p['leak_cop'],
        formula_id='price_leak_outside_list_7d_per_30' if active else 'price_leak_outside_observed_list',
        query_ids=[summary_q.query_id], nature='avoidable_margin_leak' if active else 'observed_ceded_margin',
        horizon_days=30 if active else None,
        assumptions=['Diferencia entre la lista con el descuento registrado y lo facturado.',
                   'Corregir el precio detiene la fuga; no recupera lo ya facturado.'])

    def alternative(ident, description, extra, risks):
        return Alternative(action_id=ident, description=description,
            parameters={'sku': sku, 'note': '', 'term_days': 2}, expected_impact=impact, allowed_by=allowed,
            owner='Control Comercial', allowed_roles=['management'],
            constraints=['Las medidas a cada vendedor siguen en el control semanal de descuentos.'], risks=risks,
            steps=_steps(ident, [*mandatory, correct, *extra]))

    return [alternative('correct_list_price', f'Corregir el precio de {sku} y bloquear precios bajo la lista sin respaldo.', [],
                        ['Si el precio respondía a una negociación no registrada, corregirlo puede afectar a esos clientes.']),
            alternative('correct_and_review_billing',
                        f'Corregir el precio de {sku} y revisar las facturas emitidas con ese precio.',
                        [('task', f"Revisar con {p['salespeople']} y los clientes afectados las facturas emitidas a {price} y "
                          'definir el tratamiento comercial.', 'Gerencia Comercial')],
                        ['Reclamar diferencias ya facturadas puede deteriorar la relación con los clientes.'])]


def _drift_alternatives(queries):
    q = by_name(queries, 'drift_line_costs')
    rows_ = rows(q)
    line = rows_[0]['line']
    r = m.rules(q.cutoff_date)
    low = [f for f in rows_ if f['list_margin_pct'] < f['min_margin_pct']]
    steps = [('task', f"Revisar el precio de venta de {', '.join(f['sku'] for f in rows_)} de {line}: su costo acumula más "
              f"de {_pct(r.rise_threshold_pct)} sobre el costo con que se fijó la lista (OPE-POL-007).", 'Comercial')]
    if low:
        steps.append(('commercial_condition', f"Preparar en borrador la lista de {', '.join(f['sku'] for f in low)} para volver "
                      f"al margen mínimo de {line} ({_pct(low[0]['min_margin_pct'])}).", 'Comercial'))
    return [Alternative(
        action_id='review_prices_by_drift', description=f'Revisar los precios de {line} con costo acumulado sobre el umbral.',
        parameters={'line': line, 'skus': [f['sku'] for f in rows_], 'note': '', 'term_days': 10},
        expected_impact=ExpectedImpact(amount_cop=sum(f['month_lost_margin_cop'] for f in rows_),
            formula_id='drift_cost_by_units_30d', query_ids=[q.query_id], nature='estimated_recoverable_margin',
            horizon_days=30, assumptions=['Alza acumulada del costo por el volumen reciente, si el precio la recupera completa.']),
        allowed_by='OPE-POL-007: revisión de precios tras alza de costo (lectura acumulada) y margen mínimo',
        owner='Comercial', allowed_roles=['management'], constraints=PRICE_CONSTRAINTS,
        risks=['La política no precisa si el 5% es un salto o un acumulado; esta revisión aplica la lectura acumulada.'],
        steps=_steps('review_prices_by_drift', steps))]


def _line_alternatives(queries):
    kpi = by_name(queries, 'kpi_line_margin')
    k = rows(kpi)[0]
    line = k['line']
    names = {'mix': 'mix', 'cost': 'cost', 'list_price': 'list_price', 'outside_list': 'precio fuera de lista',
               'discount': 'discount', 'discount_outside_policy': 'descuento sobre el tope'}
    factors = []
    for f in rows(by_name(queries, 'sku_margin_bridge'))[:3]:
        if f['total_pp'] < 0:
            main = min(names, key=lambda c: f[f'{c}_pp'])
            factors.append(f"{f['sku']} ({names[main]})")
    detail = ', '.join(factors) or 'sin un SKU dominante'
    steps = [('task', f"Revisar con Comercial los factores de la caída del margen de {line}: {detail}.", 'Gerencia Comercial'),
             ('task', 'Si el factor es descuento, contrastarlo con el control semanal de descuentos; si es mezcla o costo, '
              'revisar surtido y precios de los SKU de menor margen.', 'Comercial')]
    return [Alternative(
        action_id='line_margin_diagnosis', description=f'Diagnosticar la caída del margen de {line} con el puente contable.',
        parameters={'line': line, 'note': '', 'term_days': 5},
        expected_impact=ExpectedImpact(amount_cop=None, formula_id='diagnosis_without_quantified_benefit',
            query_ids=[kpi.query_id], nature='not_quantified',
            assumptions=['El diagnóstico no recupera margen por sí mismo; la exposición está en la alerta.']),
        allowed_by='metricas.yaml: margen_pct; OPE-POL-007: margen mínimo de la línea', owner='Gerencia Comercial',
        allowed_roles=['management'], constraints=['No cambia precios ni condiciones sin una nueva propuesta aprobada.'],
        risks=['Sin causa única, una medida general puede castigar SKU o vendedores que no explican la caída.'],
        steps=_steps('line_margin_diagnosis', steps))]
