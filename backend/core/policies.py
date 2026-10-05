"""Query of the policies applicable by module and explicit date."""
from datetime import date

from fastapi import APIRouter, HTTPException, Query

from knowledge.catalog import PolicyChunk, Module, InvalidPolicy, policies_for
from knowledge.embeddings import VectorizationUnavailable
from knowledge.vector import IndexUnavailable, SearchResult, search_configured

router = APIRouter(prefix='/policies', tags=['Policies'])


@router.get('', response_model=list[PolicyChunk])
def list_policies(module: Module, cutoff: date):
    try:
        return policies_for(module, cutoff)
    except (OSError, InvalidPolicy) as exc:
        raise HTTPException(503, ('policies_unavailable', str(exc))) from exc


@router.get('/search', response_model=SearchResult)
def search_policies(module: Module, cutoff: date, query: str = Query(min_length=1, max_length=2000),
                    limit: int = Query(8, ge=1, le=20), min_similarity: float = Query(0, ge=0, le=1)):
    if not query.strip():
        raise HTTPException(422, ('invalid_query', 'La consulta no puede estar vacía'))
    try:
        return search_configured(module=module, cutoff=cutoff, query=query,
                                 limit=limit, min_similarity=min_similarity)
    except (IndexUnavailable, VectorizationUnavailable, OSError, InvalidPolicy) as exc:
        raise HTTPException(503, ('vector_search_unavailable', str(exc))) from exc
