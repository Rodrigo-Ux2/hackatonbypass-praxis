"""Data at the cutoff. Final statuses and supplier attributes are not used as features."""
from dataclasses import dataclass
from pathlib import Path

from adapters.kit import kit_path, read_csv

import numpy as np
import pandas as pd

KEYS = ['sku', 'warehouse_id']
# Service assignment from the kit generator, not inferred from future sales.
CITY_WAREHOUSES = {'Bogotá': 'BOD-BOG', 'Cali': 'BOD-BOG', 'Bucaramanga': 'BOD-BOG',
    'Medellín': 'BOD-MDE', 'Barranquilla': 'BOD-MDE', 'Pereira': 'BOD-MDE', 'Cartagena': 'BOD-MDE'}


def require(table, columns, name):
    missing = set(columns) - set(table.columns)
    if missing:
        raise ValueError(f'{name}: faltan columnas {sorted(missing)}')


def dates(table, columns, optional=()):
    for c in columns:
        table[c] = pd.to_datetime(table[c].replace('', None), errors='raise').dt.normalize()
        if c not in optional and table[c].isna().any():
            raise ValueError(f'Fecha obligatoria vacía: {c}')


def quantities(table, columns):
    for c in columns:
        table[c] = pd.to_numeric(table[c], errors='raise')
        if not np.isfinite(table[c]).all() or (table[c] < 0).any():
            raise ValueError(f'{c}: se requieren cantidades finitas y no negativas')


@dataclass
class InventoryData:
    daily: pd.DataFrame
    products: pd.DataFrame
    purchase_orders: pd.DataFrame
    suppliers: pd.DataFrame
    catalog_date: pd.Timestamp
    target: str = 'orders'

    @property
    def end(self):
        return self.daily.date.max()

    def pending_items(self, cutoff):
        """Full receipt in received_date; the kit has no partial receipts."""
        cutoff = pd.Timestamp(cutoff)
        po = self.purchase_orders.loc[self.purchase_orders.po_date <= cutoff].copy()
        received = po.received_date.notna() & (po.received_date <= cutoff)
        po = po.loc[~received].copy()
        # A future received_date is never used to decide the expected arrival date.
        po['pending_quantity'] = po.quantity.astype(int)
        po['delayed'] = po.expected_date <= cutoff
        return po.loc[po.pending_quantity > 0]


