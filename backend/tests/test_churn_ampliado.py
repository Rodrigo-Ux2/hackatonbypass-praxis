"""Casos contrastantes: deterioro, continuidad, temporalidad y evidencia colectiva."""
from datetime import date, timedelta

from agentes.investigacion import EvidenciaCliente
from agentes.retencion import alternativas_retencion
from datos.churn import cohortes, mezcla, mora_previa, precios, senales, ventanas
from datos.clientes import Snapshot
from plataforma.almacen import Almacen
from vigia.clientes import barrer, detectar

CORTE = date(2026, 9, 30)


def construir(valores=(1000, 1000, 800, 600), clientes=1, afectados=None, migracion=False):
    pedidos, lineas, catalogo = [], [], []
    for i in range(clientes):
        cid = f'C{i:02}'
        catalogo.append({'cliente_id': cid, 'fecha_alta': date(2025, 1, 1),
            'segmento': 'Mayoristas', 'ciudad': 'Bogotá', 'vendedor_id': 'V1',
            'cupo_credito': 100000, 'plazo_dias': 30})
        for periodo in range(4):
            valor = valores[periodo] if afectados is None or i < afectados else 1000
            for j in range(14):
                p = {'pedido_id': f'{cid}-{periodo}-{j}', 'cliente_id': cid,
                     'fecha': CORTE-timedelta(days=111-periodo*28-j*2),
                     'estado': 'Facturado', 'vendedor_id': 'V2' if migracion and periodo == 3 else 'V1',
                     'canal': 'Web' if migracion and periodo == 3 else 'Visita', 'ciudad': 'Bogotá'}
                pedidos.append(p)
                lineas.append({**p, 'sku': 'S1', 'linea': 'Hogar', 'proveedor_id': 'PR1',
                    'clase_abc': 'A', 'cantidad': 10, 'precio_unitario': valor/10,
                    'costo_unitario': 20, 'valor_neto': valor, 'descuento_pct': 0,
                    'aprobacion_especial': 'N'})
    return Snapshot(CORTE, pedidos, lineas, catalogo)


def test_deterioro_mientras_sigue_comprando_y_ventanas_equivalentes():
    s = construir()
    r = senales(s, 'C00')
    assert r['historial_comparable']
    assert {'ticket_gradual', 'caida_ventas'} <= set(r['senales'].split(', '))
    assert r['razon_ventas'] == .6667
    assert [(v['fin']-v['inicio']).days+1 for v in ventanas(s, 'C00')] == [28]*3
    alerta, = list(detectar(s))
    assert alerta.bandeja == 'digest' and alerta.confianza.valor is None
    assert alerta.detector.detector_id == 'deterioro_cliente'


def test_actividad_residual_y_migracion_interna_no_son_equivalentes():
    residual = construir((1000, 1000, 1000, 100))
    assert 'actividad_residual' in senales(residual, 'C00')['senales']
    migracion = construir((1000,)*4, migracion=True)
    assert not list(detectar(migracion))
    cambios = [r for r in mezcla(migracion, 'C00') if r['cambio_dominante']]
    assert {r['dimension'] for r in cambios} == {'canal', 'vendedor_id'}
    assert all('continuidad comercial' in r['interpretacion'] for r in cambios)


def test_historia_corta_detalle_ausente_y_pocos_pedidos_no_validan_tendencia():
    s = construir()
    nuevo = {**s.clientes['C00'], 'fecha_alta': CORTE-timedelta(days=40)}
    corta = Snapshot(CORTE, s.pedidos, s.lineas, [nuevo])
    assert not senales(corta, 'C00')['numero_senales']
    sin_detalle = Snapshot(CORTE, s.pedidos, s.lineas[:-1], list(s.clientes.values()))
    assert not senales(sin_detalle, 'C00')['historial_comparable']
    ids = {p['pedido_id'] for p in s.pedidos if p['pedido_id'].endswith(('-0','-1','-2'))}
    escaso = Snapshot(CORTE, [p for p in s.pedidos if p['pedido_id'] in ids],
                     [r for r in s.lineas if r['pedido_id'] in ids], list(s.clientes.values()))
    assert not senales(escaso, 'C00')['numero_senales']


def test_mora_se_reconstruye_antes_de_pagos_posteriores_sin_afirmar_causa():
    s = construir()
    factura = {'factura_id': 'F1', 'cliente_id': 'C00', 'fecha_factura': CORTE-timedelta(days=60),
               'fecha_vencimiento': CORTE-timedelta(days=40), 'valor_total': 1000}
    pagos = [{'factura_id': 'F1', 'fecha_pago': CORTE-timedelta(days=30), 'valor': 200},
             {'factura_id': 'F1', 'fecha_pago': CORTE-timedelta(days=10), 'valor': 800}]
    s = Snapshot(CORTE, s.pedidos, s.lineas, list(s.clientes.values()), [factura], pagos)
    previa, actual = mora_previa(s, 'C00')
    assert previa['saldo_vencido_cop'] == 800 and previa['max_dias_vencido'] == 12
    assert actual['saldo_vencido_cop'] == 0
    assert 'no demuestra causa' in previa['interpretacion']


