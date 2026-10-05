"""Temporal leakage validation, physical balance and recommendations per PO."""
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from inventory.data import InventoryData, from_tables
from inventory.features import FEATURES, at_cutoff, dataset, origin_rows, periods
from inventory.model import DemandModel, train, metrics
from inventory.planning import build_plan
from core.app import app


@pytest.fixture
def data():
    dates = pd.date_range('2026-01-01', '2026-12-31')
    daily = pd.DataFrame([{'date': d, 'sku': sku, 'warehouse_id': 'B1', 'final_stock': 20,
        'inputs': 3, 'outflows': 2 + d.day % 3, 'demand': 2 + d.day % 3,
        'sales_cop': (2 + d.day % 3) * 10, 'orders_units': 2 + d.day % 3}
        for sku in ['S1', 'S2'] for d in dates])
    products = pd.DataFrame([{'sku': s, 'abc_class': a, 'supplier_id': 'PR1'}
                             for s, a in [('S1', 'A'), ('S2', 'B')]])
    po = pd.DataFrame(columns=['po_id', 'sku', 'warehouse_id', 'supplier_id', 'po_date',
                              'expected_date', 'received_date', 'quantity'])
    for c in ['po_date', 'expected_date', 'received_date']:
        po[c] = pd.to_datetime(po[c])
    return InventoryData(daily, products, po, pd.DataFrame([{'supplier_id': 'PR1'}]), dates[-1])


def add_po(data, ident, quantity, arrival, received=None, created='2026-12-20'):
    new = pd.DataFrame([{'po_id': ident, 'sku': 'S1', 'warehouse_id': 'B1', 'supplier_id': 'PR1',
        'po_date': pd.Timestamp(created), 'expected_date': pd.Timestamp(arrival),
        'received_date': pd.Timestamp(received) if received else pd.NaT, 'quantity': quantity}])
    data.purchase_orders = new if data.purchase_orders.empty else pd.concat([data.purchase_orders, new], ignore_index=True)


def forecast(data, demand=310, months=1):
    f = origin_rows(data.daily, '2026-12-31', months)
    f = f.loc[f.sku == 'S1'].copy()
    f['forecast_demand'] = demand
    f['method'] = 'lightgbm'
    return f


def plan(data, demand=310, months=1):
    return build_plan(data, forecast(data, demand, months),
                      {'trained_until': '2026-12-31'}, '2026-12-31').results[0]


def test_features_immutable_against_future_changes(data):
    cutoff = pd.Timestamp('2026-06-30')
    before = at_cutoff(data.daily, cutoff)
    data.daily.loc[data.daily.date > cutoff, ['demand', 'sales_cop', 'final_stock', 'inputs']] = 999999
    pd.testing.assert_frame_equal(before, at_cutoff(data.daily, cutoff))
    assert not any('supplier' in c or 'order' in c or 'risk' in c for c in FEATURES)


def test_windows_include_only_days_up_to_cutoff(data):
    data.daily['demand'] = 1
    row = at_cutoff(data.daily, '2026-06-30').iloc[0]
    for n in (7, 14, 30, 60, 90):
        assert row[f'demand_{n}d'] == n
    assert row.origin_inventory == 20


def test_partial_periods_and_leap_year():
    assert periods('2024-01-31', 1)[0][2] == pd.Timestamp('2024-02-29')
    p = periods('2026-01-15', 2)
    assert p[0][1:] == (pd.Timestamp('2026-01-16'), pd.Timestamp('2026-01-31'))
    assert p[1][1:] == (pd.Timestamp('2026-02-01'), pd.Timestamp('2026-02-28'))


def test_complete_and_later_labels(data):
    rows = dataset(data.daily, 3)
    assert (rows.start > rows.origin).all()
    assert rows.end.max() <= data.end
    assert (rows.end >= rows.start).all()