def from_tables(stock, orders, detail, products, purchase_orders, suppliers, *, target='orders',
                 cutoff=None, catalog_date=None, warehouses_map=None):
    if target not in ('orders', 'outflows'):
        raise ValueError('Objetivo permitido: pedidos o salidas')
    stock, orders, detail, products, purchase_orders, suppliers = (
        t.copy() for t in (stock, orders, detail, products, purchase_orders, suppliers))
    require(stock, ['date', *KEYS, 'final_stock', 'inputs', 'outflows'], 'daily_inventory')
    require(orders, ['order_id', 'date'], 'orders')
    require(detail, ['order_id', 'sku', 'quantity', 'net_value'], 'detail_orders')
    require(products, ['sku', 'abc_class', 'supplier_id'], 'products')
    require(purchase_orders, ['po_id', *KEYS, 'supplier_id', 'po_date', 'expected_date',
                     'received_date', 'quantity'], 'purchase_orders')
    require(suppliers, ['supplier_id'], 'suppliers')
    dates(stock, ['date']); dates(orders, ['date'])
    dates(purchase_orders, ['po_date', 'expected_date', 'received_date'], ['received_date'])
    catalog_at = pd.Timestamp(catalog_date) if catalog_date else stock.date.max()
    if cutoff is not None:
        cutoff = pd.Timestamp(cutoff)
        stock = stock.loc[stock.date <= cutoff].copy()
        orders = orders.loc[orders.date <= cutoff].copy()
        purchase_orders = purchase_orders.loc[purchase_orders.po_date <= cutoff].copy()
    if stock.empty:
        raise ValueError('No hay inventario al corte solicitado')
    if stock.duplicated(['date', *KEYS]).any():
        raise ValueError('Inventario duplicado por fecha, SKU y bodega')
    for table, key, name in ((products, ['sku'], 'products'), (orders, ['order_id'], 'orders'),
                                (suppliers, ['supplier_id'], 'suppliers'),
                                (purchase_orders, ['po_id', *KEYS], 'purchase_orders')):
        if table.duplicated(key).any():
            raise ValueError(f'Claves duplicadas en {name}')
    if not products.abc_class.isin(['A', 'B', 'C']).all():
        raise ValueError('Clase ABC desconocida')
    quantities(stock, ['final_stock', 'inputs', 'outflows'])
    quantities(detail, ['quantity', 'net_value']); quantities(purchase_orders, ['quantity'])
    if (purchase_orders.quantity % 1 != 0).any():
        raise ValueError('Las órdenes deben expresarse en unidades enteras')
    if ((purchase_orders.expected_date < purchase_orders.po_date) |
        (purchase_orders.received_date.notna() & (purchase_orders.received_date < purchase_orders.po_date))).any():
        raise ValueError('Fechas de orden de compra inconsistentes')
    if not set(stock.sku) <= set(products.sku) or not set(purchase_orders.sku) <= set(products.sku):
        raise ValueError('SKU de inventario/órdenes ausente del catálogo')
    if not set(purchase_orders.supplier_id) <= set(suppliers.supplier_id):
        raise ValueError('Proveedor de orden ausente del catálogo')
    if 'warehouse_id' not in orders:
        require(orders, ['city'], 'pedidos sin bodega_id')
        orders['warehouse_id'] = orders.city.map(warehouses_map or CITY_WAREHOUSES)
    if orders.warehouse_id.isna().any():
        raise ValueError('Pedido sin bodega: configure la asignación ciudad→bodega')
    # GROSS requested demand: the final Cancelled status has no event date.
    lines = detail.merge(orders[['order_id', 'date', 'warehouse_id']], on='order_id',
                           how='inner', validate='many_to_one')
    demand = lines.groupby(['date', *KEYS], as_index=False).agg(
        orders_units=('quantity', 'sum'), sales_cop=('net_value', 'sum'))
    keys_inventory = pd.MultiIndex.from_frame(stock[['date', *KEYS]])
    keys_demand = pd.MultiIndex.from_frame(demand[['date', *KEYS]])
    if not keys_demand.isin(keys_inventory).all():
        raise ValueError('Hay demanda sin inventario diario correspondiente; no se imputan bodegas ni días')
    daily = stock.merge(demand, on=['date', *KEYS], how='left', validate='one_to_one')
    daily[['orders_units', 'sales_cop']] = daily[['orders_units', 'sales_cop']].fillna(0)
    daily = daily.sort_values([*KEYS, 'date']).reset_index(drop=True)
    groups = daily.groupby(KEYS).date
    summary = groups.agg(['min', 'max', 'count'])
    if (summary['count'] != (summary['max'] - summary['min']).dt.days + 1).any():
        raise ValueError('Faltan días de inventario: ausencia de registro no equivale a demanda cero')
    if (summary['max'] != daily.date.max()).any():
        raise ValueError('Las series de inventario no terminan en el mismo corte')
    daily['demand'] = daily.orders_units if target == 'orders' else daily.outflows
    return InventoryData(daily, products, purchase_orders, suppliers, catalog_at, target)


def load_csv(kit, **options):
    root = Path(kit)
    if (root / 'datos' / 'csv').is_dir():
        root = root / 'datos' / 'csv'
    elif (root / 'csv').is_dir():
        root = root / 'csv'
    names = ['daily_inventory', 'orders', 'detail_orders', 'products', 'purchase_orders', 'suppliers']
    tables = []
    for n in names:
        route = kit_path(root, n)
        if not route.is_file():
            raise ValueError(f'No se encuentra {route}')
        tables.append(read_csv(route, encoding='utf-8-sig', keep_default_na=False))
    return from_tables(*tables, **options)
