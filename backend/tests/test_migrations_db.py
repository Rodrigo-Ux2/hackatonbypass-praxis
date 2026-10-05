"""Migration of an old volume over a disposable copy of the kit's database; it never touches the original."""
import os
import uuid

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo

from tools.migrate_platform import migrate

ADMIN = os.getenv('TEST_APP_ADMIN_URL')
pytestmark = [pytest.mark.db, pytest.mark.skipif(not ADMIN, reason='Falta TEST_APP_ADMIN_URL para copiar la base del kit')]
KIT = os.getenv('TEST_KIT_DATABASE', 'centinela')


@pytest.fixture
def old_copy():
    name = 'centinela_migration_' + uuid.uuid4().hex[:12]
    with psycopg.connect(ADMIN, autocommit=True) as admin:
        try:
            admin.execute(sql.SQL('CREATE DATABASE {} TEMPLATE {}').format(sql.Identifier(name), sql.Identifier(KIT)))
        except psycopg.errors.ObjectInUse:
            pytest.skip(f'La base {KIT} tiene conexiones abiertas; no se puede usar como plantilla')
        url = make_conninfo(ADMIN, dbname=name)
        try:
            with psycopg.connect(url, autocommit=True) as c:
                # State of a volume created before scripts 03 to 08: pgvector in the kit's schema and without
                # the new views or schemas.
                c.execute('DROP SCHEMA IF EXISTS centinela_conocimiento CASCADE')
                c.execute('DROP SCHEMA IF EXISTS centinela_app CASCADE')
                for view in ('v_eventos_pedidos', 'v_lineas_cliente', 'v_catalogo_cliente', 'v_stock_historico',
                              'v_precios_historicos', 'v_costos_historicos'):
                    c.execute(sql.SQL('DROP VIEW IF EXISTS centinela.{}').format(sql.Identifier(view)))
                c.execute('ALTER EXTENSION vector SET SCHEMA centinela')
            yield url
        finally:
            admin.execute(sql.SQL('DROP DATABASE {} WITH (FORCE)').format(sql.Identifier(name)))


def test_migration_catches_up_an_old_volume_and_is_repeatable(old_copy):
    migrate(old_copy)
    migrate(old_copy)  # 03 after 06 and 08 with the extension already moved must not fail
    with psycopg.connect(old_copy) as c:
        schema = c.execute("SELECT extnamespace::regnamespace::text FROM pg_extension WHERE extname='vector'").fetchone()[0]
        views = {r[0] for r in c.execute("SELECT table_name FROM information_schema.views WHERE table_schema='centinela'")}
        tables = {r[0] for r in c.execute("SELECT table_schema||'.'||table_name FROM information_schema.tables "
                                          "WHERE table_schema IN ('centinela_app','centinela_conocimiento')")}
        columns = {r[0] for r in c.execute("SELECT column_name FROM information_schema.columns "
                                            "WHERE table_schema='centinela' AND table_name='v_eventos_pedidos'")}
    assert schema == 'public'
    assert {'v_eventos_pedidos', 'v_lineas_cliente', 'v_catalogo_cliente', 'v_stock_historico',
            'v_precios_historicos', 'v_costos_historicos', 'v_pricing_pedidos', 'v_facturas'} <= views
    assert {'centinela_app.estado', 'centinela_conocimiento.fragmentos'} <= tables
    assert 'channel' in columns
