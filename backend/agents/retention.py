"""Commercial actions. The receivables evidence imposes limits without replacing its case."""
from decimal import Decimal

from agents.actions import rows, by_name
from contracts.package import Alternative, ExpectedImpact, ActionStep
from data.customers import MARGINS, CAPS


def validate_offer(*, segment, line, quantity, price, cost, discount, stock,
                   arrears_days=0, exceeds_credit_limit=False, cash=False, special_approval=False):
    """Simulation without implicit permissions. It does not enable exceptions through generic approval."""
    q,p,c,d=map(lambda x:Decimal(str(x)),(quantity,price,cost,discount))
    if q<=0 or p<=0 or c<0 or d<0 or d>=100: raise ValueError('Valores comerciales inválidos')
    if arrears_days>60: raise ValueError('FIN-POL-004: despachos bloqueados')
    if arrears_days>30 and not cash: raise ValueError('FIN-POL-004: pedidos solo de contado')
    if exceeds_credit_limit and not cash: raise ValueError('Se requiere autorización financiera independiente')
    if stock is None or q>Decimal(str(stock)): raise ValueError('Disponibilidad insuficiente o desconocida')
    if d>CAPS[segment]+(3 if special_approval else 0): raise ValueError('COM-POL-002: descuento no autorizado')
    net=q*p*(1-d/100); margin=net-q*c; margin_pct=100*margin/net
    if margin<0: raise ValueError('Venta bajo costo: requiere expediente de excepción escrito')
    if margin_pct<MARGINS[line]: raise ValueError('OPE-POL-007: margen inferior al mínimo')
    return {'net_sale_cop':round(net),'margin_cop':round(margin),'margin_pct':float(margin_pct),
            'discount_cost_cop':round(q*p-net),'recovery_benefit_cop':None}


def retention_alternatives(queries):
    activity=by_name(queries,'customer_activity'); cid=rows(activity)[0]['customer_id']
    exposure=by_name(queries,'commercial_exposure')
    by_type={q.name:q for q in queries.values()}
    receivables=rows(by_type['receivables_context'])[0] if 'receivables_context' in by_type else None
    products=rows(by_type['usual_products']) if 'usual_products' in by_type else []
    def alternative(ident,description,steps,constraints,risks):
        return Alternative(action_id=ident,description=description,
            parameters={'customer_id':cid,'note':'','term_days':2},
            expected_impact=ExpectedImpact(formula_id='benefit_not_estimable_without_results',
                query_ids=[exposure.query_id],nature='not_quantified',horizon_days=30,
                assumptions=['No existen resultados de intervenciones para estimar una recuperación atribuible.']),
            allowed_by='Catálogo comercial: tarea diagnóstica; no modifica condiciones ni concede excepciones',
            owner='Comercial',allowed_roles=['commercial','management'],risks=risks,constraints=constraints,
            steps=[ActionStep(step_id=f'{ident}-{i}',type=type,description=text,owner=owner,
                     depends_of=[f'{ident}-{i-1}'] if i>0 else [])
                   for i,(type,text,owner) in enumerate(steps)])
    result=[alternative('diagnosis_contact','Contactar al cliente y verificar el motivo del cambio comercial.',
        [('contact_draft','Confirmar necesidades, calendario y posible cambio de canal o vendedor.','Comercial'),
         ('task','Registrar motivo o evidencia faltante y seguir recompra, ventas y margen; '
          'si la causa sigue desconocida, investigar si el patrón persiste o se extiende.','Comercial')],
        ['No promete crédito, descuentos ni disponibilidad.'],
        ['La causa todavía no está confirmada; el contacto consume capacidad y puede ser innecesario si es calendario.',
         'Si el deterioro persiste podrían caer ventas y margen; no se estima pérdida ni recuperación causal.'])]
    groups=rows(by_type['churn_cohorts']) if 'churn_cohorts' in by_type else []
    matching=[g for g in groups if cid in g['affected_customers'].split(', ')]
    if matching:
        dimensions=', '.join(sorted({g['dimension']+': '+g['value'] for g in matching}))
        result.append(alternative('pattern_research','Investigar coincidencias colectivas con causa desconocida.',
            [('task',f'Revisar cohortes compartidas ({dimensions}), cronología y clientes afectados y no afectados.','Comercial'),
             ('task','Contrastar suministro, precios, calendario y atención; registrar evidencia faltante y '
              'programar revisión del patrón antes de atribuir una causa.','Comercial')],
            ['No atribuye responsabilidad a vendedor/proveedor ni autoriza descuentos o cambios de crédito.',
             'No sumar la exposición de cohortes superpuestas.'],
            ['Una coincidencia puede ser variación común; culpar sin evidencia puede inducir medidas perjudiciales.',
             'Si existe un problema compartido podría extenderse; investigarlo requiere tiempo comercial.']))
    if receivables and (receivables['max_overdue_days']>15 or receivables['exceeds_credit_limit']):
        result.append(alternative('receivables_coordination','Coordinar el contacto comercial con el responsable de Cartera.',
            [('task','Consultar el expediente independiente de cartera y sus restricciones vigentes.','Cartera'),
             ('contact_draft','Preparar contacto comercial sujeto al dictamen de Cartera.','Comercial')],
            [receivables['restriction'],'Esta alternativa no modifica ni resuelve la alerta de mora.'],
            ['Una restricción crediticia puede limitar las opciones comerciales; no prueba la causa del abandono.']))
    if any(p['low_coverage'] for p in products):
        result.append(alternative('replenishment_review','Revisar disponibilidad antes de ofrecer reposición.',
            [('task','Revisar disponibilidad de productos habituales y coordinar con Compras.','Compras'),
             ('contact_draft','Preparar contacto tras confirmar suministro.','Comercial')],
            ['No comprometer entregas sin disponibilidad confirmada.'],
            ['La cobertura actual no demuestra que un faltante histórico haya causado la inactividad.']))
    # The catalog is not limited to the three alternatives the Strategist will present.
    result.append(alternative('commercial_proposal_review','Preparar una revisión de propuesta comercial.',
        [('task','Confirmar con el cliente productos, cantidades y condiciones requeridas.','Comercial'),
         ('task','Simular margen, descuento, disponibilidad y crédito antes de cotizar.','Comercial')],
        ['Requiere datos de oferta y validación determinista antes de cualquier cotización.',
         'No autoriza descuentos ni excepciones de cartera.'],['El beneficio de una oferta todavía no es cuantificable.']))
    return result
