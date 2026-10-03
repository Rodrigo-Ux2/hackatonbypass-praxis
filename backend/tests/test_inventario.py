"""Validación de fuga temporal, balance físico y recomendaciones por OC."""
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from inventario.datos import DatosInventario, desde_tablas
from inventario.features import FEATURES, al_corte, dataset, filas_origen, periodos
from inventario.modelo import ModeloDemanda, entrenar, metricas
from inventario.planificacion import planificar
from plataforma.app import app


@pytest.fixture
def datos():
    fechas = pd.date_range('2026-01-01', '2026-12-31')
    diario = pd.DataFrame([{'fecha': d, 'sku': sku, 'bodega_id': 'B1', 'existencia_final': 20,
        'entradas': 3, 'salidas': 2 + d.day % 3, 'demanda': 2 + d.day % 3,
        'ventas_cop': (2 + d.day % 3) * 10, 'pedidos_unidades': 2 + d.day % 3}
        for sku in ['S1', 'S2'] for d in fechas])
    productos = pd.DataFrame([{'sku': s, 'clase_abc': a, 'proveedor_id': 'PR1'}
                             for s, a in [('S1', 'A'), ('S2', 'B')]])
    oc = pd.DataFrame(columns=['oc_id', 'sku', 'bodega_id', 'proveedor_id', 'fecha_oc',
                              'fecha_esperada', 'fecha_recibida', 'cantidad'])
    for c in ['fecha_oc', 'fecha_esperada', 'fecha_recibida']:
        oc[c] = pd.to_datetime(oc[c])
    return DatosInventario(diario, productos, oc, pd.DataFrame([{'proveedor_id': 'PR1'}]), fechas[-1])


def agregar_oc(datos, ident, cantidad, llegada, recibida=None, creada='2026-12-20'):
    nueva = pd.DataFrame([{'oc_id': ident, 'sku': 'S1', 'bodega_id': 'B1', 'proveedor_id': 'PR1',
        'fecha_oc': pd.Timestamp(creada), 'fecha_esperada': pd.Timestamp(llegada),
        'fecha_recibida': pd.Timestamp(recibida) if recibida else pd.NaT, 'cantidad': cantidad}])
    datos.ordenes = nueva if datos.ordenes.empty else pd.concat([datos.ordenes, nueva], ignore_index=True)


def pronostico(datos, demanda=310, meses=1):
    f = filas_origen(datos.diario, '2026-12-31', meses)
    f = f.loc[f.sku == 'S1'].copy()
    f['demanda_pronosticada'] = demanda
    f['metodo'] = 'lightgbm'
    return f


def plan(datos, demanda=310, meses=1):
    return planificar(datos, pronostico(datos, demanda, meses),
                      {'entrenado_hasta': '2026-12-31'}, '2026-12-31').resultados[0]


def test_features_inmutables_ante_cambios_futuros(datos):
    corte = pd.Timestamp('2026-06-30')
    antes = al_corte(datos.diario, corte)
    datos.diario.loc[datos.diario.fecha > corte, ['demanda', 'ventas_cop', 'existencia_final', 'entradas']] = 999999
    pd.testing.assert_frame_equal(antes, al_corte(datos.diario, corte))
    assert not any('proveedor' in c or 'orden' in c or 'riesgo' in c for c in FEATURES)


def test_ventanas_incluyen_solo_dias_hasta_corte(datos):
    datos.diario['demanda'] = 1
    fila = al_corte(datos.diario, '2026-06-30').iloc[0]
    for n in (7, 14, 30, 60, 90):
        assert fila[f'demanda_{n}d'] == n
    assert fila.inventario_origen == 20


def test_periodos_parciales_y_bisiesto():
    assert periodos('2024-01-31', 1)[0][2] == pd.Timestamp('2024-02-29')
    p = periodos('2026-01-15', 2)
    assert p[0][1:] == (pd.Timestamp('2026-01-16'), pd.Timestamp('2026-01-31'))
    assert p[1][1:] == (pd.Timestamp('2026-02-01'), pd.Timestamp('2026-02-28'))


def test_etiquetas_completas_y_posteriores(datos):
    filas = dataset(datos.diario, 3)
    assert (filas.inicio > filas.origen).all()
    assert filas.fin.max() <= datos.fin
    assert (filas.fin >= filas.inicio).all()


@pytest.mark.parametrize('clase,dias', [('A', 10), ('B', 7), ('C', 5)])
def test_stock_seguridad_y_compra_sin_oc(datos, clase, dias):
    datos.productos.loc[datos.productos.sku == 'S1', 'clase_abc'] = clase
    mes = plan(datos).meses[0]
    assert mes.stock_seguridad == dias * 10
    assert mes.cantidad_recomendada_a_comprar == 310 + dias * 10 - 20
    assert mes.cantidad_orden_nueva == mes.cantidad_recomendada_a_comprar
    assert mes.inventario_final_proyectado == mes.stock_seguridad


