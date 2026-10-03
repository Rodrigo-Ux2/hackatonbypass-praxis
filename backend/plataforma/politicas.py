"""Consulta de las políticas aplicables por módulo y fecha explícita."""
from datetime import date

from fastapi import APIRouter, HTTPException, Query

from conocimiento.catalogo import FragmentoPolitica, Modulo, PoliticaInvalida, politicas_para
from conocimiento.embeddings import VectorizacionNoDisponible
from conocimiento.vectorial import IndiceNoDisponible, ResultadoBusqueda, buscar_configurado

router = APIRouter(prefix='/politicas', tags=['Políticas'])


@router.get('', response_model=list[FragmentoPolitica])
def listar_politicas(modulo: Modulo, corte: date):
    try:
        return politicas_para(modulo, corte)
    except (OSError, PoliticaInvalida) as exc:
        raise HTTPException(503, ('politicas_no_disponibles', str(exc))) from exc


@router.get('/buscar', response_model=ResultadoBusqueda)
def buscar_politicas(modulo: Modulo, corte: date, consulta: str = Query(min_length=1, max_length=2000),
                    limite: int = Query(8, ge=1, le=20), similitud_minima: float = Query(0, ge=0, le=1)):
    if not consulta.strip():
        raise HTTPException(422, ('consulta_invalida', 'La consulta no puede estar vacía'))
    try:
        return buscar_configurado(modulo=modulo, corte=corte, consulta=consulta,
                                 limite=limite, similitud_minima=similitud_minima)
    except (IndiceNoDisponible, VectorizacionNoDisponible, OSError, PoliticaInvalida) as exc:
        raise HTTPException(503, ('busqueda_vectorial_no_disponible', str(exc))) from exc
