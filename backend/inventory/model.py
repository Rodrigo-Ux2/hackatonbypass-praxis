"""Global direct multi-horizon LightGBM, temporal backtest with label purging."""
import hashlib
import json
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from inventory.features import CATEGORICAL, FEATURES, VERSION, dataset, origin_rows, periods

PARAMS = dict(objective='regression_l1', learning_rate=.05, num_leaves=15,
    min_data_in_leaf=30, feature_fraction=1., bagging_fraction=1., lambda_l2=1.,
    verbosity=-1, seed=42, deterministic=True, force_col_wise=True, num_threads=2)


def metrics(real, estimated):
    real, estimated = np.asarray(real, dtype=float), np.asarray(estimated, dtype=float)
    error = estimated - real
    denominator = np.abs(real).sum()
    smape = np.divide(2 * np.abs(error), np.abs(real) + np.abs(estimated),
                      out=np.zeros_like(error), where=(np.abs(real) + np.abs(estimated)) > 0)
    return {'n': len(real), 'mae': float(np.abs(error).mean()),
        'rmse': float(np.sqrt(np.square(error).mean())),
        'wape_pct': float(100 * np.abs(error).sum() / denominator) if denominator else None,
        'smape_pct': float(100 * smape.mean()), 'bias_units': float(error.mean()),
        'bias_pct': float(100 * error.sum() / denominator) if denominator else None}


class DemandModel:
    def __init__(self, booster, categories, metadata):
        self.booster, self.categories, self.metadata = booster, categories, metadata

    @staticmethod
    def matrix(rows, categories):
        x = rows[FEATURES].copy()
        for c in CATEGORICAL:
            # Categories learned ONLY in train; unknown -> -1 (missing in LightGBM).
            x[c] = pd.Categorical(x[c], categories=categories[c]).codes.astype('int32')
        return x

    @classmethod
    def adjust(cls, rows, iterations=160):
        categories = {c: sorted(rows[c].unique().tolist()) for c in CATEGORICAL}
        matrix = cls.matrix(rows, categories)
        train = lgb.Dataset(matrix, label=rows.daily_target, categorical_feature=CATEGORICAL)
        booster = lgb.train(PARAMS, train, num_boost_round=iterations)
        return cls(booster, categories, {})

    def estimate(self, rows):
        values = np.maximum(0., self.booster.predict(self.matrix(rows, self.categories), num_threads=2))
        # Little history: explicit baseline, not 90 fictitious days of zeros.
        few = rows.history_days.to_numpy() < 90
        values[few] = (rows.demand_30d / rows.history_days.clip(upper=30)).to_numpy()[few]
        if not np.isfinite(values).all():
            raise ValueError('El modelo produjo una predicción no finita')
        return values * rows.period_days.to_numpy()

    def forecast(self, data, cutoff, months):
        cutoff = pd.Timestamp(cutoff)
        if not 1 <= months <= self.metadata['max_months']:
            raise ValueError('Horizonte fuera de los meses entrenados')
        if data.target != self.metadata['target']:
            raise ValueError('La fuente de demanda no coincide con la del modelo')
        if cutoff < pd.Timestamp(self.metadata['trained_until']):
            raise ValueError('El modelo contiene etiquetas posteriores al corte; entrene otro modelo para replay')
        frame = origin_rows(data.daily, cutoff, months)
        frame['forecast_demand'] = self.estimate(frame)
        frame['method'] = np.where(frame.history_days < 90, 'baseline_short_history', 'lightgbm')
        return frame

    def save(self, destination):
        destination = Path(destination)
        destination.mkdir(parents=True, exist_ok=True)
        self.booster.save_model(str(destination / 'model.txt'))
        metadata = {**self.metadata, 'categories': self.categories, 'features': FEATURES,
                    'model_sha256': hashlib.sha256((destination / 'model.txt').read_bytes()).hexdigest()}
        (destination / 'metadata.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2,
                                                        allow_nan=False), encoding='utf-8')

    @classmethod
    def load(cls, route):
        route = Path(route)
        metadata = json.loads((route / 'metadata.json').read_text(encoding='utf-8'))
        if metadata['version'] != VERSION or metadata['features'] != FEATURES:
            raise ValueError('Artefacto incompatible: reentrene el modelo')
        if hashlib.sha256((route / 'model.txt').read_bytes()).hexdigest() != metadata['model_sha256']:
            raise ValueError('El modelo no coincide con la huella de sus metadatos')
        return cls(lgb.Booster(model_file=str(route / 'model.txt')), metadata['categories'], metadata)


