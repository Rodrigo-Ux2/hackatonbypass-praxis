from datetime import date, timedelta

from contratos.seguimiento import ResultadoHorizonte
from datos.clientes import decimal, evidencia, fecha


def resultados(almacen,alert_id,snapshot):
    contactos=[x.fecha for x in almacen.seguimientos.get(alert_id,[]) if x.tipo=='contacto']
    if not contactos: return []
    inicio=min(contactos)
    cid=almacen.alertas[alert_id].entidad.entidad_id
    salida=[]
    for h in (7,30,60):
        fin=inicio+timedelta(days=h)
        if fin>date(2026,9,30):
            salida.append(ResultadoHorizonte(horizonte_dias=h,fecha_horizonte=fin,estado='no_observable',inicio=inicio))
            continue
        if fin>snapshot.corte:
            salida.append(ResultadoHorizonte(horizonte_dias=h,fecha_horizonte=fin,estado='pendiente',inicio=inicio))
            continue
        lineas=[r for r in snapshot.lineas_cliente[cid] if inicio<fecha(r['fecha'])<=fin]
        ds=sorted({fecha(r['fecha']) for r in snapshot.por_cliente[cid] if inicio<fecha(r['fecha'])<=fin})
        fila={'recompro':bool(ds),'dias_hasta_recompra':(ds[0]-inicio).days if ds else None,
              'ventas_cop':round(sum(decimal(r['valor_neto']) for r in lineas)),
              'margen_cop':round(sum(decimal(r['valor_neto'])-decimal(r['cantidad'])*decimal(r['costo_unitario']) for r in lineas))}
        q=evidencia('resultado_recompra',fin,[fila],{'cliente_id':cid,'inicio':str(inicio),'fin':str(fin)})
        almacen.consultas[q.query_id]=q
        salida.append(ResultadoHorizonte(horizonte_dias=h,fecha_horizonte=fin,estado='observado',inicio=inicio,query_id=q.query_id,**fila))
    return salida
