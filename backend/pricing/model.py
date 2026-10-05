"""One global CatBoost for all SKUs; temporal validation and auditable artifacts."""
from datetime import date as Date, timedelta
import hashlib
import json
from pathlib import Path

import catboost
from catboost import CatBoostRegressor
import numpy as np
import pandas as pd

from pricing.data import CATEGORICAL, FEATURES, VERSION, InsufficientData, future_context, current_price

PARAMS = dict(loss_function='Poisson', eval_metric='Poisson', learning_rate=.06, random_seed=7,
    thread_count=4, cat_features=CATEGORICAL, monotone_constraints={'index_price':-1},
    # No combinations of categoricals: CatBoost crosses them with cuts of numeric variables
    # and those CTRs escape the monotonic constraint on price.
    max_ctr_complexity=1, has_time=True, allow_writing_files=False, verbose=False)


def _metrics(real, predicted):
    real = np.asarray(real, dtype=float); predicted = np.asarray(predicted, dtype=float)
    total = real.sum()
    return {'wape':float(np.abs(real-predicted).sum()/total) if total else None,
            'bias_pct':float(100*(predicted.sum()/total-1)) if total else None}


class DemandModel:
    def __init__(self, model, metadata):
        self.model = model
        self.metadata = metadata

    def predict(self, features):
        # Poisson returns exp(raw); it is specified to avoid ambiguity of the predictor.
        pred = np.asarray(self.model.predict(features[FEATURES], prediction_type='Exponent'), dtype=float)
        if not np.isfinite(pred).all():
            raise InsufficientData('El modelo produjo una demanda no finita')
        return np.maximum(0, pred)

    def save(self, folder: Path):
        folder.mkdir(parents=True, exist_ok=True)
        model = folder/'model.cbm'
        self.model.save_model(str(model))
        self.metadata['model_sha256'] = hashlib.sha256(model.read_bytes()).hexdigest()
        (folder/'metadata.json').write_text(json.dumps(self.metadata,ensure_ascii=False,indent=2)+'\n', encoding='utf-8')

    @classmethod
    def load(cls, folder: Path):
        metadata = json.loads((folder/'metadata.json').read_text(encoding='utf-8'))
        if metadata['version_features'] != VERSION or metadata['features'] != FEATURES:
            raise InsufficientData('Esquema de modelo incompatible; vuelva a entrenar')
        route = folder/'model.cbm'
        if hashlib.sha256(route.read_bytes()).hexdigest() != metadata['model_sha256']:
            raise InsufficientData('El modelo no coincide con su manifiesto')
        model = CatBoostRegressor()
        model.load_model(str(route))
        return cls(model, metadata)

    @classmethod
    def for_cutoff(cls, root: Path, cutoff: Date):
        """`root` is an artifact or a folder of artifacts: it picks the most recent one trained up to the cutoff."""
        if (root/'metadata.json').exists():
            return cls.load(root)
        candidates = []
        for metadata in root.glob('*/metadata.json'):
            until = Date.fromisoformat(json.loads(metadata.read_text(encoding='utf-8'))['trained_until'])
            if until <= cutoff:
                candidates.append((until, metadata.parent))
        if not candidates:
            raise FileNotFoundError(f'No hay modelo de pricing entrenado hasta {cutoff} en {root}')
        return cls.load(max(candidates)[1])


def evaluate_horizon(model, panel, origin, horizon):
    """Forecast frozen from `origin`, as in the simulation, against what was sold afterwards.

    Only warehouse-days with stock are compared: a stockout does not count as a model error.
    """
    end = pd.Timestamp(origin)+pd.Timedelta(days=horizon)
    future = panel[(panel.date > pd.Timestamp(origin)) & (panel.date <= end)]
    rows, omitted = [], 0
    for sku in sorted(panel.sku.unique()):
        try:
            base = future_context(panel, sku, origin, horizon, current_price(panel, sku, origin)['net_price'])
        except InsufficientData:
            omitted += 1
            continue
        base['predicted'] = model.predict(base)
        m = base[['warehouse_id','date','predicted','mean_28d']].merge(
            future.loc[future.sku == sku, ['warehouse_id','date','quantity','censored_stock']],
            on=['warehouse_id','date'], validate='one_to_one')
        m = m[~m.censored_stock]
        rows.append({'sku':sku, 'real':float(m.quantity.sum()), 'model':float(m.predicted.sum()),
                      'baseline':float(m.mean_28d.sum())})
    if not rows:
        raise InsufficientData('Ningún SKU tiene historia suficiente para evaluar el horizonte')
    t = pd.DataFrame(rows)
    error = (t.model-t.real).abs()/t.real.where(t.real > 0)
    return {'type':'frozen_forecast_by_sku', 'origin':str(origin), 'end':str(end.date()),
            'horizon_days':horizon, 'evaluated_sku':len(t), 'omitted_sku':omitted,
            'model':_metrics(t.real, t.model), 'baseline_mean_28d':_metrics(t.real, t.baseline),
            'scope':'Mide el nivel de demanda a precio observado con el contexto congelado del origen; '
                      'no valida la respuesta a precios nunca observados.'}, dict(zip(t.sku, error))