def train(data, months=3, folds=3, iterations=160):
    if not 1 <= months <= 6 or not 2 <= folds <= 6 or not 10 <= iterations <= 2000:
        raise ValueError('Use 1–6 meses, 2–6 cortes de validación y 10–2000 iteraciones')
    rows = dataset(data.daily, months)
    candidates = sorted(o for o in rows.origin.unique()
        if pd.Timestamp(o).is_month_end and periods(o, months)[-1][2] <= data.end)
    evaluations, cutoffs_detail = [], []
    for origin in candidates:
        # The gap is determined by the end of the LABEL, not by the row index.
        train = rows.loc[rows.end <= origin]
        test = rows.loc[rows.origin == origin]
        if train.origin.nunique() < 3 or test.horizon.nunique() != months:
            continue
        cutoffs_detail.append((pd.Timestamp(origin), train, test))
    if len(cutoffs_detail) < folds:
        raise ValueError(f'Historia insuficiente para {folds} cortes completos de {months} meses; '
                         f'disponibles: {len(cutoffs_detail)}. Reduzca horizonte/cortes o aporte más historia.')
    reports = []
    for origin, train, test in cutoffs_detail[-folds:]:
        model = DemandModel.adjust(train, iterations)
        test = test.copy()
        test['forecast'] = model.estimate(test)
        test['baseline'] = test.demand_30d / 30 * test.period_days
        evaluations.append(test)
        reports.append({'origin': str(origin.date()), 'train_rows': len(train), 'test_rows': len(test),
            'last_label_train': str(train.end.max().date()),
            'first_day_test': str(test.start.min().date()), 'last_day_test': str(test.end.max().date()),
            'model': metrics(test.real, test.forecast), 'baseline_30d': metrics(test.real, test.baseline)})
    evaluation = pd.concat(evaluations, ignore_index=True)
    def break_down(columns):
        result = []
        for key, group in evaluation.groupby(columns):
            key = key if isinstance(key, tuple) else (key,)
            result.append({**dict(zip(columns, [int(x) if isinstance(x, np.integer) else x for x in key])),
                'model': metrics(group.real, group.forecast),
                'baseline_30d': metrics(group.real, group.baseline)})
        return result
    model_global = metrics(evaluation.real, evaluation.forecast)
    global_base = metrics(evaluation.real, evaluation.baseline)
    report = {'method': 'walk_forward_with_purge_by_label_end', 'unit': 'units_by_period',
        'fixed_hyperparameters': True, 'cutoffs': reports, 'global': model_global,
        'baseline_30d': global_base, 'by_horizon': break_down(['horizon']),
        'by_warehouse_sku': break_down(['sku', 'warehouse_id']),
        'exceeds_baseline_mae': model_global['mae'] < global_base['mae']}
    model = DemandModel.adjust(rows, iterations)
    fingerprint = hashlib.sha256(pd.util.hash_pandas_object(
        data.daily.sort_values(['sku', 'warehouse_id', 'date']), index=False).values.tobytes()).hexdigest()
    model.metadata = {'version': VERSION, 'algorithm': 'LightGBM global directo',
        'lightgbm_version': lgb.__version__, 'target': data.target, 'max_months': months,
        'trained_until': str(data.end.date()), 'data_start': str(data.daily.date.min().date()),
        'training_rows': len(rows), 'data_sha256': fingerprint, 'parameters': PARAMS,
        'iterations': iterations, 'validation': report,
        'limitations': [
            'ABC histórica reconstruida con ventas de 90 días; no se usa la ABC actual del catálogo en features.',
            'Pedidos mide demanda solicitada bruta: no se usan cancelaciones sin fecha del evento.'
            if data.target == 'orders' else 'Salidas mide demanda atendida; puede subestimar demanda en quiebres.',
            'Un año de historia no permite validar estacionalidad anual recurrente.',
            'Los cortes evalúan decisiones de pronóstico; horizontes de cortes sucesivos pueden solaparse.',
            'Proveedor, riesgo JEV, órdenes futuras y estados finales no son variables del modelo.']}
    return model, evaluation
