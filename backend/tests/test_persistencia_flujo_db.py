"""Reinicio real con PostgreSQL; crea y elimina su propia base desechable."""
import os
import uuid
from pathlib import Path

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from langgraph.checkpoint.postgres import PostgresSaver

from agentes.orquestador import Orquestador
from contratos.paquete import DecisionHumana
from plataforma.almacen import Almacen
from plataforma.trabajos import procesar_uno
from tests.falsos import ClaudeFalso, guion_ok

ADMIN = os.getenv('TEST_APP_ADMIN_URL')
pytestmark = [pytest.mark.db, pytest.mark.skipif(not ADMIN, reason='Falta TEST_APP_ADMIN_URL para crear una base aislada')]


@pytest.fixture
def base_aislada():
    nombre = 'centinela_test_' + uuid.uuid4().hex
    with psycopg.connect(ADMIN, autocommit=True) as admin:
        admin.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(nombre)))
        url = make_conninfo(ADMIN, dbname=nombre)
        try:
            with psycopg.connect(url, autocommit=True, row_factory=dict_row, prepare_threshold=0) as c:
                c.execute((Path(__file__).resolve().parents[2]/'infra/db/04_plataforma.sql').read_text(encoding='utf-8'), prepare=False)
                c.execute('SET search_path TO centinela_app')
                PostgresSaver(c).setup()
            yield url
        finally:
            # Cada Almacen conserva su conexión abierta: FORCE la cierra al eliminar la base.
            admin.execute(sql.SQL('DROP DATABASE {} WITH (FORCE)').format(sql.Identifier(nombre)))


def evidencia(a):
    return lambda alerta, escenario: [a.consultas[q] for q in ('Q-0001','Q-0002','Q-0003')]


def test_reinicio_en_pausa_y_con_decision_pendiente_no_duplica(base_aislada):
    url=base_aislada
    almacen=Almacen(url)
    with almacen.transaccion():
        almacen.cambiar_estado('A-0001','en_analisis','prueba')
        trabajo=almacen.encolar('analizar','A-0001')
    class SinTransaccion(ClaudeFalso):
        def estructurado(self, **kw):
            assert not getattr(almacen._local,'activa',False), 'No conservar transacciones durante llamadas al modelo'
            return super().estructurado(**kw)
    with psycopg.connect(url,autocommit=True,row_factory=dict_row,prepare_threshold=0) as c:
        c.execute('SET search_path TO centinela_app')
        orq=Orquestador(SinTransaccion(guion_ok()),almacen,evidencia(almacen),checkpointer=PostgresSaver(c))
        assert procesar_uno(almacen,orq)
        assert orq.en_pausa('A-0001')
    almacen=Almacen(url)  # Nuevo proceso lógico: sin memoria del grafo anterior.
    assert almacen.trabajos[trabajo]['estado']=='completado'
    with psycopg.connect(url,autocommit=True,row_factory=dict_row,prepare_threshold=0) as c:
        c.execute('SET search_path TO centinela_app')
        orq=Orquestador(ClaudeFalso({}),almacen,evidencia(almacen),checkpointer=PostgresSaver(c))
        assert orq.en_pausa('A-0001')
        decision=DecisionHumana(decision='aprobar',accion_id='pedidos_solo_contado',usuario='cfo.demo',rol='gerencia',version_paquete=1)
        with almacen.transaccion():
            orq.validar_decision('A-0001',decision)
            almacen.decidir('A-0001',decision)
            almacen.encolar('reanudar','A-0001',decision.model_dump(mode='json'))
    almacen=Almacen(url)
    with psycopg.connect(url,autocommit=True,row_factory=dict_row,prepare_threshold=0) as c:
        c.execute('SET search_path TO centinela_app')
        orq=Orquestador(ClaudeFalso({}),almacen,evidencia(almacen),checkpointer=PostgresSaver(c))
        assert procesar_uno(almacen,orq)
        assert not procesar_uno(almacen,orq)
    almacen=Almacen(url)
    assert almacen.alertas['A-0001'].estado=='ejecutada'
    assert len(almacen.sandbox)==1 and len(almacen.decisiones)==1
    assert almacen.bitacora_integra()
    with almacen.transaccion():
        almacen.reiniciar(None)
    nuevo=Almacen(url)
    assert nuevo.bitacora_integra() and any(e.tipo=='decision_humana' for e in nuevo.bitacora)
    with psycopg.connect(url) as c:
        assert c.execute('SELECT count(*) FROM centinela_app.simulaciones').fetchone()[0]==1


