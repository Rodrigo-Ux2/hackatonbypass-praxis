"""Application adapter: loads trained artifacts, never trains on a GET."""
import json
import os
from datetime import date
from functools import lru_cache
from pathlib import Path

import pandas as pd

from adapters.kit import kit_path, read_table
from inventory.data import load_csv, from_tables
from inventory.model import DemandModel
from inventory.planning import build_plan

TABLES = ('daily_inventory', 'orders', 'detail_orders', 'products', 'purchase_orders', 'suppliers')


def model_route():
    return Path(os.getenv('INVENTARIO_MODELO_DIR', Path(__file__).resolve().parents[1] / 'artifacts' / 'inventory'))


def kit_route() -> Path | None:
    root = os.getenv('INVENTARIO_KIT_DIR') or os.getenv('KIT_DIR')
    return Path(root) if root else None


def _artifacts(route: Path) -> list[tuple[date, Path]]:
    """The folder can be an artifact or contain one per cutoff: <path>/<YYYY-MM-DD>/."""
    folders = [route] if (route / 'metadata.json').is_file() else sorted(p for p in route.glob('*') if (p / 'metadata.json').is_file())
    result = []
    for folder in folders:
        if (folder / 'model.txt').is_file():
            trained = json.loads((folder / 'metadata.json').read_text(encoding='utf-8'))['trained_until']
            result.append((date.fromisoformat(trained), folder))
    return sorted(result)


@lru_cache(maxsize=4)
def _load(folder: str, fingerprint: float) -> DemandModel:
    return DemandModel.load(folder)


def load_model(cutoff: date | None = None) -> DemandModel:
    """Latest artifact trained up to the cutoff; without a cutoff, the most recent. A model later than the cutoff
    contains labels from the future and is not used for a replay."""
    artifacts = _artifacts(model_route())
    if not artifacts:
        raise FileNotFoundError('Entrene el modelo con python -m tools.inventory train')
    eligible = [a for a in artifacts if cutoff is None or a[0] <= cutoff]
    if not eligible:
        raise ValueError(f'Los modelos disponibles contienen etiquetas posteriores al corte {cutoff} (el primero se '
                         f'entrenó hasta el {artifacts[0][0]}); entrene otro modelo para replay')
    folder = eligible[-1][1]
    return _load(str(folder), (folder / 'model.txt').stat().st_mtime)


@lru_cache(maxsize=1)
def _tables(root: str, fingerprint: tuple) -> tuple[pd.DataFrame, ...]:
    base = Path(root)
    for candidate in (base / 'datos' / 'csv', base / 'csv'):
        if candidate.is_dir():
            base = candidate
            break
    return tuple(read_table(base, n, encoding='utf-8-sig', keep_default_na=False) for n in TABLES)


def data_at_cutoff(cutoff, target='orders'):
    """Kit tables read once per process and filtered at the cutoff on each call."""
    root = kit_route()
    if root is None:
        raise FileNotFoundError('Configure INVENTARIO_KIT_DIR o KIT_DIR con los CSV del kit')
    files = sorted(root.rglob(kit_path('.', 'daily_inventory').name))
    fingerprint = tuple(f.stat().st_mtime for f in files)
    return from_tables(*_tables(str(root), fingerprint), target=target, cutoff=cutoff)


def generate_plan(cutoff, months=3, sku=None, warehouse_id=None):
    """Forecasting takes seconds: with the same model, the same CSVs and the same query the plan is reused."""
    model = load_model(cutoff)
    root = kit_route()
    if root is None:
        raise FileNotFoundError('Configure INVENTARIO_KIT_DIR o KIT_DIR con los CSV del kit')
    fingerprint = tuple((str(f), f.stat().st_mtime) for f in sorted(root.rglob('*.csv')))
    return _plan(model, str(root), fingerprint, cutoff, months, sku or None, warehouse_id or None)


@lru_cache(maxsize=16)
def _plan(model, root, fingerprint, cutoff, months, sku, warehouse_id):
    data = load_csv(Path(root), target=model.metadata['target'], cutoff=cutoff)
    forecast = model.forecast(data, cutoff, months)
    if sku:
        forecast = forecast.loc[forecast.sku == sku]
    if warehouse_id:
        forecast = forecast.loc[forecast.warehouse_id == warehouse_id]
    if forecast.empty:
        raise LookupError('No existe esa combinación SKU/bodega en el corte')
    return build_plan(data, forecast, model.metadata, cutoff)
