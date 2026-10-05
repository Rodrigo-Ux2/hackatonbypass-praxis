import copy
import json
from contextlib import nullcontext
from datetime import date

import pytest
from fastapi.testclient import TestClient

from knowledge.catalog import load_catalog, select
from knowledge.embeddings import (DIMENSIONS, PROFILE, EmbeddingsArtifact, LocalEmbeddings,
                                     catalog_fingerprint, normalize, prepare)
from knowledge.vector import (PolicyMatch, IndexUnavailable, SearchResult,
                                    search, search_configured, index)
from core.app import app


def vector(index=0):
    return [1. if i == index else 0. for i in range(DIMENSIONS)]


class FakeGenerator:
    profile = PROFILE

    def __init__(self):
        self.texts = []
        self.queries = []

    def documents(self, texts):
        self.texts.extend(texts)
        return [vector(i % DIMENSIONS) for i, _ in enumerate(texts)]

    def query(self, text):
        self.queries.append(text)
        return vector()


class SqlResult:
    def __init__(self, rows=()):
        self.rows = rows

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class FakeConnection:
    def __init__(self, metadata=None, rows=()):
        self.metadata, self.rows = metadata, rows
        self.calls = []
        self.batches = []

    def transaction(self):
        return nullcontext()

    def cursor(self):
        return nullcontext(self)

    def execute(self, sql, parameters=None):
        self.calls.append((sql, parameters))
        if 'FROM centinela_conocimiento.indice' in sql:
            return SqlResult([self.metadata] if self.metadata else [])
        if 'WITH versiones' in sql:
            return SqlResult(self.rows)
        return SqlResult()

    def executemany(self, sql, parameters):
        self.batches.extend(parameters)


@pytest.fixture
def artifact():
    return prepare(load_catalog(), FakeGenerator())[0]


def test_preparation_roundtrip_and_reuse_without_calling_the_model(artifact, tmp_path):
    route = tmp_path / 'vectors.json'
    artifact.save(route)
    loaded = EmbeddingsArtifact.load(route)
    generator = FakeGenerator()
    repeated, new = prepare(load_catalog(), generator, loaded)
    assert new == 0 and generator.texts == []
    assert repeated.content_sha256 == artifact.content_sha256
    assert len(repeated.records) == 43


def test_recomputes_only_modified_chunk_and_all_if_model_changes(artifact):
    chunks = list(load_catalog())
    chunks[0] = chunks[0].model_copy(update={'content': 'Cambio explícito en la política'})
    generator = FakeGenerator()
    updated, new = prepare(chunks, generator, artifact)
    assert new == 1 and len(generator.texts) == 1
    assert updated.catalog_sha256 != artifact.catalog_sha256
    generator.profile = 'otro-modelo'
    _, new = prepare(chunks, generator, updated)
    assert new == 43


@pytest.mark.parametrize('data', [[0.] * DIMENSIONS, [1.] * 10, [float('nan')] * DIMENSIONS,
                                 [float('inf')] * DIMENSIONS])
def test_rejects_invalid_vectors(data):
    with pytest.raises(ValueError):
        normalize(data)


def test_detects_tampered_artifact_duplicates_and_wrong_catalog(artifact):
    data = artifact.model_dump(mode='json', exclude_computed_fields=True)
    altered = copy.deepcopy(data)
    altered['records'][0]['embedding'] = vector(30)
    with pytest.raises(ValueError, match='huella del artefacto'):
        EmbeddingsArtifact.model_validate(altered)
    altered = copy.deepcopy(data)
    altered['records'].append(altered['records'][0])
    with pytest.raises(ValueError, match='duplicados'):
        EmbeddingsArtifact.model_validate(altered)
    altered = copy.deepcopy(data)
    altered['catalog_sha256'] = '0' * 64
    with pytest.raises(ValueError, match='huella del catálogo'):
        EmbeddingsArtifact.model_validate(altered)


def test_indexing_is_idempotent_and_sends_all_modules(artifact):
    connection = FakeConnection()
    assert index(connection, artifact) is True
    assert len(connection.batches) == 43
    arrears_row = next(f for f in connection.batches if f[2] == 'FIN-POL-004')
    assert arrears_row[4] == ['mora', 'churn']
    assert len(json.loads(arrears_row[-1])) == DIMENSIONS
    repeated = FakeConnection({'content_sha256': artifact.content_sha256})
    assert index(repeated, artifact) is False
    assert not repeated.batches and not any('DELETE' in sql for sql, _ in repeated.calls)


