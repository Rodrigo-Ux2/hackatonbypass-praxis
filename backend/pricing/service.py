"""Explicit loading of the artifact and the configured source; without training during a request."""
import os
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

from contracts.pricing import PricingRequest
from pricing.data import InsufficientData, load_csv, load_postgres, daily_panel
from pricing.model import DemandModel
from pricing.optimizer import simulate

# One artifact per training cutoff: artifacts/pricing/<YYYY-MM-DD>/{model.cbm,metadata.json}
DEFAULT_MODELS = Path(__file__).resolve().parents[1]/'artifacts'/'pricing'


def _load(cutoff: date):
    if os.getenv('CENTINELA_DATOS') == 'csv' and os.getenv('KIT_DIR'):
        return load_csv(Path(os.environ['KIT_DIR']), cutoff)
    if os.getenv('DATABASE_URL'):
        return load_postgres(os.environ['DATABASE_URL'], cutoff)
    raise InsufficientData('Configure DATABASE_URL o CENTINELA_DATOS=csv con KIT_DIR')


def simulate_configured(request):
    root = Path(os.getenv('PRICING_MODEL_DIR', str(DEFAULT_MODELS)))
    model = DemandModel.for_cutoff(root,request.cutoff_date)
    data = _load(request.cutoff_date)
    return simulate(data,daily_panel(data),model,request)


@lru_cache(maxsize=2)
def _data_and_panel(cutoff: date, source: tuple):
    data = _load(cutoff)
    return data, daily_panel(data)


def simulate_rise(sku: str, rise_date: date, new_cost: float, **options):
    """Simulation of a rise that already happened, seen from the previous day: previous cost versus the new one.

    The API only simulates at the clock's cutoff; for a rise in force that cutoff already carries the new cost and the
    comparison would be zero. The panel is built once per cutoff and source.
    """
    cutoff = rise_date-timedelta(days=1)
    root = Path(os.getenv('PRICING_MODEL_DIR', str(DEFAULT_MODELS)))
    model = DemandModel.for_cutoff(root, cutoff)
    source = (os.getenv('CENTINELA_DATOS'), os.getenv('KIT_DIR'), os.getenv('DATABASE_URL'))
    data, panel = _data_and_panel(cutoff, source)
    return simulate(data, panel, model, PricingRequest(sku=sku, new_cost=new_cost, cutoff_date=cutoff, **options))
