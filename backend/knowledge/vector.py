"""Transactional indexing and pgvector retrieval with isolation by module and date."""
import json
import os
from datetime import date

import psycopg
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from adapters import policies
from adapters.db import connect, english_row
from knowledge.catalog import PolicyChunk, MODULES, Module, load_catalog
from knowledge.embeddings import (DIMENSIONS, PROFILE, EmbeddingsArtifact, LocalEmbeddings,
                                      catalog_fingerprint, normalize)


class IndexUnavailable(RuntimeError):
    pass


class PolicyMatch(BaseModel):
    chunk: PolicyChunk
    similarity: float = Field(ge=-1, le=1, description="Cosine similarity; it is not a probability of compliance")


class SearchResult(BaseModel):
    module: Module | None = Field(description="None: all current policies")
    cutoff: date
    profile: str
    catalog_sha256: str
    results: list[PolicyMatch]


def _vector_literal(vector):
    return json.dumps(normalize(vector), allow_nan=False)


def index(connection, artifact: EmbeddingsArtifact) -> bool:
    """No DDL. The caller commits the transaction; a failure rolls back the whole update."""
    if artifact.profile != PROFILE:
        raise ValueError('El perfil del artefacto no coincide con el modelo instalado; regenérelo')
    with connection.transaction():
        connection.execute('SELECT pg_advisory_xact_lock(814207384)')
        current = connection.execute('SELECT contenido_sha256 FROM centinela_conocimiento.indice WHERE id=1').fetchone()
        if current and current['content_sha256'] == artifact.content_sha256:
            return False
        # Only this derived index is replaced. Readers see the previous one until the commit.
        connection.execute('DELETE FROM centinela_conocimiento.fragmentos')
        with connection.cursor() as cursor:
            cursor.executemany('''
                INSERT INTO centinela_conocimiento.fragmentos
                    (chunk_id, version, codigo, vigente_desde, modulos, huella, fragmento, embedding)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s::public.vector)
            ''', [(r.chunk.id, r.chunk.version, r.chunk.code, r.chunk.valid_from,
                   [policies.module_to_legacy(m) for m in r.chunk.modules], r.chunk.fingerprint,
                   Jsonb(policies.to_legacy(r.chunk.model_dump(mode='json', exclude_computed_fields=True))),
                   _vector_literal(r.embedding)) for r in artifact.records])
        connection.execute('''
            INSERT INTO centinela_conocimiento.indice
                (id, perfil, dimensiones, catalogo_sha256, contenido_sha256, fragmentos)
            VALUES (1, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO UPDATE SET perfil=excluded.perfil, dimensiones=excluded.dimensiones,
                catalogo_sha256=excluded.catalogo_sha256, contenido_sha256=excluded.contenido_sha256,
                fragmentos=excluded.fragmentos, actualizado_en=now()
        ''', (artifact.profile, DIMENSIONS, artifact.catalog_sha256,
              artifact.content_sha256, len(artifact.records)))
    return True


SEARCH_SQL = '''
    WITH versiones AS (
        SELECT codigo, max(version) AS version
        FROM centinela_conocimiento.fragmentos
        WHERE vigente_desde <= %(corte)s GROUP BY codigo
    )
    SELECT f.fragmento, 1 - (f.embedding OPERATOR(public.<=>) %(vector)s::public.vector) AS similitud
    FROM centinela_conocimiento.fragmentos f
    JOIN versiones v ON v.codigo=f.codigo AND v.version=f.version
    WHERE (%(modulo)s::text IS NULL OR %(modulo)s::text = ANY(f.modulos)) AND f.vigente_desde <= %(corte)s
    ORDER BY f.embedding OPERATOR(public.<=>) %(vector)s::public.vector
    LIMIT %(limite)s
'''


def search(connection, *, module: Module | None, cutoff: date, query: str, generator, catalog_sha256: str,
           limit=8, min_similarity=0.0) -> SearchResult:
    if (module is not None and module not in MODULES) or not 1 <= limit <= 20 or not 0 <= min_similarity <= 1:
        raise ValueError('Módulo, límite o similitud mínima inválidos')
    if not query.strip() or len(query) > 2000:
        raise ValueError('La consulta debe tener entre 1 y 2000 caracteres')
    with connection.transaction():
        # Same snapshot for metadata and index during a concurrent reindexing.
        connection.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        connection.execute("SET LOCAL statement_timeout = '5s'")
        metadata = connection.execute('SELECT * FROM centinela_conocimiento.indice WHERE id=1').fetchone()
        if not metadata:
            raise IndexUnavailable('Índice vacío. Prepare los vectores y ejecute indexar.')
        if metadata['profile'] != generator.profile or metadata['dimensions'] != DIMENSIONS:
            raise IndexUnavailable('Modelo del índice incompatible; prepare e indexe con el modelo actual.')
        if metadata['catalog_sha256'] != catalog_sha256:
            raise IndexUnavailable('Índice desactualizado respecto al catálogo; prepare e indexe nuevamente.')
        vector = _vector_literal(generator.query(query))
        connection.execute('SET LOCAL hnsw.ef_search = 100')
        connection.execute("SET LOCAL hnsw.iterative_scan = 'strict_order'")
        rows = connection.execute(SEARCH_SQL, {'cutoff': cutoff, 'module': policies.module_to_legacy(module),
            'vector': vector, 'limit': limit}).fetchall()
        results = [PolicyMatch(chunk=PolicyChunk.model_validate(policies.from_legacy(f['chunk'])),
                        similarity=max(-1., min(1., float(f['similarity']))))
                      for f in rows if f['similarity'] >= min_similarity]
    return SearchResult(module=module, cutoff=cutoff, profile=metadata['profile'],
                             catalog_sha256=metadata['catalog_sha256'], results=results)


def url_search():
    url = os.getenv('POLITICAS_DATABASE_URL') or os.getenv('DATABASE_URL')
    if not url:
        raise IndexUnavailable('Configure POLITICAS_DATABASE_URL o DATABASE_URL cuando PostgreSQL esté disponible.')
    return url


def search_configured(*, module, cutoff, query, limit=8, min_similarity=0.0):
    url = url_search()  # Fail before loading the model if there is no configured database.
    try:
        with connect(url, autocommit=True, row_factory=english_row, connect_timeout=3) as connection:
            return search(connection, module=module, cutoff=cutoff, query=query,
                          generator=LocalEmbeddings(), catalog_sha256=catalog_fingerprint(load_catalog()),
                          limit=limit, min_similarity=min_similarity)
    except psycopg.Error as exc:
        # Do not leak DSN, host, user or passwords to the client.
        raise IndexUnavailable('PostgreSQL/pgvector no disponible. Revise conexión y migración 08.') from exc


def index_configured(artifact):
    url = os.getenv('POLITICAS_INDEX_DATABASE_URL') or os.getenv('APP_DATABASE_URL')
    if not url:
        raise IndexUnavailable('Configure POLITICAS_INDEX_DATABASE_URL o APP_DATABASE_URL para indexar.')
    if artifact.catalog_sha256 != catalog_fingerprint(load_catalog()):
        raise ValueError('El artefacto no representa el catálogo completo actual; prepare-vectores nuevamente')
    try:
        with connect(url, autocommit=True, row_factory=english_row, connect_timeout=3) as connection:
            return index(connection, artifact)
    except psycopg.Error as exc:
        raise IndexUnavailable('No se pudo indexar. Revise migración 08 y permisos de escritura.') from exc