@pytest.mark.parametrize('class_code,days', [('A', 10), ('B', 7), ('C', 5)])
def test_safety_stock_and_purchase_without_po(data, class_code, days):
    data.products.loc[data.products.sku == 'S1', 'abc_class'] = class_code
    month = plan(data).months[0]
    assert month.stock_security == days * 10
    assert month.recommended_quantity_to_buy == 310 + days * 10 - 20
    assert month.new_order_quantity == month.recommended_quantity_to_buy
    assert month.projected_final_inventory == month.stock_security


@pytest.mark.parametrize('quantity,action,difference', [
    (390, 'keep', 0), (300, 'increase', 90), (450, 'reduce', -60)])
def test_exact_readjustments_without_duplicate_purchase(data, quantity, action, difference):
    add_po(data, 'OC1', quantity, '2027-01-10')
    month = plan(data).months[0]
    adjustment = month.orders_readjustments[0]
    assert (adjustment.action, adjustment.difference_units, adjustment.recommended_quantity) == (action, difference, 390)
    assert month.new_order_quantity == 0
    assert month.recommended_quantity_to_buy == max(0, difference)


def test_reduce_and_cancel_last_pos(data):
    add_po(data, 'OC1', 400, '2027-01-05')
    add_po(data, 'OC2', 100, '2027-01-10')
    adjustments = plan(data).months[0].orders_readjustments
    assert [(a.action, a.difference_units) for a in adjustments] == [('reduce', -10), ('cancel', -100)]


def test_zero_demand_does_not_buy_and_cancels(data):
    add_po(data, 'OC1', 100, '2027-01-10')
    month = plan(data, demand=0).months[0]
    assert month.recommended_quantity_to_buy == month.stock_security == 0
    assert month.orders_readjustments[0].action == 'cancel'
    assert month.projected_final_inventory == 20


def test_future_delayed_received_and_not_yet_created_po(data):
    add_po(data, 'OC-FUTURA', 700, '2027-04-01')
    add_po(data, 'OC-TARDE', 200, '2026-12-30', received='2027-01-07')
    add_po(data, 'OC-RECIBIDA', 100, '2026-12-30', received='2026-12-31')
    add_po(data, 'OC-NO-EXISTE', 100, '2027-01-20', created='2027-01-01')
    result = plan(data)
    assert result.total_pending_orders == 900
    assert result.months[0].pending_orders == 0
    assert result.months[0].recommended_quantity_to_buy == 390
    assert result.delayed_orders_units == 200
    assert {a.po_id for a in result.orders_outside_plan} == {'OC-FUTURA', 'OC-TARDE'}


def test_balance_between_months_does_not_reuse_stock_or_po(data):
    add_po(data, 'OC1', 100, '2027-02-05')
    result = plan(data, months=3)
    assert result.months[0].pending_orders == 0
    assert result.months[1].pending_orders == 100
    assert result.months[2].pending_orders == 0
    for previous, next_item in zip(result.months, result.months[1:]):
        assert next_item.projected_initial_inventory == previous.projected_final_inventory
    for month in result.months:
        assert month.projected_initial_inventory + month.total_quantity_to_receive_recommended - month.planned_demand_units == month.projected_final_inventory
        assert month.total_quantity_to_receive_recommended == month.new_order_quantity + sum(a.recommended_quantity for a in month.orders_readjustments)


def test_suppliers_do_not_modify_forecast_and_adjustment_is_later(data):
    f = forecast(data)
    original = f.copy(deep=True)
    data.suppliers['risk_jev'] = 1.0
    metadata = {'trained_until': '2026-12-31'}
    base = build_plan(data, f, metadata, '2026-12-31')
    adjusted = build_plan(data, f, metadata, '2026-12-31', additional_days={('S1', 'B1'): 2})
    assert adjusted.results[0].months[0].stock_security - base.results[0].months[0].stock_security == 20
    pd.testing.assert_frame_equal(f, original)


def test_zero_demand_metrics():
    assert metrics([0, 0], [0, 0])['wape_pct'] is None
    assert metrics([0, 0], [0, 0])['smape_pct'] == 0
    assert metrics([10, 20], [15, 15])['mae'] == 5


