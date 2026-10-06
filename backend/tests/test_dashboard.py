from contextlib import contextmanager
from datetime import date
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from core import app as application
from data import dashboard


def test_postgres_queries_use_only_original_kit_tables_and_read_only_transactions(monkeypatch):
    """Execute the adapter against an isolated, in-memory schema with no custom views."""
    import duckdb

    with duckdb.connect(':memory:') as database:
        database.execute('''
            CREATE SCHEMA centinela;
            CREATE TABLE centinela.clientes (cliente_id VARCHAR, fecha_alta DATE);
            CREATE TABLE centinela.productos (sku VARCHAR, nombre VARCHAR, linea VARCHAR);
            CREATE TABLE centinela.pedidos (pedido_id VARCHAR, fecha DATE, cliente_id VARCHAR, estado VARCHAR);
            CREATE TABLE centinela.pedidos_detalle (pedido_id VARCHAR, sku VARCHAR, cantidad INT,
                valor_neto DECIMAL(16,2), costo_unitario DECIMAL(14,2));
            CREATE TABLE centinela.costos_proveedor (sku VARCHAR, fecha_vigencia DATE, costo_unitario DECIMAL(14,2));
            CREATE TABLE centinela.inventario_diario (fecha DATE, sku VARCHAR, bodega_id VARCHAR, existencia_final INT);
            INSERT INTO centinela.clientes VALUES ('C1', '2025-10-01'), ('FUTURE', '2026-10-01');
            INSERT INTO centinela.productos VALUES ('SOLD', 'Producto vendido', 'Hogar'), ('NEVER', 'Sin ventas', 'Hogar');
            INSERT INTO centinela.pedidos VALUES ('P1', '2026-09-30', 'C1', 'Facturado'),
                ('P2', '2026-09-30', 'C1', 'Cancelado'), ('P3', '2026-10-01', 'FUTURE', 'Facturado');
            INSERT INTO centinela.pedidos_detalle VALUES ('P1', 'SOLD', 2, 100, 30),
                ('P2', 'NEVER', 10, 500, 30), ('P3', 'NEVER', 10, 500, 30);
            INSERT INTO centinela.costos_proveedor VALUES ('SOLD', '2025-10-01', 30),
                ('NEVER', '2025-10-01', 20), ('NEVER', '2026-10-01', 99);
            INSERT INTO centinela.inventario_diario VALUES ('2026-09-29', 'NEVER', 'W1', 90),
                ('2026-09-30', 'SOLD', 'W1', 2), ('2026-09-30', 'NEVER', 'W1', 3),
                ('2026-10-01', 'NEVER', 'W1', 90);
        ''')
        calls = []

        class Connection:
            protected = False

            @contextmanager
            def transaction(self):
                self.protected = False
                yield

            def execute(self, query, parameters=()):
                calls.append(query.strip())
                if query == 'SET TRANSACTION READ ONLY':
                    self.protected = True
                    return
                assert self.protected, 'A SELECT was sent before enforcing read-only mode'
                assert query.strip().startswith('SELECT')
                cursor = database.execute(query.replace('%s', '?'), parameters)
                return SimpleNamespace(description=[SimpleNamespace(name=c[0]) for c in cursor.description],
                                       fetchall=cursor.fetchall)

        @contextmanager
        def connection(url, limit_s):
            yield Connection()

        monkeypatch.setattr(dashboard, 'connect', connection)
        monkeypatch.setenv('DATABASE_URL', 'memory-test')
        monkeypatch.delenv('CENTINELA_DATOS', raising=False)
        cutoff = date(2026, 9, 30)
        snapshot = dashboard.load_postgres('memory-test', cutoff)
        products, stock = dashboard.load_inventory(cutoff, cutoff)
        result = dashboard.overview(snapshot, products, stock, cutoff, cutoff, 3, date(2025, 10, 1), cutoff)
        assert result.summary.total_customers == 1
        assert result.summary.active_customers == 1
        assert result.summary.sales_cop == 100
        assert result.summary.margin_pct == 40
        assert result.summary.stock_units == 5
        assert result.summary.inactive_stock_value_cop == 60  # excludes the future cost
        assert result.inactive_products[0].name == 'Sin ventas'
        assert result.inactive_products[0].last_sale is None
        assert calls.count('SET TRANSACTION READ ONLY') == 2


def sale(day, sku='SOLD', customer='C1', net=100, cost=70, quantity=1, status='Facturado'):
    return dict(date=day, sku=sku, customer_id=customer, net_value=net, unit_cost=cost,
                quantity=quantity, status=status)


def calculate(lines=(), stock=(), products=None, start=date(2026, 7, 1), end=date(2026, 9, 30), months=3):
    catalog = products or [{'sku': sku, 'name': sku, 'line': 'Hogar'} for sku in ('SOLD', 'NEVER', 'OLD')]
    snapshot = SimpleNamespace(lines=lines, customers={'C1': {}, 'C2': {}},
        costs=[dict(sku=p['sku'], effective_date='2025-10-01', unit_cost=10) for p in catalog])
    return dashboard.overview(snapshot, catalog, stock, start, end, months, date(2025, 10, 1), date(2026, 9, 30))


def stock_row(day, sku, units, warehouse='W1'):
    return dict(date=day, sku=sku, final_stock=units, warehouse_id=warehouse)


