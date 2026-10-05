"""Optional semantic check with the real weights already downloaded; it uses neither network nor Postgres."""
import os
from datetime import date

import pytest

from knowledge.catalog import load_catalog, select
from knowledge.embeddings import DEFAULT_ARTIFACT, PROFILE, EmbeddingsArtifact, LocalEmbeddings, catalog_fingerprint

pytestmark = pytest.mark.skipif(os.getenv('POLITICAS_PROBAR_MODELO_LOCAL') != '1',
                                reason='Prueba local optativa; requiere preparar-vectores')


@pytest.mark.parametrize('module,query,expected', [
    ('arrears', 'Qué hacer con un cliente con más de 60 días vencidos', 'FIN-POL-004-SEG-MAS-60'),
    ('discounts', 'Tope de descuento permitido para Mayoristas', 'COM-POL-002-TOPE-MAYORISTAS'),
    ('inventory', 'Cobertura mínima de productos clase A', 'OPE-POL-007-COB-A'),
    ('pricing', 'Margen mínimo de la línea Hogar', 'OPE-POL-007-MARGEN-HOGAR'),
])
def test_expected_chunk_in_vector_context(module, query, expected):
    artifact = EmbeddingsArtifact.load(DEFAULT_ARTIFACT)
    assert artifact.profile == PROFILE and artifact.catalog_sha256 == catalog_fingerprint(load_catalog())
    allowed = {(f.id, f.version) for f in select(load_catalog(), module, date(2026, 9, 30))}
    vector_query = LocalEmbeddings().query(query)
    ranking = sorted(((sum(a*b for a, b in zip(vector_query, r.embedding)), r.chunk.id)
                      for r in artifact.records if (r.chunk.id, r.chunk.version) in allowed), reverse=True)
    # The context of eight fragments is evaluated, not a decision on numeric thresholds.
    assert expected in [ident for _, ident in ranking[:8]]