def test_lease_interrumpido_y_rollback_conservan_trabajo(base_aislada):
    almacen=Almacen(base_aislada)
    with almacen.transaccion():
        almacen.cambiar_estado('A-0001','en_analisis','prueba')
        ident=almacen.encolar('analizar','A-0001')
        almacen.trabajos[ident].update(estado='ejecutando',lease_hasta='2020-01-01T00:00:00+00:00',intentos=1)
    nuevo=Almacen(base_aislada)
    orq=Orquestador(ClaudeFalso(guion_ok()),nuevo,evidencia(nuevo))
    assert procesar_uno(nuevo,orq)
    assert nuevo.trabajos[ident]['intentos']==2 and nuevo.alertas['A-0001'].estado=='propuesta'
    with pytest.raises(RuntimeError), nuevo.transaccion():
        nuevo.registrar('no_debe_guardarse',None,{})
        raise RuntimeError('fallo antes de commit')
    assert not any(e.tipo=='no_debe_guardarse' for e in Almacen(base_aislada).bitacora)


def _version(url):
    with psycopg.connect(url) as c:
        return c.execute('SELECT actualizado_en FROM centinela_app.estado WHERE id=1').fetchone()[0]


def test_dos_procesos_comparten_estado_y_la_lectura_no_reescribe(base_aislada):
    a, b = Almacen(base_aislada), Almacen(base_aislada)
    version = _version(base_aislada)
    with a.transaccion():
        assert a.alertas['A-0001'].estado == 'nueva'
    assert _version(base_aislada) == version  # solo lectura: ni estado ni auditoría nuevos
    with b.transaccion():
        b.cambiar_estado('A-0001', 'en_analisis', 'otro_proceso')
    with a.transaccion():  # a no lo escribió: la versión cambió y vuelve a leer
        assert a.alertas['A-0001'].estado == 'en_analisis'
        a.registrar('desde_a', None, {})
    with b.transaccion():
        assert b.bitacora[-1].tipo == 'desde_a' and b.bitacora_integra()
    with psycopg.connect(base_aislada) as c:
        assert c.execute('SELECT count(*) FROM centinela_app.auditoria').fetchone()[0] == len(b.bitacora)


def test_auditoria_alterada_se_rechaza_y_no_cambia_el_estado(base_aislada):
    almacen = Almacen(base_aislada)
    with almacen.transaccion():
        almacen.registrar('original', None, {})
    with psycopg.connect(base_aislada) as c:
        c.execute("UPDATE centinela_app.auditoria SET huella='alterada' WHERE secuencia=1")
    with pytest.raises(ValueError, match='auditoría'), almacen.transaccion():
        almacen.registrar('posterior', None, {})
    assert [e.tipo for e in Almacen(base_aislada).bitacora] == ['original']


def test_se_reconecta_si_la_base_cierra_la_conexion(base_aislada):
    almacen = Almacen(base_aislada)
    pid = almacen._repositorio._conexion.info.backend_pid
    with psycopg.connect(base_aislada, autocommit=True) as c:
        c.execute('SELECT pg_terminate_backend(%s)', (pid,))
    with almacen.transaccion():
        almacen.registrar('tras_reconectar', None, {})
    assert almacen._repositorio._conexion.info.backend_pid != pid
    assert Almacen(base_aislada).bitacora[-1].tipo == 'tras_reconectar'