def test_temporal_training_artifact_and_api(data, tmp_path, monkeypatch):
    model, evaluation = train(data, months=2, folds=2, iterations=10)
    for cutoff in model.metadata['validation']['cutoffs']:
        assert cutoff['last_label_train'] <= cutoff['origin'] < cutoff['first_day_test']
    assert (evaluation.end > evaluation.origin).all()
    model.save(tmp_path)
    loaded = DemandModel.load(tmp_path)
    a = model.forecast(data, '2026-12-31', 2)
    b = loaded.forecast(data, '2026-12-31', 2)
    np.testing.assert_allclose(a.forecast_demand, b.forecast_demand)
    with pytest.raises(ValueError, match='posteriores al corte'):
        loaded.forecast(data, '2026-06-30', 2)
    with pytest.raises(ValueError, match='Horizonte'):
        loaded.forecast(data, '2026-12-31', 3)
    monkeypatch.setenv('INVENTARIO_MODELO_DIR', str(tmp_path))
    monkeypatch.setenv('INVENTARIO_KIT_DIR', 'test')
    monkeypatch.setattr('inventory.service.load_csv', lambda *a, **kw: data)
    customer = TestClient(app)
    response = customer.get('/inventory/plan?cutoff=2026-12-31&months=2&sku=S1&warehouse_id=B1')
    assert response.status_code == 200, response.text
    assert len(response.json()['results']) == 1
    assert customer.get('/inventory/model').status_code == 200
    assert customer.get('/inventory/plan?cutoff=2026-06-30&months=2').status_code == 422
    assert customer.get('/inventory/plan?cutoff=2026-12-31&sku=NO&months=2').status_code == 404


def test_api_without_artifact_invents_no_predictions(tmp_path, monkeypatch):
    monkeypatch.setenv('INVENTARIO_MODELO_DIR', str(tmp_path))
    response = TestClient(app).get('/inventory/plan?cutoff=2026-12-31')
    assert response.status_code == 503


def test_plan_does_not_apply_policies_before_their_validity(data):
    with pytest.raises(ValueError, match='cobertura ABC.*vigente'):
        build_plan(data, forecast(data), {'trained_until': '2025-12-31'}, '2025-12-31')


def test_plan_consumes_catalog_coverage(data, monkeypatch):
    monkeypatch.setattr('inventory.planning.coverages', lambda cutoff: {'A': 12, 'B': 8, 'C': 6})
    result = build_plan(data, forecast(data), {'trained_until': '2026-12-31'}, '2026-12-31')
    assert result.coverage_policy == {'A': 12, 'B': 8, 'C': 6}
    assert result.results[0].months[0].stock_security == 120


def tables(data):
    orders = pd.DataFrame([{'order_id': 'P1', 'date': '2026-01-01', 'warehouse_id': 'B1', 'status': 'Cancelado'}])
    detail = pd.DataFrame([{'order_id': 'P1', 'sku': 'S1', 'quantity': 5, 'net_value': 50}])
    return [data.daily.drop(columns=['demand', 'sales_cop', 'orders_units']), orders,
            detail, data.products, data.purchase_orders, data.suppliers]


def test_loader_ignores_final_status_and_final_abc_in_features(data):
    ts = tables(data)
    a = from_tables(*ts)
    assert a.daily.orders_units.sum() == 5
    ts[1]['status'] = 'Facturado'
    ts[3]['abc_class'] = 'C'
    b = from_tables(*ts)
    pd.testing.assert_frame_equal(at_cutoff(a.daily, '2026-06-30'), at_cutoff(b.daily, '2026-06-30'))


def test_loader_rejects_gaps_duplicates_and_unknown_warehouse(data):
    ts = tables(data)
    ts[0] = ts[0].drop(index=10)
    with pytest.raises(ValueError, match='Faltan días'):
        from_tables(*ts)
    ts = tables(data)
    ts[0] = pd.concat([ts[0], ts[0].head(1)])
    with pytest.raises(ValueError, match='duplicado'):
        from_tables(*ts)
    ts = tables(data)
    ts[1] = ts[1].drop(columns=['warehouse_id']).assign(city='Desconocida')
    with pytest.raises(ValueError, match='sin bodega'):
        from_tables(*ts)
