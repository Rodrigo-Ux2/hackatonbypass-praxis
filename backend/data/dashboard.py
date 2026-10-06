"""Dashboard calculations over invoiced sales and daily closing inventory, without AI."""
import calendar
import functools
import os
from bisect import bisect_right
from collections import defaultdict
from contextlib import contextmanager
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from adapters.db import column_names, english_cells
from adapters.kit import read_rows
from agents.queries import connect
from contracts.dashboard import DashboardOverview, DashboardPoint, DashboardSummary, InactiveProduct
from data.customers import CachedSource, Snapshot, date as as_date, decimal


@contextmanager
def read_only(url: str):
    """Enforce read-only transactions even when the configured login can write."""
    with connect(url, limit_s=60) as connection:
        with connection.transaction():
            connection.execute('SET TRANSACTION READ ONLY')
            yield connection


def _read(connection, query, parameters=()):
    cursor = connection.execute(query, parameters)
    columns = column_names(cursor)
    return [dict(zip(columns, english_cells(row))) for row in cursor.fetchall()]


def load_postgres(url: str, cutoff: date):
    """Only the original kit tables. No extra views, DDL, grants or migrations."""
    with read_only(url) as connection:
        lines = _read(connection, '''
            SELECT p.fecha, p.cliente_id, p.estado, d.sku, d.cantidad, d.valor_neto, d.costo_unitario
            FROM centinela.pedidos p
            JOIN centinela.pedidos_detalle d USING (pedido_id)
            WHERE p.fecha <= %s AND p.estado = 'Facturado' AND d.cantidad > 0
        ''', (cutoff,))
        customers = _read(connection, '''
            SELECT cliente_id, fecha_alta FROM centinela.clientes WHERE fecha_alta <= %s
        ''', (cutoff,))
        costs = _read(connection, '''
            SELECT sku, fecha_vigencia, costo_unitario
            FROM centinela.costos_proveedor WHERE fecha_vigencia <= %s
        ''', (cutoff,))
    return Snapshot(cutoff, (), lines, customers, costs=costs)


@functools.cache
def _postgres_source(url: str):
    return CachedSource(lambda cutoff: load_postgres(url, cutoff))


def configured_source():
    if os.getenv('CENTINELA_DATOS') == 'csv':
        from data.customers import configured_source as csv_source
        return csv_source()
    url = os.getenv('DATABASE_URL')
    return _postgres_source(url) if url else None


def months_before(day: date, months: int) -> date:
    year, month = divmod(day.year * 12 + day.month - 1 - months, 12)
    return date(year, month + 1, min(day.day, calendar.monthrange(year, month + 1)[1]))


def load_inventory(start: date, end: date):
    """Use the same configured source as sales, including products with no sales ever.

    Snapshot.stock only retains 30 days, so it cannot supply these historical charts.
    SQL identifiers are fixed and all dates are bound parameters.
    """
    if os.getenv('CENTINELA_DATOS') == 'csv':
        root = Path(os.environ['KIT_DIR']) / 'datos' / 'csv'
        products = list(read_rows(root, 'products'))
        stock = [r for r in read_rows(root, 'daily_inventory') if start <= as_date(r['date']) <= end]
        return products, stock
    with read_only(os.environ['DATABASE_URL']) as connection:
        return (_read(connection, 'SELECT sku, nombre, linea FROM centinela.productos'),
                _read(connection, 'SELECT fecha, sku, bodega_id, existencia_final FROM centinela.inventario_diario '
                      'WHERE fecha BETWEEN %s AND %s', (start, end)))


