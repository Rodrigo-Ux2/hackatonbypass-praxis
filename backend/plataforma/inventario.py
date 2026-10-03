"""API de inventario; no depende de claves de LLM ni de la cola de análisis."""
from datetime import date

from fastapi import APIRouter, HTTPException, Query

from contratos.inventario import PlanInventario

router = APIRouter(prefix='/inventario', tags=['Inventario'])


@router.get('/modelo')
def estado_modelo():
    from inventario.servicio import cargar_modelo
    try:
        return cargar_modelo().metadata
    except FileNotFoundError as error:
        raise HTTPException(503, ('modelo_no_disponible', str(error))) from error
    except ValueError as error:
        raise HTTPException(409, ('modelo_incompatible', str(error))) from error


@router.get('/plan', response_model=PlanInventario)
def obtener_plan(corte: date, meses: int = Query(3, ge=1, le=6),
                 sku: str | None = None, bodega_id: str | None = None):
    from inventario.servicio import generar_plan
    try:
        return generar_plan(corte, meses, sku, bodega_id)
    except FileNotFoundError as error:
        raise HTTPException(503, ('inventario_no_configurado', str(error))) from error
    except LookupError as error:
        raise HTTPException(404, ('serie_no_encontrada', str(error))) from error
    except ValueError as error:
        raise HTTPException(422, ('inventario_invalido', str(error))) from error
