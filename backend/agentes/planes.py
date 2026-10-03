"""Composición determinista: el modelo selecciona acciones, no inventa herramientas ni permisos."""
from contratos.paquete import Alternativa, ImpactoEsperado


def componer(catalogo, seleccion):
    por_id={a.accion_id:a for a in catalogo}
    resultado=[]
    for i, plan in enumerate(seleccion):
        ids=plan['acciones']
        if len(ids)!=len(set(ids)) or any(x not in por_id for x in ids):
            raise ValueError('Un plan debe usar acciones distintas del catálogo')
        acciones=[por_id[x] for x in ids]
        if any(not a.pasos for a in acciones):
            raise ValueError('La composición requiere acciones con pasos controlados')
        pasos=[]
        for a in acciones:
            for p in a.pasos:
                nuevo=p.model_copy(deep=True)
                nuevo.paso_id=f'plan_{i+1}-{len(pasos)}'
                nuevo.depende_de=[pasos[-1].paso_id] if pasos else []
                pasos.append(nuevo)
        roles=set(acciones[0].roles_permitidos)
        for a in acciones[1:]: roles &= set(a.roles_permitidos)
        if not roles:
            raise ValueError('No existe un aprobador común permitido')
        resultado.append(Alternativa(accion_id=f'plan_{i+1}',descripcion=' + '.join(a.descripcion for a in acciones),
            parametros=acciones[0].parametros, pasos=pasos, componentes=ids, responsable='Comercial',
            roles_permitidos=sorted(roles), restricciones=list(dict.fromkeys(x for a in acciones for x in a.restricciones)),
            riesgos=list(dict.fromkeys(x for a in acciones for x in a.riesgos)),
            consecuencias={'margen':'No modifica precios; una oferta posterior exige simulación.',
                'caja':'No cambia crédito ni garantiza cobro.', 'clientes':'Busca continuidad; efecto de recuperación desconocido.',
                'operacion':'Requiere completar las dependencias y registrar resultados.'},
            permitida_por='Composición de acciones permitidas; no amplía atribuciones',
            impacto_esperado=ImpactoEsperado(formula_id='beneficio_no_estimable_sin_resultados',naturaleza='no_cuantificado',
                query_ids=list(dict.fromkeys(q for a in acciones for q in a.impacto_esperado.query_ids)),
                supuestos=['No sumar exposiciones de acciones sobre un mismo cliente.'])))
    return resultado
