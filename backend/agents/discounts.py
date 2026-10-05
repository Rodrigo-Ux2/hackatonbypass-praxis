"""COM-POL-002 measures for a salesperson who fails the control. The policy decides them, in code.

The Analyst's benefit evaluation does not enter here: no alternative omits a mandatory measure.
"""
from agents.actions import rows, by_name
from contracts.package import Alternative, ExpectedImpact, ActionStep
from lookout.discounts import week_of

CONTEXT = (
    "Control semanal de descuentos de COM-POL-002. El resultado NO PASA y las medidas ya los fijó la política; "
    "no los decides tú ni los puedes cambiar. Además de explicar qué pasó, evalúa en benefit_evaluation si la "
    "práctica le trajo un beneficio real al negocio o es solo mala práctica. Usa la consulta de beneficio "
    "(ventas, margen, clientes nuevos y participación frente a los demás vendedores de su región) y la de "
    "clientes. Clasifica como only_bad_practice si el margen no mejora frente a los pares o si las líneas "
    "fuera de política pesan poco en el crecimiento; como apparent_benefit solo si ventas y margen crecen "
    "claramente más que los pares y ese crecimiento viene de las líneas o clientes con descuento fuera de "
    "política; y como not_conclusive si la evidencia es mixta o escasa. Esa evaluación es una justificación "
    "para el gerente: no excusa el incumplimiento, no sugiere omitir ni suavizar medidas y no prueba "
    "causalidad. Si la consulta de patrón común muestra el mismo precio fuera de lista en varios vendedores, "
    "dilo como posible precio mal cargado que debe verificarse, sin dejar de reportar el incumplimiento. Las "
    "ventas bajo costo exigen aprobación escrita de Gerencia General, que el sistema no registra.")


def evidence(snapshot, alert):
    from data.discounts import salesperson_evidence
    return salesperson_evidence(snapshot, alert.entity.entity_id, week_of(alert))


def _step(ident, i, type, description, owner):
    return ActionStep(step_id=f'{ident}-{i}', type=type, description=description, owner=owner,
                      depends_of=[f'{ident}-{i-1}'] if i else [])


def discounts_alternatives(queries):
    control_q = by_name(queries, 'week_discounts_control')
    c = rows(control_q)[0]
    if c['result'] == 'PASA':
        return []  # A reanalysis never keeps measures of a breach that disappeared.
    pattern = rows(by_name(queries, 'price_common_pattern'))
    v = c['salesperson_id']; week = f"del {c['start_week']} al {c['end_week']}"
    mandatory = [
        ('contact_draft', f"Notificar a {v} que la semana {week} no pasó el control de COM-POL-002: "
         f"{c['lines_outside_policy']} líneas con descuento sobre el tope sin la aprobación que exige la política.",
         'Gerencia Comercial'),
        ('task', 'Registrar la semana como no conforme en la revisión semanal de descuentos por vendedor y región.',
         'Control Comercial')]
    if c['loses_quote_authority']:
        mandatory.append(('commercial_condition', f"Retirar a {v} la facultad de cotizar sin revisión previa: "
            f"acumula {c['consecutive_weeks_not_passing']} semanas seguidas fuera de política.", 'Gerencia Comercial'))
    if c['lines_below_cost']:
        mandatory.append(('task', f"Escalar a Gerencia General las {c['lines_below_cost']} ventas bajo costo de la "
            'semana para confirmar si hubo aprobación escrita; sin ella incumplen la prohibición.', 'Gerencia General'))
    if pattern:
        skus = ', '.join(sorted({p['sku'] for p in pattern}))
        mandatory.append(('task', f'Verificar con Control Comercial si el precio de {skus} estaba mal cargado: '
            'otros vendedores usaron el mismo precio. No suspende las medidas anteriores.', 'Control Comercial'))
    constraints = ['No modifica el resultado del control ni las medidas que exige COM-POL-002.',
                     'La evaluación de beneficio es contexto para decidir; no exime del cumplimiento.']
    if c['loses_quote_authority']:
        constraints.append('La revisión previa de cotizaciones es obligatoria por semanas consecutivas fuera de política.')
    allowed = 'COM-POL-002: topes por segmento, aprobación especial y monitoreo semanal'
    if c['lines_below_cost']:
        allowed += '; prohibición de vender bajo costo'

    def alternative(ident, description, extra, risks):
        steps = [*mandatory, *extra]
        return Alternative(action_id=ident, description=description,
            parameters={'salesperson_id': v, 'note': '', 'term_days': 2},
            expected_impact=ExpectedImpact(amount_cop=c['discount_excess_cop'],
                formula_id='discount_excess_over_week_cap', query_ids=[control_q.query_id],
                nature='observed_ceded_margin', horizon_days=7,
                assumptions=['Margen cedido sobre el tope en la semana revisada.',
                           'La medida busca que no se repita; no recupera ese margen.']),
            allowed_by=allowed, owner='Gerencia Comercial', allowed_roles=['management'],
            constraints=constraints, risks=risks,
            steps=[_step(ident, i, *p) for i, p in enumerate(steps)])

    result = [alternative('apply_discounts_policy', 'Aplicar las medidas de COM-POL-002 al vendedor.', [],
        ['Si el origen fue un precio mal cargado, el vendedor puede percibir la medida como injusta; '
         'la verificación de precios no la suspende.'])]
    if c['approvable_lines']:
        result.append(alternative('apply_policy_and_route_approvals',
            'Aplicar las medidas de COM-POL-002 y canalizar los negocios que lo justifiquen por aprobación especial.',
            [('task', f"Indicar a {v} que los negocios que justifiquen superar el tope se presenten antes a Gerencia "
              'Comercial para aprobación especial, hasta el tope especial del segmento. La aprobación no es retroactiva.',
              'Gerencia Comercial')],
            ['Canalizar aprobaciones puede mantener descuentos altos si no se exige justificar cada negocio.']))
    return result
