"""Detector comercial independiente. Correlacionar no fusiona expedientes ni riesgos."""
import hashlib
from datetime import datetime, timezone

from contratos.alerta import Alerta, CambioEstado, Confianza, Detector, Entidad, Impacto, Metrica


def detectar(snapshot):
    ahora=datetime.now(timezone.utc)
    for cid in sorted(snapshot.clientes):
        a=snapshot.actividad(cid)
        if not a['historial_suficiente'] or a['veces_intervalo'] is None or a['veces_intervalo']<=3:
            continue
        regular=a['cv'] is not None and a['cv']<.5
        q=snapshot.consulta('actividad_cliente',cid); impacto=snapshot.consulta('exposicion_comercial',cid)
        e=snapshot.exposicion(cid); episodio=f"cliente_en_fuga:{cid}:{a['ultima_compra']}"
        ident=hashlib.sha256(episodio.encode()).hexdigest()[:12]
        yield Alerta(alert_id=f'F-{ident}',tipo='cliente_en_fuga',entidad=Entidad(
            tipo_entidad='cliente',entidad_id=cid,etiqueta=f'Cliente {cid}'),clave_causa=episodio,episodio=episodio,
            titulo=f"{cid} lleva {a['dias_sin_comprar']} días sin comprar; revisar su actividad comercial",
            severidad=('alta' if a['veces_intervalo']>6 else 'media') if regular else 'baja',
            bandeja='bandeja' if regular else 'digest',
            impacto=Impacto(monto_cop=e['exposicion_30d_cop'],tipo_impacto='en_riesgo',
                formula_id='ventas_90d_activas_por_30_sobre_90',query_ids=[impacto.query_id],horizonte_dias=30,
                supuestos=[e['supuesto']],exposicion_id=f'ventas:{cid}:30d'),
            confianza=Confianza(nivel='alta' if regular else 'baja',naturaleza='regularidad_estadistica',
                motivo='Ruptura de un patrón regular; no es probabilidad de abandono.' if regular else
                       'Compras irregulares: señal para revisión, no abandono confirmado.'),
            metricas=[Metrica(nombre=k,valor=a[k],unidad=u,umbral=t,query_id=q.query_id)
                      for k,u,t in [('dias_sin_comprar','días',None),('intervalo_prom_dias','días',None),
                                    ('cv','coeficiente','< 0,5 para bandeja'),('veces_intervalo','veces','> 3')]],
            evidence_refs=[q.query_id,impacto.query_id],detector=Detector(detector_id='cadencia_cliente',detector_version='1.0'),
            fecha_simulada=snapshot.corte,estado='nueva',historial_estados=[CambioEstado(estado='nueva',actor='vigia',en=ahora)],
            creada_en=ahora,data_version=snapshot.version)


def relacionar(alerta,otras,snapshot):
    """Vínculos por entidad y período. Nunca evidencia de causa ni dependencia para detectar."""
    cid=alerta.entidad.entidad_id; cliente=snapshot.clientes[cid]
    skus={r['sku'] for r in snapshot.lineas_cliente[cid]}
    lineas={r['linea'] for r in snapshot.lineas_cliente[cid]}
    return sorted(a.alert_id for a in otras if a.alert_id!=alerta.alert_id
        and a.tipo!=alerta.tipo and a.fecha_simulada<=snapshot.corte
        and (snapshot.corte-a.fecha_simulada).days<=90
        and ((a.entidad.tipo_entidad=='cliente' and a.entidad.entidad_id==cid)
             or (a.entidad.tipo_entidad=='sku' and a.entidad.entidad_id in skus)
             or (a.entidad.tipo_entidad=='sku_bodega' and a.entidad.entidad_id.split(':')[0] in skus)
             or (a.entidad.tipo_entidad=='linea' and a.entidad.entidad_id in lineas)
             or (a.entidad.tipo_entidad=='vendedor' and a.entidad.entidad_id==cliente['vendedor_id'])))


def barrer(almacen,snapshot):
    nuevas=[]
    # Una recompra cierra el episodio comercial sin cambiar el expediente de cartera.
    for a in list(almacen.alertas.values()):
        if a.tipo!='cliente_en_fuga' or not a.episodio or a.cerrada_por_recompra: continue
        ultima=snapshot.actividad(a.entidad.entidad_id)['ultima_compra']
        if ultima and str(ultima)>a.episodio.rsplit(':',1)[-1]:
            a.cerrada_por_recompra=True
            almacen.registrar('recompra_observada',a.alert_id,{'fecha':str(ultima),'atribuible_a_accion':False})
    for a in detectar(snapshot):
        for q in (snapshot.consulta('actividad_cliente',a.entidad.entidad_id),
                  snapshot.consulta('exposicion_comercial',a.entidad.entidad_id)):
            almacen.consultas[q.query_id]=q
        a.relacionadas=relacionar(a,almacen.alertas.values(),snapshot)
        anterior=almacen.alertas.get(a.alert_id)
        if anterior:
            # Mantener inmutable el corte/evidencia aprobable durante todo su workflow.
            anterior.relacionadas=a.relacionadas
            if anterior.estado=='nueva':
                a.historial_estados=anterior.historial_estados; a.creada_en=anterior.creada_en
                almacen.alertas[a.alert_id]=a
        else:
            almacen.alertas[a.alert_id]=a; nuevas.append(a.alert_id)
            almacen.registrar('alerta_detectada',a.alert_id,{'tipo':str(a.tipo),'episodio':a.episodio})
    return nuevas