def train(data, panel, *, iterations=300, depth=6, horizon=28):
    rows = panel.loc[panel.trainable].sort_values(['date','sku','warehouse_id'])
    if rows.empty or rows.sku.nunique() < 2:
        raise InsufficientData('El entrenamiento global requiere al menos dos SKU con historial')
    origin = data.cutoff-timedelta(days=horizon)
    validation_start = pd.Timestamp(origin)-pd.Timedelta(days=horizon-1)
    train = rows[rows.date < validation_start]
    validation = rows[(rows.date >= validation_start) & (rows.date <= pd.Timestamp(origin))]
    if train.date.nunique() < 28 or validation.date.nunique() < 14:
        raise InsufficientData('Se requiere historia para entrenamiento, validación y un horizonte de prueba')
    if train.quantity.nunique() < 2:
        raise InsufficientData('La demanda de entrenamiento es constante; no hay variación para aprender una curva')
    parameters = {**PARAMS, 'iterations':iterations, 'depth':depth}
    # All rows weigh the same: weighting days without sales differently biases the demand level.
    selection = CatBoostRegressor(**parameters)
    selection.fit(train[FEATURES], train.quantity, eval_set=(validation[FEATURES], validation.quantity),
                  early_stopping_rounds=40)
    # The test horizon (after the origin) takes no part in the fit or in early stopping.
    evaluation, error_sku = evaluate_horizon(DemandModel(selection, {}), panel, origin, horizon)
    evaluation.update({'validation_start':str(validation_start.date()), 'rows_train':len(train),
                       'validation_rows':len(validation)})
    best = max(1, selection.tree_count_)
    model = CatBoostRegressor(**{**parameters,'iterations':best})
    model.fit(rows[FEATURES], rows.quantity)
    support = {}
    for sku, g in rows.groupby('sku'):
        sales = g[g.quantity > 0]
        if sales.empty:
            continue
        q = g.index_price.quantile([.05,.5,.95])
        support[sku] = {'days_with_sale':int(sales.date.nunique()), 'observable_rows':len(g),
            'list_levels':int(g.current_list.round(2).nunique()),
            'index_price_p05':float(q.loc[.05]), 'index_price_p95':float(q.loc[.95]),
            'price_variation_pct':float((q.loc[.95]-q.loc[.05])/q.loc[.5]*100),
            'horizon_error_pct':None if pd.isna(error_sku.get(sku)) else float(100*error_sku[sku])}
    metadata = {'model_id':f'catboost-global-{data.cutoff}-{data.fingerprint[:12]}',
        'algorithm':'CatBoostRegressor global Poisson, monótono decreciente en precio_indice',
        'catboost_version':catboost.__version__,
        'version_features':VERSION, 'features':FEATURES, 'categorical':CATEGORICAL,
        'trained_until':str(data.cutoff),'data_sha256':data.fingerprint,
        'iterations':best,'trained_sku':int(rows.sku.nunique()),'panel_rows':len(panel),
        'final_training_rows':len(rows), 'censored_rows_stock':int(panel.censored_stock.sum()),
        'evaluation':evaluation, 'support_by_sku':support,
        'feature_importance':dict(zip(FEATURES,map(float,model.feature_importances_))),
        'limitations':['Demanda medida por unidades de pedidos no cancelados, no demanda perdida observada.',
            'Bodega inferida por ciudad; no existe bodega por pedido. Cancelación y atributos de catálogo son foto final.',
            'Precios observacionales: la lista cambia una vez y los descuentos siguen la mezcla de clientes; '
            'no hay experimentos de precio, así que la elasticidad no está identificada causalmente.',
            'Los árboles no extrapolan: fuera del rango de precios observado la curva del modelo es plana '
            'y el optimizador la prolonga con una elasticidad explícita.',
            'Días con quiebre o inventario desconocido se excluyen del entrenamiento y de los promedios de demanda.']}
    return DemandModel(model,metadata)
