"""Complete daily panel, current prices and censoring due to lack of inventory."""
from dataclasses import dataclass
from datetime import date as Date
from pathlib import Path
import hashlib

import numpy as np
import pandas as pd

from adapters.db import column_names
from adapters.kit import legacy_column, read_table
from adapters.names import KIT_FILES
from agents.queries import connect
from data.customers import WAREHOUSES

TABLES = ('supplier_costs', 'price_list', 'orders', 'detail_orders', 'products',
          'customers', 'daily_inventory', 'ref_line_min_margin')
SEGMENTS = ('Grandes superficies', 'Mayoristas', 'Minoristas', 'Institucional')
CHANNELS = ('Asesor en campo', 'Televenta', 'Portal B2B')
CATEGORICAL = ['sku', 'warehouse_id', 'line', 'abc_class', 'supplier_id']
MIX = [f'segment_{i}' for i in range(len(SEGMENTS))] + [f'channel_{i}' for i in range(len(CHANNELS))]
# index_price is the only variable the optimizer moves; the rest describes the context at the cutoff.
FEATURES = CATEGORICAL + ['index_price', 'log_reference_list', 'week_day', 'month',
    'month_day', 'trend_days', 'mean_7d', 'mean_28d', 'discount_28d', *[f'{x}_28d' for x in MIX]]
VERSION = 'pricing-diario-2'
# Read-only views of the database (original names) for each table.
VIEWS = {'supplier_costs': 'v_pricing_costos_proveedor', 'price_list': 'v_pricing_lista_precios',
         'orders': 'v_pricing_pedidos', 'detail_orders': 'v_pricing_pedidos_detalle', 'products': 'v_pricing_productos',
         'customers': 'v_pricing_clientes', 'daily_inventory': 'v_pricing_inventario_diario',
         'ref_line_min_margin': 'v_pricing_ref_margen_minimo_linea'}


class InsufficientData(ValueError):
    pass


@dataclass
class PricingData:
    cutoff: Date
    tables: dict[str, pd.DataFrame]

    def __post_init__(self):
        self.tables = {k: v.copy() for k, v in self.tables.items()}
        for name, field in [('orders','date'), ('customers','signup_date'),
                ('daily_inventory','date'), ('supplier_costs','effective_date'),
                ('price_list','effective_date')]:
            t = self.tables[name]
            t[field] = pd.to_datetime(t[field]).astype('datetime64[ns]')
            self.tables[name] = t[t[field] <= pd.Timestamp(self.cutoff)].copy()
        ids = self.tables['orders']['order_id']
        self.tables['detail_orders'] = self.tables['detail_orders'].loc[
            lambda d: d.order_id.isin(ids)].copy()
        # Never persist catalog names in the model or in its metadata.
        for name in ('customers', 'products'):
            self.tables[name] = self.tables[name].drop(columns=['name'], errors='ignore')

    @property
    def fingerprint(self):
        """Hashed with the kit's original table and column names, so the IDs of trained models do not change."""
        h = hashlib.sha256(VERSION.encode())
        for name in TABLES:
            t = self.tables[name].rename(columns=legacy_column).sort_index(axis=1)
            rows = pd.util.hash_pandas_object(t, index=False).to_numpy()
            h.update(KIT_FILES.get(name, name).encode()); h.update(np.sort(rows).tobytes())
        return h.hexdigest()


def load_csv(kit: Path, cutoff: Date):
    return PricingData(cutoff, {n: read_table(kit/'datos'/'csv', n) for n in TABLES})


def load_postgres(url: str, cutoff: Date):
    # Fixed names, no SQL sent by the consumer. Only RO views.
    fields = {'supplier_costs':'effective_date', 'price_list':'effective_date',
              'orders':'date', 'customers':'signup_date', 'daily_inventory':'date'}
    tables = {}
    with connect(url) as c:
        for name in TABLES:
            sql = f'SELECT * FROM centinela.{VIEWS[name]}'
            if name in fields:
                sql += f' WHERE {legacy_column(fields[name])} <= %s'
            elif name == 'detail_orders':
                sql += ' WHERE pedido_id IN (SELECT pedido_id FROM centinela.v_pricing_pedidos WHERE fecha <= %s)'
            cur = c.execute(sql, (cutoff,) if name in fields or name == 'detail_orders' else ())
            tables[name] = pd.DataFrame(cur.fetchall(), columns=column_names(cur))
    return PricingData(cutoff, tables)


def _validities(panel, table, value, output):
    right = table[['sku', 'effective_date', value]].copy()
    right[value] = pd.to_numeric(right[value])
    if right.duplicated(['sku','effective_date']).any():
        raise InsufficientData('Vigencias duplicadas por SKU y fecha')
    return pd.merge_asof(panel.sort_values('date'), right.sort_values('effective_date'),
        left_on='date', right_on='effective_date', by='sku', direction='backward') \
        .drop(columns='effective_date').rename(columns={value:output})