@pytest.mark.parametrize('cantidad,accion,diferencia', [
    (390, 'mantener', 0), (300, 'aumentar', 90), (450, 'reducir', -60)])
def test_reajustes_exactos_sin_compra_duplicada(datos, cantidad, accion, diferencia):
    agregar_oc(datos, 'OC1', cantidad, '2027-01-10')
    mes = plan(datos).meses[0]
    ajuste = mes.reajustes_ordenes[0]
    assert (ajuste.accion, ajuste.diferencia_unidades, ajuste.cantidad_recomendada) == (accion, diferencia, 390)
    assert mes.cantidad_orden_nueva == 0
    assert mes.cantidad_recomendada_a_comprar == max(0, diferencia)


def test_reducir_y_cancelar_ultimas_oc(datos):
    agregar_oc(datos, 'OC1', 400, '2027-01-05')
    agregar_oc(datos, 'OC2', 100, '2027-01-10')
    ajustes = plan(datos).meses[0].reajustes_ordenes
    assert [(a.accion, a.diferencia_unidades) for a in ajustes] == [('reducir', -10), ('cancelar', -100)]


def test_demanda_cero_no_compra_y_cancela(datos):
    agregar_oc(datos, 'OC1', 100, '2027-01-10')
    mes = plan(datos, demanda=0).meses[0]
    assert mes.cantidad_recomendada_a_comprar == mes.stock_seguridad == 0
    assert mes.reajustes_ordenes[0].accion == 'cancelar'
    assert mes.inventario_final_proyectado == 20


def test_oc_futura_retrasada_recibida_y_aun_no_creada(datos):
    agregar_oc(datos, 'OC-FUTURA', 700, '2027-04-01')
    agregar_oc(datos, 'OC-TARDE', 200, '2026-12-30', recibida='2027-01-07')
    agregar_oc(datos, 'OC-RECIBIDA', 100, '2026-12-30', recibida='2026-12-31')
    agregar_oc(datos, 'OC-NO-EXISTE', 100, '2027-01-20', creada='2027-01-01')
    resultado = plan(datos)
    assert resultado.ordenes_pendientes_total == 900
    assert resultado.meses[0].ordenes_pendientes == 0
    assert resultado.meses[0].cantidad_recomendada_a_comprar == 390
    assert resultado.ordenes_retrasadas_unidades == 200
    assert {a.oc_id for a in resultado.ordenes_fuera_plan} == {'OC-FUTURA', 'OC-TARDE'}


def test_balance_entre_meses_no_reutiliza_stock_ni_oc(datos):
    agregar_oc(datos, 'OC1', 100, '2027-02-05')
    resultado = plan(datos, meses=3)
    assert resultado.meses[0].ordenes_pendientes == 0
    assert resultado.meses[1].ordenes_pendientes == 100
    assert resultado.meses[2].ordenes_pendientes == 0
    for anterior, siguiente in zip(resultado.meses, resultado.meses[1:]):
        assert siguiente.inventario_inicial_proyectado == anterior.inventario_final_proyectado
    for mes in resultado.meses:
        assert mes.inventario_inicial_proyectado + mes.cantidad_total_a_recibir_recomendada - mes.demanda_planificada_unidades == mes.inventario_final_proyectado
        assert mes.cantidad_total_a_recibir_recomendada == mes.cantidad_orden_nueva + sum(a.cantidad_recomendada for a in mes.reajustes_ordenes)


def test_proveedores_no_modifican_pronostico_y_ajuste_es_posterior(datos):
    f = pronostico(datos)
    original = f.copy(deep=True)
    datos.proveedores['riesgo_jev'] = 1.0
    metadata = {'entrenado_hasta': '2026-12-31'}
    base = planificar(datos, f, metadata, '2026-12-31')
    ajustado = planificar(datos, f, metadata, '2026-12-31', dias_adicionales={('S1', 'B1'): 2})
    assert ajustado.resultados[0].meses[0].stock_seguridad - base.resultados[0].meses[0].stock_seguridad == 20
    pd.testing.assert_frame_equal(f, original)


def test_metricas_demanda_cero():
    assert metricas([0, 0], [0, 0])['wape_pct'] is None
    assert metricas([0, 0], [0, 0])['smape_pct'] == 0
    assert metricas([10, 20], [15, 15])['mae'] == 5


