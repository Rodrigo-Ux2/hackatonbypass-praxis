"""Consulta de las políticas aplicables por módulo y fecha explícita."""
from datetime import date

from fastapi import APIRouter, HTTPException

from conocimiento.catalogo import FragmentoPolitica, Modulo, PoliticaInvalida, politicas_para

router = APIRouter(prefix='/politicas', tags=['Políticas'])


@router.get('', response_model=list[FragmentoPolitica])
def listar_politicas(modulo: Modulo, corte: date):
    try:
        return politicas_para(modulo, corte)
    except (OSError, PoliticaInvalida) as exc:
        raise HTTPException(503, ('politicas_no_disponibles', str(exc))) from exc