def _previous_discount(lines, skus, days):
    """SKU discount (all warehouses) in the previous 28 days, without the current day.

    It is the discount the customer expects before buying: the same for days with and without sales,
    so that the price does not reveal whether there was an order. Fallback: SKU history, then global.
    """
    idx = pd.MultiIndex.from_product([skus, days], names=['sku', 'date'])
    d = lines.groupby(['sku','date'])[['gross','net_value']].sum().reindex(idx, fill_value=0).reset_index()
    g = d.groupby('sku', sort=False)
    for col in ('gross', 'net_value'):
        d[f'{col}_28'] = g[col].transform(lambda x: x.shift().rolling(28, min_periods=1).sum())
        d[f'{col}_cum'] = g[col].transform(lambda x: x.shift().cumsum())
    total = d.groupby('date')[['gross_28','net_value_28']].transform('sum')
    d['discount_28d'] = (1-d.net_value_28/d.gross_28.replace(0, np.nan)) \
        .fillna(1-d.net_value_cum/d.gross_cum.replace(0, np.nan)) \
        .fillna(1-total.net_value_28/total.gross_28.replace(0, np.nan)).clip(0, .99)
    return d[['sku','date','discount_28d']]


def daily_panel(data: PricingData):
    t = data.tables
    inventory = t['daily_inventory']
    if inventory.empty:
        raise InsufficientData('No hay historial de inventario al corte')
    if inventory.duplicated(['sku','warehouse_id','date']).any():
        raise InsufficientData('Inventario duplicado por SKU, bodega y fecha')
    skus = sorted(t['products'].sku.unique()); warehouses = sorted(inventory.warehouse_id.unique())
    days = pd.date_range(inventory.date.min(), data.cutoff)
    panel = pd.MultiIndex.from_product([skus,warehouses,days], names=['sku','warehouse_id','date']).to_frame(index=False)
    panel = panel.merge(inventory, on=['sku','warehouse_id','date'], how='left', validate='one_to_one')
    for col in ['initial_stock', 'final_stock']:
        panel[col] = pd.to_numeric(panel[col])
    panel['stock_known'] = panel[['initial_stock','final_stock']].notna().all(axis=1)
    # A day without stock (or without data) does not reveal demand: the sale was limited by inventory.
    panel['censored_stock'] = ~panel.stock_known | (panel.initial_stock <= 0) | (panel.final_stock <= 0)

    orders = t['orders'].loc[lambda x: x.status != 'Cancelado'].copy()
    orders['warehouse_id'] = orders.city.map(WAREHOUSES)
    if orders.warehouse_id.isna().any():
        raise InsufficientData('Hay ciudades sin bodega inferida; complete el mapeo antes de entrenar')
    orders = orders.merge(t['customers'][['customer_id','segment']], on='customer_id', validate='many_to_one')
    lines = t['detail_orders'].merge(orders, on='order_id', validate='many_to_one')
    for col in ('quantity','net_value','list_price','unit_cost'):
        lines[col] = pd.to_numeric(lines[col])
    if (lines.quantity <= 0).any() or (lines.net_value <= 0).any():
        raise InsufficientData('Cantidades y ventas netas deben ser positivas')
    lines['gross'] = lines.quantity*lines.list_price
    lines['cost_of_sales'] = lines.quantity*lines.unit_cost
    for i, segment in enumerate(SEGMENTS):
        lines[f'segment_{i}'] = lines.quantity.where(lines.segment == segment, 0)
    for i, channel in enumerate(CHANNELS):
        lines[f'channel_{i}'] = lines.quantity.where(lines.channel == channel, 0)
    sums = ['quantity','net_value','gross','cost_of_sales',*MIX]
    sales = lines.groupby(['sku','warehouse_id','date'])[sums].sum().reset_index()
    panel = panel.merge(sales, on=['sku','warehouse_id','date'], how='left', validate='one_to_one')
    panel[sums] = panel[sums].fillna(0)
    panel = panel.merge(t['products'][['sku','line','abc_class','supplier_id']], on='sku', validate='many_to_one')
    panel = _validities(panel, t['price_list'], 'list_price', 'current_list')
    panel = _validities(panel, t['supplier_costs'], 'unit_cost', 'current_cost')
    reference = t['price_list'].sort_values('effective_date').groupby('sku').list_price.first()
    panel['reference_list'] = panel.sku.map(pd.to_numeric(reference))
    panel = panel.merge(_previous_discount(lines, skus, days), on=['sku','date'], how='left', validate='many_to_one')
    panel = panel.sort_values(['sku','warehouse_id','date']).reset_index(drop=True)
    panel['observable_demand'] = panel.quantity.mask(panel.censored_stock)
    groups = panel.groupby(['sku','warehouse_id'], sort=False)
    for n in (7,28):
        panel[f'mean_{n}d'] = groups.observable_demand.transform(lambda x: x.shift().rolling(n,min_periods=1).mean())
    panel['previous_observable_days'] = groups.observable_demand.transform(lambda x: x.shift().rolling(28,min_periods=1).count())
    for col in ['quantity',*MIX]:
        panel[f'{col}_prev'] = groups[col].transform(lambda x: x.shift().rolling(28,min_periods=1).sum())
    for col in MIX:
        panel[f'{col}_28d'] = (panel[f'{col}_prev']/panel.quantity_prev.replace(0,np.nan)).fillna(0)
    panel['expected_price'] = panel.current_list*(1-panel.discount_28d)
    panel['index_price'] = panel.expected_price/panel.reference_list
    panel['log_reference_list'] = np.log(panel.reference_list.where(panel.reference_list > 0))
    panel['week_day'] = panel.date.dt.dayofweek
    panel['month'] = panel.date.dt.month
    panel['month_day'] = panel.date.dt.day
    panel['trend_days'] = (panel.date-pd.Timestamp('2025-01-01')).dt.days
    for col in CATEGORICAL:
        panel[col] = panel[col].fillna('without_data').astype(str)
    panel['trainable'] = (~panel.censored_stock & (panel.previous_observable_days >= 14)
        & (panel.current_list > 0) & (panel.index_price > 0)
        & panel[FEATURES].notna().all(axis=1))
    return panel