def bucket(day: date, granularity: str) -> date:
    if granularity == 'week':
        return day - timedelta(days=day.weekday())
    if granularity == 'month':
        return day.replace(day=1)
    if granularity == 'quarter':
        return day.replace(month=((day.month - 1) // 3) * 3 + 1, day=1)
    return day


def overview(snapshot, products, stock, start: date, end: date, inactive_months: int,
             history_start: date, cutoff: date) -> DashboardOverview:
    """Each customer is counted once per bucket; margins divide total profit by total sales.

    Missing inventory stays null, never zero or a carried-forward balance. An inactivity
    window is observable only if its full duration lies within the available history.
    """
    catalog = {p['sku']: p for p in products}
    buyers = defaultdict(set)
    sales = defaultdict(Decimal)
    profits = defaultdict(Decimal)
    sale_dates = defaultdict(set)
    loss = Decimal(0)
    for row in snapshot.lines:
        day = as_date(row['date'])
        if row['status'] != 'Facturado' or decimal(row['quantity']) <= 0 or day > end:
            continue
        sale_dates[row['sku']].add(day)
        if day < start:
            continue
        buyers[day].add(row['customer_id'])
        net = decimal(row['net_value'])
        profit = net - decimal(row['quantity']) * decimal(row['unit_cost'])
        sales[day] += net
        profits[day] += profit
        loss += max(Decimal(0), -profit)

    balances = defaultdict(lambda: defaultdict(float))
    pairs = defaultdict(set)
    for row in stock:
        day = as_date(row['date'])
        if start <= day <= end:
            key = (row['sku'], row['warehouse_id'])
            if key in pairs[day]:
                raise ValueError('Inventario duplicado por fecha, producto y bodega')
            pairs[day].add(key)
            balances[day][row['sku']] += float(row['final_stock'])
    expected_pairs = set().union(*pairs.values()) if pairs else set()
    complete_stock = {day for day in pairs if pairs[day] == expected_pairs}
    costs = {}
    for row in sorted(snapshot.costs, key=lambda r: as_date(r['effective_date'])):
        if as_date(row['effective_date']) <= end:
            costs[row['sku']] = float(row['unit_cost'])

    sorted_sales = {sku: sorted(days) for sku, days in sale_dates.items()}
    last_sale = {}
    all_buyers = set()
    daily = []
    inactive_at_end = []
    for offset in range((end - start).days + 1):
        day = start + timedelta(days=offset)
        # The latest sale as of this day, never a future sale.
        for sku, dates in sorted_sales.items():
            position = bisect_right(dates, day)
            if position:
                last_sale[sku] = dates[position - 1]
        since = months_before(day, inactive_months) + timedelta(days=1)
        inactive = [sku for sku in catalog if last_sale.get(sku, date.min) < since] if since >= history_start else None
        if day == end:
            inactive_at_end = inactive or []
        available = day in complete_stock
        all_buyers.update(buyers[day])
        daily.append(DashboardPoint(
            start=day, end=day, active_customers=len(buyers[day]), sales_cop=float(sales[day]),
            gross_profit_cop=float(profits[day]),
            margin_pct=float(100 * profits[day] / sales[day]) if sales[day] else None,
            stock_products=sum(v > 0 for v in balances[day].values()) if available else None,
            stock_units=sum(balances[day].values()) if available else None,
            inactive_products=len(inactive) if inactive is not None and catalog else None))

    series = {'day': daily}
    for granularity in ('week', 'month', 'quarter'):
        groups = defaultdict(list)
        for point in daily:
            groups[bucket(point.start, granularity)].append(point)
        series[granularity] = []
        for points in groups.values():
            # Decimal inputs are aggregated before the single conversion for display.
            net = sum((sales[p.start] for p in points), Decimal(0))
            profit = sum((profits[p.start] for p in points), Decimal(0))
            unique = set().union(*(buyers[p.start] for p in points))
            series[granularity].append(points[-1].model_copy(update={
                'start': points[0].start, 'active_customers': len(unique), 'sales_cop': float(net),
                'gross_profit_cop': float(profit), 'margin_pct': float(100 * profit / net) if net else None}))

    rows = []
    for sku in inactive_at_end:
        units = balances[end].get(sku) if end in complete_stock else None
        rows.append(InactiveProduct(sku=sku, name=catalog[sku].get('name') or sku,
            line=catalog[sku].get('line') or 'Sin línea', stock_units=units,
            stock_value_cop=units * costs[sku] if units is not None and sku in costs else None,
            last_sale=last_sale.get(sku)))
    rows.sort(key=lambda row: (-(row.stock_value_cop or 0), -(row.stock_units or 0), row.sku))
    net = sum(sales.values(), Decimal(0))
    profit = sum(profits.values(), Decimal(0))
    closing = daily[-1]
    valued = all(row.stock_value_cop is not None for row in rows)
    observable = closing.inactive_products is not None
    notes = [
        'Clientes activos y margen: ventas facturadas con unidades positivas; se excluyen cancelaciones y pedidos pendientes.',
        'Margen bruto = (venta neta − costo de las unidades vendidas) / venta neta. No incluye gastos operativos ni impuestos.',
        'Stock: saldo al cierre de cada intervalo, sumado entre bodegas; los saldos diarios no se suman en el tiempo.',
        'Sin ventas: SKU del catálogo actual sin unidades facturadas durante la ventana elegida; incluye productos sin stock. El catálogo no tiene fechas de alta históricas.',
    ]
    if any(p.inactive_products is None for p in daily):
        notes.append('Los intervalos sin historia suficiente para la ventana sin ventas se muestran sin dato.')
    if len(complete_stock) != len(daily):
        notes.append('Faltan cierres completos de inventario en parte del período; se muestran sin dato.')
    if not catalog:
        notes.append('No hay catálogo de productos disponible para identificar los SKU sin ventas.')
    return DashboardOverview(cutoff_date=cutoff, start=start, end=end, history_start=history_start,
        inactive_months=inactive_months, inactive_since=months_before(end, inactive_months) + timedelta(days=1),
        summary=DashboardSummary(total_customers=len(snapshot.customers), active_customers=len(all_buyers),
            sales_cop=float(net), gross_profit_cop=float(profit), margin_pct=float(100 * profit / net) if net else None,
            stock_products=closing.stock_products, stock_units=closing.stock_units,
            inactive_products=closing.inactive_products,
            inactive_stock_products=sum((r.stock_units or 0) > 0 for r in rows) if observable and end in complete_stock else None,
            inactive_stock_value_cop=sum(r.stock_value_cop for r in rows) if observable and valued and end in complete_stock else None,
            below_cost_loss_cop=float(loss)), series=series, inactive_products=rows, notes=notes)
