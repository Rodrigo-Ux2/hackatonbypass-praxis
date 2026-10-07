"""Optional retrieval once per analysis; keeps all mandatory rules."""
import os

from agents.errors import AgentFailure
from knowledge.embeddings import VectorizationUnavailable
from knowledge.vector import IndexUnavailable, search_configured


def recover(alert, policies):
    mode = os.getenv('POLITICAS_BUSQUEDA', 'catalogo')
    if mode in ('catalogo', 'catalog'):
        return policies, None
    if mode != 'pgvector':
        raise AgentFailure('invalid_policies_config', 'POLITICAS_BUSQUEDA debe ser catalogo o pgvector')
    module = {'growing_arrears': 'arrears', 'overdue_receivables': 'arrears', 'over_credit_limit': 'arrears',
              'receivables_concentration': 'arrears', 'churning_customer': 'churn', 'discount_outside_policy': 'discounts',
              'erosion_margin': 'pricing', 'price_outside_list': 'pricing',
              'stockout_stock': 'inventory'}[alert.type]
    try:
        result = search_configured(module=module, cutoff=alert.simulated_date,
                                       query=alert.title[:2000], limit=8)
    except (IndexUnavailable, VectorizationUnavailable, OSError) as exc:
        raise AgentFailure('policies_vectoriales_unavailable', str(exc)) from exc
    known = {(p.chunk_id, int(p.version)): p for p in policies}
    relevant = []
    for match in result.results:
        f = match.chunk
        p = known.get((f.id, f.version))
        if p is None or p.fingerprint != f.fingerprint:
            raise AgentFailure('stale_policies', 'El catálogo cambió durante la ejecución; reinicie la API')
        relevant.append(p)
    # Similarity prioritizes context, but never removes bans or business rules.
    selected = {p.chunk_id for p in relevant}
    sorted = (*relevant, *(p for p in policies if p.chunk_id not in selected))
    trace = {'profile': result.profile, 'catalog_sha256': result.catalog_sha256,
             'chunks': [{'chunk_id': c.chunk.id, 'similarity': c.similarity} for c in result.results]}
    return sorted, trace