def test_entrenamiento_temporal_artefacto_y_api(datos, tmp_path, monkeypatch):
    modelo, evaluacion = entrenar(datos, meses=2, folds=2, iteraciones=10)
    for corte in modelo.metadata['validacion']['cortes']:
        assert corte['ultima_etiqueta_train'] <= corte['origen'] < corte['primer_dia_test']
    assert (evaluacion.fin > evaluacion.origen).all()
    modelo.guardar(tmp_path)
    cargado = ModeloDemanda.cargar(tmp_path)
    a = modelo.pronosticar(datos, '2026-12-31', 2)
    b = cargado.pronosticar(datos, '2026-12-31', 2)
    np.testing.assert_allclose(a.demanda_pronosticada, b.demanda_pronosticada)
    with pytest.raises(ValueError, match='posteriores al corte'):
        cargado.pronosticar(datos, '2026-06-30', 2)
    with pytest.raises(ValueError, match='Horizonte'):
        cargado.pronosticar(datos, '2026-12-31', 3)
    monkeypatch.setenv('INVENTARIO_MODELO_DIR', str(tmp_path))
    monkeypatch.setenv('INVENTARIO_KIT_DIR', 'prueba')
    monkeypatch.setattr('inventario.servicio.cargar_csv', lambda *a, **kw: datos)
    cliente = TestClient(app)
    respuesta = cliente.get('/inventario/plan?corte=2026-12-31&meses=2&sku=S1&bodega_id=B1')
    assert respuesta.status_code == 200, respuesta.text
    assert len(respuesta.json()['resultados']) == 1
    assert cliente.get('/inventario/modelo').status_code == 200
    assert cliente.get('/inventario/plan?corte=2026-06-30&meses=2').status_code == 422
    assert cliente.get('/inventario/plan?corte=2026-12-31&sku=NO&meses=2').status_code == 404


def test_api_sin_artefacto_no_inventa_predicciones(tmp_path, monkeypatch):
    monkeypatch.setenv('INVENTARIO_MODELO_DIR', str(tmp_path))
    respuesta = TestClient(app).get('/inventario/plan?corte=2026-12-31')
    assert respuesta.status_code == 503


def test_plan_no_aplica_politicas_antes_de_su_vigencia(datos):
    with pytest.raises(ValueError, match='cobertura ABC.*vigente'):
        planificar(datos, pronostico(datos), {'entrenado_hasta': '2025-12-31'}, '2025-12-31')


def test_plan_consume_cobertura_del_catalogo(datos, monkeypatch):
    monkeypatch.setattr('inventario.planificacion.coberturas', lambda corte: {'A': 12, 'B': 8, 'C': 6})
    resultado = planificar(datos, pronostico(datos), {'entrenado_hasta': '2026-12-31'}, '2026-12-31')
    assert resultado.politica_cobertura == {'A': 12, 'B': 8, 'C': 6}
    assert resultado.resultados[0].meses[0].stock_seguridad == 120


def tablas(datos):
    pedidos = pd.DataFrame([{'pedido_id': 'P1', 'fecha': '2026-01-01', 'bodega_id': 'B1', 'estado': 'Cancelado'}])
    detalle = pd.DataFrame([{'pedido_id': 'P1', 'sku': 'S1', 'cantidad': 5, 'valor_neto': 50}])
    return [datos.diario.drop(columns=['demanda', 'ventas_cop', 'pedidos_unidades']), pedidos,
            detalle, datos.productos, datos.ordenes, datos.proveedores]


def test_loader_ignora_estado_final_y_abc_final_en_features(datos):
    ts = tablas(datos)
    a = desde_tablas(*ts)
    assert a.diario.pedidos_unidades.sum() == 5
    ts[1]['estado'] = 'Facturado'
    ts[3]['clase_abc'] = 'C'
    b = desde_tablas(*ts)
    pd.testing.assert_frame_equal(al_corte(a.diario, '2026-06-30'), al_corte(b.diario, '2026-06-30'))


def test_loader_rechaza_huecos_duplicados_y_bodega_desconocida(datos):
    ts = tablas(datos)
    ts[0] = ts[0].drop(index=10)
    with pytest.raises(ValueError, match='Faltan días'):
        desde_tablas(*ts)
    ts = tablas(datos)
    ts[0] = pd.concat([ts[0], ts[0].head(1)])
    with pytest.raises(ValueError, match='duplicado'):
        desde_tablas(*ts)
    ts = tablas(datos)
    ts[1] = ts[1].drop(columns=['bodega_id']).assign(ciudad='Desconocida')
    with pytest.raises(ValueError, match='sin bodega'):
        desde_tablas(*ts)
