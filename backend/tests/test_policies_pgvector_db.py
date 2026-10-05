"""Optional real integration; use a dedicated test database without an existing index."""
import os
from datetime import date
from pathlib import Path

import psycopg
import pytest
from psycopg.rows import dict_row

from knowledge.catalog import load_catalog
from knowledge.embeddings import catalog_fingerprint, prepare
from knowledge.vector import IndexUnavailable, search, index
from tests.test_policy_vectors import FakeGenerator

URL = os.getenv('POLITICAS_TEST_DATABASE_URL')
pytestmark = [pytest.mark.db, pytest.mark.skipif(not URL, reason='Falta POLITICAS_TEST_DATABASE_URL (base dedicada)')]


@pytest.fixture
def connection():
    with psycopg.connect(URL, autocommit=True, row_factory=dict_row, connect_timeout=3) as c:
        existing = c.execute("SELECT to_regclass('centinela_conocimiento.indice') AS tabla").fetchone()['table']
        if existing and c.execute('SELECT 1 FROM centinela_conocimiento.indice').fetchone():
            pytest.skip('La base ya contiene un índice: se preserva sin modificarlo')
        chunks = c.execute("SELECT to_regclass('centinela_conocimiento.fragmentos') AS tabla").fetchone()['table']
        if chunks and c.execute('SELECT 1 FROM centinela_conocimiento.fragmentos LIMIT 1').fetchone():
            pytest.skip('La base ya contiene fragmentos: se preservan sin modificarlos')
        migration = Path(__file__).resolve().parents[2] / 'infra/db/08_politicas_vector.sql'
        c.execute(migration.read_text(encoding='utf-8'))
        c.execute(migration.read_text(encoding='utf-8'))  # Re-runnable.
        try:
            yield c
        finally:
            with c.transaction():
                c.execute('DELETE FROM centinela_conocimiento.fragmentos')
                c.execute('DELETE FROM centinela_conocimiento.indice')


def test_sql_indexing_cosine_modules_validity_and_versions(connection):
    chunks = load_catalog()
    # FIN v4 retires all previous fragments except this target, since August.
    new = next(f for f in chunks if f.code == 'FIN-POL-004').model_copy(
        update={'version': 4, 'valid_from': date(2026, 8, 1)})
    all_items = (*chunks, new)
    model = FakeGenerator()
    artifact, _ = prepare(all_items, model)
    assert index(connection, artifact)
    assert not index(connection, artifact)
    assert connection.execute('SELECT count(*) AS n FROM centinela_conocimiento.fragmentos').fetchone()['n'] == 44
    def query(module, cutoff):
        return search(connection, module=module, cutoff=cutoff, query='test', generator=model,
                      catalog_sha256=artifact.catalog_sha256, limit=20)
    assert not query('arrears', date(2025, 12, 31)).results
    previous = query('arrears', date(2026, 7, 31)).results
    assert len(previous) == 16 and all(r.chunk.version == 3 for r in previous)
    later = query('arrears', date(2026, 8, 1)).results
    assert len(later) == 1 and later[0].chunk.version == 4
    commercial = query('discounts', date(2026, 9, 30)).results
    assert len(commercial) == 11 and all(r.chunk.code == 'COM-POL-002' for r in commercial)
    assert commercial[0].similarity == pytest.approx(1)
    assert [r.similarity for r in commercial] == sorted((r.similarity for r in commercial), reverse=True)


def test_sql_atomic_reindexing_and_stale_source(connection):
    original = load_catalog()
    artifact, _ = prepare(original, FakeGenerator())
    index(connection, artifact)
    new = (*original[:-1], original[-1].model_copy(update={'content': 'Regla actualizada'}))
    updated, _ = prepare(new, FakeGenerator(), artifact)
    # An aborted transaction keeps both previous vectors and metadata.
    with pytest.raises(RuntimeError):
        with connection.transaction():
            index(connection, updated)
            raise RuntimeError('simular fallo antes del commit')
    assert connection.execute('SELECT contenido_sha256 FROM centinela_conocimiento.indice').fetchone()['content_sha256'] == artifact.content_sha256
    assert index(connection, updated)
    with pytest.raises(IndexUnavailable, match='desactualizado'):
        search(connection, module='arrears', cutoff=date(2026, 9, 30), query='arrears', generator=FakeGenerator(),
               catalog_sha256=catalog_fingerprint(original))