@pytest.mark.parametrize('change', [None, {'profile': 'other'}, {'dimensions': 768}, {'catalog_sha256': '0'*64}])
def test_invalid_index_fails_before_loading_the_model(artifact, change):
    metadata = {'profile': PROFILE, 'dimensions': DIMENSIONS, 'catalog_sha256': artifact.catalog_sha256}
    connection = FakeConnection({**metadata, **change} if change else None)
    model = FakeGenerator()
    with pytest.raises(IndexUnavailable):
        search(connection, module='arrears', cutoff=date(2026, 9, 30), query='plazos de pago',
               generator=model, catalog_sha256=artifact.catalog_sha256)
    assert not model.queries


def test_search_parametrizes_input_and_filters_similarity(artifact):
    f = select(load_catalog(), 'arrears', date(2026, 9, 30))[0]
    raw = f.model_dump(mode='json', exclude_computed_fields=True)
    metadata = {'profile': PROFILE, 'dimensions': DIMENSIONS, 'catalog_sha256': artifact.catalog_sha256}
    connection = FakeConnection(metadata, [{'chunk': raw, 'similarity': .9}, {'chunk': raw, 'similarity': .1}])
    query = "plazos'; DROP TABLE algo; --"
    model = FakeGenerator()
    response = search(connection, module='arrears', cutoff=date(2026, 9, 30), query=query,
        generator=model, catalog_sha256=artifact.catalog_sha256, min_similarity=.5, limit=4)
    assert len(response.results) == 1 and response.results[0].similarity == .9
    assert model.queries == [query]
    sql, parameters = next((s, p) for s, p in connection.calls if 'WITH versiones' in s)
    assert query not in sql and parameters['module'] == 'mora' and parameters['limit'] == 4


def test_without_database_the_api_keeps_operating_and_search_returns_503(monkeypatch):
    monkeypatch.delenv('POLITICAS_DATABASE_URL', raising=False)
    monkeypatch.delenv('DATABASE_URL', raising=False)
    monkeypatch.setattr(LocalEmbeddings, 'query', lambda *args: pytest.fail('No debe cargar el modelo'))
    customer = TestClient(app)
    assert customer.get('/policies?module=arrears&cutoff=2026-09-30').status_code == 200
    response = customer.get('/policies/search?module=arrears&cutoff=2026-09-30&query=plazo')
    assert response.status_code == 503
    assert response.json()['code'] == 'vector_search_unavailable'


@pytest.mark.parametrize('extra', ['&limit=0', '&limit=21', '&min_similarity=2', '&query=%20'])
def test_api_rejects_invalid_params(extra):
    response = TestClient(app).get('/policies/search?module=arrears&cutoff=2026-09-30&query=plazo' + extra)
    assert response.status_code == 422


def test_api_returns_service_results(monkeypatch):
    f = load_catalog()[0]
    expected = SearchResult(module='discounts', cutoff=date(2026, 9, 30), profile=PROFILE,
        catalog_sha256=catalog_fingerprint(load_catalog()), results=[PolicyMatch(chunk=f, similarity=.87)])
    monkeypatch.setattr('core.policies.search_configured', lambda **kw: expected)
    response = TestClient(app).get('/policies/search?module=discounts&cutoff=2026-09-30&query=descuentos')
    assert response.status_code == 200 and response.json()['results'][0]['similarity'] == .87


def test_postgres_error_does_not_expose_dsn(monkeypatch):
    import psycopg
    monkeypatch.setenv('POLITICAS_DATABASE_URL', 'postgresql://usuario:secreto@host/bd')
    def fail(*args, **kwargs):
        raise psycopg.OperationalError('postgresql://usuario:secreto@host/bd')
    monkeypatch.setattr('knowledge.vector.psycopg.connect', fail)
    with pytest.raises(IndexUnavailable) as exc:
        search_configured(module='arrears', cutoff=date(2026, 9, 30), query='arrears')
    assert 'secreto' not in str(exc.value)
