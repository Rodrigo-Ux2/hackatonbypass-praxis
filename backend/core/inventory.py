"""Inventory API; it does not depend on LLM keys or on the analysis queue."""
from datetime import date

from fastapi import APIRouter, HTTPException, Query

from contracts.inventory import InventoryPlan

router = APIRouter(prefix='/inventory', tags=['Inventory'])


@router.get('/model')
def model_status():
    from inventory.service import load_model
    try:
        return load_model().metadata
    except FileNotFoundError as error:
        raise HTTPException(503, ('model_unavailable', str(error))) from error
    except ValueError as error:
        raise HTTPException(409, ('model_incompatible', str(error))) from error


@router.get('/plan', response_model=InventoryPlan)
def get_plan(cutoff: date, months: int = Query(3, ge=1, le=6),
                 sku: str | None = None, warehouse_id: str | None = None):
    from inventory.service import generate_plan
    try:
        return generate_plan(cutoff, months, sku, warehouse_id)
    except FileNotFoundError as error:
        raise HTTPException(503, ('inventory_not_configured', str(error))) from error
    except LookupError as error:
        raise HTTPException(404, ('series_not_found', str(error))) from error
    except ValueError as error:
        raise HTTPException(422, ('invalid_inventory', str(error))) from error
