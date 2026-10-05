"""Deterministic composition: the model selects actions, it does not invent tools or permissions."""
from contracts.package import Alternative, ExpectedImpact


def compose(catalog, selection):
    by_id={a.action_id:a for a in catalog}
    result=[]
    for i, plan in enumerate(selection):
        ids=plan['actions']
        if len(ids)!=len(set(ids)) or any(x not in by_id for x in ids):
            raise ValueError('Un plan debe usar acciones distintas del catálogo')
        actions=[by_id[x] for x in ids]
        if any(not a.steps for a in actions):
            raise ValueError('La composición requiere acciones con pasos controlados')
        steps=[]
        for a in actions:
            for p in a.steps:
                new=p.model_copy(deep=True)
                new.step_id=f'plan_{i+1}-{len(steps)}'
                new.depends_of=[steps[-1].step_id] if steps else []
                steps.append(new)
        roles=set(actions[0].allowed_roles)
        for a in actions[1:]: roles &= set(a.allowed_roles)
        if not roles:
            raise ValueError('No existe un aprobador común permitido')
        result.append(Alternative(action_id=f'plan_{i+1}',description=' + '.join(a.description for a in actions),
            parameters=actions[0].parameters, steps=steps, components=ids, owner='Comercial',
            allowed_roles=sorted(roles), constraints=list(dict.fromkeys(x for a in actions for x in a.constraints)),
            risks=list(dict.fromkeys(x for a in actions for x in a.risks)),
            consequences={'margin':'No modifica precios; una oferta posterior exige simulación.',
                'box':'No cambia crédito ni garantiza cobro.', 'customers':'Busca continuidad; efecto de recuperación desconocido.',
                'operation':'Requiere completar las dependencias y registrar resultados.'},
            allowed_by='Composición de acciones permitidas; no amplía atribuciones',
            expected_impact=ExpectedImpact(formula_id='benefit_not_estimable_without_results',nature='not_quantified',
                query_ids=list(dict.fromkeys(q for a in actions for q in a.expected_impact.query_ids)),
                assumptions=['No sumar exposiciones de acciones sobre un mismo cliente.'])))
    return result