def test_cohortes_con_denominador_y_control_temporal_y_muestra_minima():
    s = construir(clientes=10, afectados=3)
    gs = cohortes(s)
    assert {g['dimension'] for g in gs} == {'segmento','ciudad','canal','vendedor_id','proveedor_id','linea'}
    assert all(g['clientes_evaluables'] == 10 and g['afectados'] == 3 and g['afectados_anteriores'] == 0 for g in gs)
    assert all(g['tasa_pct'] == 30 and g['aumento_pp'] == 30 and g['causa'] == 'desconocida' for g in gs)
    assert not cohortes(construir(clientes=9, afectados=3))
    assert not cohortes(construir(clientes=10, afectados=2))
    assert not cohortes(construir(valores=(1000,700,490,343),clientes=10,afectados=3))
    assert s.consulta('cohortes_churn', 'C00').query_id == s.consulta('cohortes_churn', 'C01').query_id


def test_cohorte_no_se_inventa_por_migracion_de_vendedor():
    assert not cohortes(construir(valores=(1000,)*4, clientes=10, migracion=True))


def test_quien_deja_de_comprar_permanece_en_el_denominador():
    s = construir(clientes=10, afectados=3)
    def conservar(r):
        return r['cliente_id'] != 'C03' or r['fecha'] <= CORTE-timedelta(days=56)
    s = Snapshot(CORTE, list(filter(conservar,s.pedidos)), list(filter(conservar,s.lineas)),
                 list(s.clientes.values()))
    grupos = cohortes(s)
    assert grupos
    assert all(g['clientes_evaluables'] == 10 and g['afectados'] == 4
               and g['afectados_anteriores'] == 1 for g in grupos)


def test_oscilacion_no_se_etiqueta_como_descenso_sostenido():
    s = construir((1000,500,1000,500))
    assert not senales(s,'C00')['numero_senales']


def test_datos_futuros_no_cambian_evidencia_de_churn():
    s = construir(clientes=10, afectados=3)
    p = {**s.pedidos[-1], 'pedido_id': 'FUT', 'fecha': CORTE+timedelta(days=1), 'canal': 'Otro'}
    l = {**s.lineas[-1], **p, 'valor_neto': 999999, 'proveedor_id': 'PR99'}
    otro = Snapshot(CORTE, [*s.pedidos,p], [*s.lineas,l], list(s.clientes.values()),
                    pagos=[{'factura_id':'FUT','fecha_pago':p['fecha'],'valor':9999}])
    for n in ('ventanas_churn','senales_churn','cohortes_churn','mezcla_y_migracion','precios_canasta','mora_previa'):
        assert s.consulta(n,'C00').query_id == otro.consulta(n,'C00').query_id


def test_un_pedido_no_cierra_ni_duplica_deterioro():
    s = construir(); a = Almacen(ejemplos=False)
    ident, = barrer(a,s)
    p = {**s.pedidos[-1], 'pedido_id':'NEW','fecha':CORTE+timedelta(days=1)}
    l = {**s.lineas[-1],**p,'valor_neto':100}
    nuevo = Snapshot(p['fecha'],[*s.pedidos,p],[*s.lineas,l],list(s.clientes.values()))
    assert barrer(a,nuevo) == []
    assert not a.alertas[ident].cerrada_por_recompra and len(a.alertas) == 1
    assert all(qid in a.consultas for qid in a.alertas[ident].evidence_refs)


def test_investigar_patron_sin_promesas_ni_dinero_duplicado():
    s = construir(clientes=10, afectados=3)
    alerta = next(detectar(s))
    consultas = EvidenciaCliente(lambda corte:s)(alerta,None)
    opciones = alternativas_retencion({q.query_id:q for q in consultas})
    patron = next(o for o in opciones if o.accion_id == 'investigacion_patron')
    assert patron.impacto_esperado.monto_cop is None
    assert patron.pasos[1].depende_de == [patron.pasos[0].paso_id]
    assert any('superpuestas' in r for r in patron.restricciones)
    assert all(q.parametros['formula_version'] == 'cliente-metricas-2' for q in consultas)


def test_precio_pagado_no_se_confunde_con_mezcla_barata():
    s = construir()
    r = precios(s,'C00')
    assert r['indice_precio_pagado'] < 1 and r['indice_composicion'] == 1
    assert not r['canasta_menor_precio']


def test_canasta_mas_barata_y_concentracion_son_observables():
    s = construir((1000,)*4)
    ls = []
    for r in s.lineas:
        reciente = r['fecha'] > CORTE-timedelta(days=28)
        for sku, precio, unidades in [('S1',100,1 if reciente else 9),('S2',10,9 if reciente else 1)]:
            ls.append({**r,'sku':sku,'cantidad':unidades,'valor_neto':precio*unidades,'precio_unitario':precio})
    mixto = Snapshot(CORTE,s.pedidos,ls,list(s.clientes.values()))
    assert precios(mixto,'C00')['canasta_menor_precio']
    assert precios(mixto,'C00')['indice_precio_pagado'] == 1
    assert 'canasta_menor_precio' in senales(mixto,'C00')['senales']
    concentrada = [{**r,'linea': 'Hogar' if r['fecha'] > CORTE-timedelta(days=28)
                    else ['Hogar','Aseo','Bebidas'][i%3]} for i,r in enumerate(s.lineas)]
    mix = Snapshot(CORTE,s.pedidos,concentrada,list(s.clientes.values()))
    assert 'concentracion_linea' in senales(mix,'C00')['senales']