def current_price(panel, sku, cutoff):
    """Current net price of the SKU: current list with the mix of discounts of the last 28 days."""
    history = panel[(panel.sku == sku) & (panel.date <= pd.Timestamp(cutoff))]
    today = history[history.date == pd.Timestamp(cutoff)]
    if today.empty:
        raise InsufficientData(f'{sku}: sin panel al corte')
    recent = history[history.date > pd.Timestamp(cutoff)-pd.Timedelta(days=28)]
    gross = float(recent.gross.sum())
    if gross <= 0:
        raise InsufficientData(f'{sku}: sin ventas en los últimos 28 días para fijar el precio efectivo')
    factor = float(recent.net_value.sum())/gross
    if not 0 < factor <= 1:
        raise InsufficientData('Factor de descuento efectivo fuera de rango; revise precios transaccionales')
    row = today.iloc[0]
    list_price, reference, cost = (float(row.current_list), float(row.reference_list), float(row.current_cost))
    if not all(np.isfinite(v) and v > 0 for v in (list_price, reference, cost)):
        raise InsufficientData('Falta costo o precio de lista vigente')
    return {'list_price': list_price, 'reference_list': reference, 'net_factor': factor,
            'net_price': list_price*factor, 'cost': cost}


def future_context(panel, sku, cutoff, horizon, price):
    """Context frozen at the origin: it uses no future sales or stock. Returns FEATURES and date."""
    rows = []
    base = panel[(panel.sku == sku) & (panel.date <= pd.Timestamp(cutoff))]
    all_items = base[base.date > pd.Timestamp(cutoff)-pd.Timedelta(days=28)]
    discount = (1-all_items.net_value.sum()/all_items.gross.sum()) if all_items.gross.sum() else None
    for warehouse, historical in base.groupby('warehouse_id'):
        recent = historical[historical.date > pd.Timestamp(cutoff)-pd.Timedelta(days=28)]
        observable = recent[~recent.censored_stock]
        if len(observable) < 14:
            raise InsufficientData(f'{sku}/{warehouse}: menos de 14 días con stock observable en 28 días')
        last = historical.iloc[-1]
        if last.date.date() != cutoff or not last.stock_known:
            raise InsufficientData(f'{sku}/{warehouse}: falta inventario al corte')
        if not last.current_list > 0 or not last.reference_list > 0:
            raise InsufficientData('Precio de lista vigente no disponible')
        row = {c:last[c] for c in CATEGORICAL}
        row['mean_28d'] = float(observable.quantity.mean())
        seven = observable[observable.date > pd.Timestamp(cutoff)-pd.Timedelta(days=7)]
        row['mean_7d'] = float(seven.quantity.mean()) if len(seven) else row['mean_28d']
        row['discount_28d'] = float(discount) if discount is not None else float(last.discount_28d)
        for col in MIX:
            row[f'{col}_28d'] = float(recent[col].sum()/recent.quantity.sum()) if recent.quantity.sum() else 0
        row['log_reference_list'] = float(np.log(last.reference_list))
        row['index_price'] = price/float(last.reference_list)
        for f in pd.date_range(pd.Timestamp(cutoff)+pd.Timedelta(days=1), periods=horizon):
            rows.append({**row,'week_day':f.dayofweek,'month':f.month,'month_day':f.day,
                         'trend_days':(f-pd.Timestamp('2025-01-01')).days,'date':f})
    if not rows:
        raise InsufficientData(f'SKU sin historial: {sku}')
    return pd.DataFrame(rows)[FEATURES+['date']]
