"""Offer at current prices with explicit quantities; it estimates neither conversion nor demand."""
from data.customers import evidence, decimal, CAPS
from agents.retention import validate_offer


def simulate(snapshot,cid,request):
    if snapshot.cutoff.isoformat()<'2026-01-01':
        raise ValueError('Las políticas comerciales aún no están vigentes')
    if len({l.sku for l in request.lines})!=len(request.lines):
        raise ValueError('Agrupe las cantidades de cada SKU en una sola línea')
    products={p['sku']:p for p in snapshot.products(cid)}
    receivables=snapshot.receivables(cid)
    authorities={a.authority for a in request.authorizations}
    rows=[]
    for line in request.lines:
        p=products.get(line.sku)
        if not p or p['current_price'] is None or p['current_cost'] is None:
            raise ValueError('Se requiere producto habitual con precio, costo y disponibilidad al corte')
        values=validate_offer(segment=receivables['segment'],line=p['line'],quantity=line.quantity,
            price=p['current_price'],cost=p['current_cost'],discount=line.discount_pct,stock=p['stock'],
            arrears_days=receivables['max_overdue_days'],cash=request.cash,
            special_approval='commercial_management' in authorities)
        rows.append({'customer_id':cid,'sku':line.sku,'quantity':line.quantity,
            'list_price_cop':p['current_price'],'unit_cost_cop':p['current_cost'],
            'discount_pct':line.discount_pct,**values})
    sale=sum(f['net_sale_cop'] for f in rows)
    # The credit limit and the receivables include VAT. The offer shows both amounts without mixing them up.
    total=round(decimal(sale)*decimal('1.19'))
    if not request.cash and decimal(receivables['open_balance_cop'])+total>decimal(receivables['credit_limit_cop']):
        if 'financial_direction' not in authorities:
            raise ValueError('El pedido excede el cupo: requiere autorización de Dirección Financiera')
    q=evidence('retention_offer',snapshot.cutoff,rows,{'customer_id':cid,'cash':request.cash,
        'authorizations':[a.model_dump() for a in request.authorizations],
        'formula':'Neto=cantidad*lista*(1-descuento/100); margen=neto-costo; total=neto*1.19'})
    return q,{'lines':rows,'net_sale_cop':sale,'total_with_vat_cop':total,
        'margin_cop':sum(f['margin_cop'] for f in rows),'recovery_benefit_cop':None,
        'cash':request.cash,'authorizations':[a.model_dump() for a in request.authorizations],
        'query_id':q.query_id,'data_version':snapshot.version}


def attach(alternative, offer):
    """Attach a calculated commercial offer without changing its arithmetic or permissions."""
    from contracts.package import ActionStep
    alternative.steps=[p for p in alternative.steps if p.type!='draft_offer']
    alternative.steps.append(ActionStep(step_id=f'{alternative.action_id}-offer',type='draft_offer',
        description='Revisar la oferta calculada antes de comunicarla; no garantiza recuperación.',
        owner='Comercial',depends_of=[alternative.steps[-1].step_id]))
    alternative.parameters={**alternative.parameters,'offer':offer}
    alternative.expected_impact.query_ids=list(dict.fromkeys([*alternative.expected_impact.query_ids,offer['query_id']]))
    alternative.consequences={'margin':'Margen de la oferta calculado en el anexo; beneficio de retención desconocido.',
        'box':'Contado' if offer['cash'] else 'Incrementa exposición de crédito si se formaliza.',
        'customers':'Un incentivo puede subsidiar compras existentes; no se estima conversión.',
        'operation':'Stock observado, sin reserva ni compromiso de entrega.'}