def test_unique_customers_and_weighted_margin_use_only_invoiced_positive_units():
    result = calculate([
        sale('2026-07-01', net=100, cost=0), sale('2026-07-02', net=900, cost=900),
        sale('2026-08-01', customer='C2', net=100, cost=130),
        sale('2026-08-02', customer='C3', net=9999, status='Cancelado'),
        sale('2026-08-03', customer='C4', net=9999, status='Pendiente de despacho'),
        sale('2026-08-04', customer='C5', net=9999, quantity=0),
        sale('2026-10-01', customer='FUTURE', net=9999),
    ])
    assert result.summary.active_customers == 2
    assert result.summary.sales_cop == 1100
    assert result.summary.gross_profit_cop == 70
    assert result.summary.margin_pct == pytest.approx(100 * 70 / 1100)
    assert result.summary.below_cost_loss_cop == 30
    july, august, september = result.series['month']
    assert july.active_customers == 1 and july.margin_pct == 10  # not the mean of 100% and 0%
    assert august.margin_pct == -30
    assert september.active_customers == 0 and september.margin_pct is None
    assert result.series['quarter'][0].active_customers == 2


def test_stock_is_closing_balance_and_products_are_distinct_across_warehouses():
    result = calculate(stock=[stock_row(day, 'NEVER', units, warehouse) for day, units in
        [('2026-07-30', 100), ('2026-07-31', 5), ('2026-09-30', 3)] for warehouse in ('W1', 'W2')])
    assert result.series['month'][0].stock_units == 10
    assert result.series['month'][1].stock_units is None  # no invented August close
    assert result.summary.stock_products == 1
    assert result.summary.stock_units == 6
    assert result.series['quarter'][0].stock_units == 6


def test_never_sold_and_last_sale_boundary_and_cancelled_sales():
    result = calculate([
        sale('2026-07-01'), sale('2026-06-30', 'OLD'),
        sale('2026-09-30', 'NEVER', status='Cancelado'),
        sale('2026-10-01', 'OLD'),
    ], stock=[stock_row('2026-09-30', sku, units) for sku, units in [('SOLD', 0), ('NEVER', 4), ('OLD', 0)]])
    assert result.inactive_since == date(2026, 7, 1)
    assert result.summary.inactive_products == 2
    assert result.summary.inactive_stock_products == 1
    assert result.summary.inactive_stock_value_cop == 40
    assert result.inactive_products[0].sku == 'NEVER'
    assert result.inactive_products[0].last_sale is None
    assert result.inactive_products[1].last_sale == date(2026, 6, 30)


def test_rolling_inactivity_has_no_future_leakage_and_requires_full_history():
    result = calculate([sale('2026-09-01', 'NEVER')])
    assert result.series['month'][0].inactive_products == 3
    assert result.series['month'][-1].inactive_products == 2
    early = calculate(start=date(2025, 10, 1), end=date(2025, 11, 30))
    assert early.summary.inactive_products is None
    assert not early.inactive_products
    assert all(point.inactive_products is None for point in early.series['day'])


def test_partial_calendar_intervals_and_month_end_clamping():
    result = calculate(start=date(2026, 7, 30), end=date(2026, 8, 2))
    assert [(p.start, p.end) for p in result.series['month']] == [
        (date(2026, 7, 30), date(2026, 7, 31)), (date(2026, 8, 1), date(2026, 8, 2))]
    assert len(result.series['week']) == 1  # Thursday to Sunday of the same calendar week
    assert dashboard.months_before(date(2026, 3, 31), 1) == date(2026, 2, 28)
    assert dashboard.months_before(date(2024, 3, 31), 1) == date(2024, 2, 29)


def test_missing_warehouse_is_not_treated_as_zero_and_duplicate_is_rejected():
    rows = [stock_row('2026-09-29', 'NEVER', 5, w) for w in ('W1', 'W2')]
    rows.append(stock_row('2026-09-30', 'NEVER', 5))
    assert calculate(stock=rows).summary.stock_units is None
    with pytest.raises(ValueError, match='duplicado'):
        calculate(stock=rows + [rows[-1]])


def test_dashboard_api_contract_and_date_validation(monkeypatch):
    seen = []
    snapshot = SimpleNamespace(lines=[sale('2026-07-01')], customers={'C1': {}}, costs=[], cache={})
    monkeypatch.setattr(dashboard, 'configured_source', lambda: lambda cutoff: seen.append(cutoff) or snapshot)
    monkeypatch.setattr(dashboard, 'load_inventory', lambda start, end: ([{'sku': 'SOLD'}], []))
    client = TestClient(application.app)
    response = client.get('/dashboard')
    assert response.status_code == 200
    body = response.json()
    assert body['start'] == '2026-07-01' and body['end'] == '2026-09-30'
    assert set(body['series']) == {'day', 'week', 'month', 'quarter'}
    assert body['summary']['active_customers'] == 1
    for params in ({'end': '2026-10-01'}, {'start': '2025-09-30'},
                   {'start': '2026-09-30', 'end': '2026-09-01'}, {'inactive_months': 0},
                   {'inactive_months': 13}, {'start': 'bad-date'}):
        assert client.get('/dashboard', params=params).status_code == 422
    assert seen == [date(2026, 9, 30)]  # rejected ranges never read the source
    response = client.get('/dashboard?end=2026-08-31')
    assert response.status_code == 200 and seen[-1] == date(2026, 8, 31)
    monkeypatch.setattr(dashboard, 'configured_source', lambda: None)
    assert client.get('/dashboard').status_code == 503
