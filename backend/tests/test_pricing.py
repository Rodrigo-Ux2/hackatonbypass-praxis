"""Pricing: historical profit, global curve, censoring, temporal causality and limits."""
from datetime import date as Date
import json
import shutil

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from contracts.pricing import PricingRequest
from pricing.data import InsufficientData, PricingData, future_context, daily_panel
from pricing.model import DemandModel, train
from pricing.optimizer import simulate

CUTOFF = Date(2026,9,30)


@pytest.fixture
def data():
    dates = pd.date_range(end=CUTOFF,periods=140)
    ps,ls,stock = [],[],[]
    for sku in ('S1','S2'):
        for i,date in enumerate(dates):
            ident = f'{sku}-{i}'
            ps.append(dict(order_id=ident,date=date,customer_id='C1',city='Bogotá',
                status='Facturado',salesperson_id='V1',channel='Televenta'))
            ls.append(dict(order_id=ident,line_n=1,sku=sku,quantity=10,net_value=1000,
                list_price=100,unit_price=100,unit_cost=50,discount_pct=0))
            stock.append(dict(sku=sku,warehouse_id='BOD-BOG',date=date,
                initial_stock=10000,final_stock=9990,inputs=0,outflows=10))
    tables = {'orders':pd.DataFrame(ps),'detail_orders':pd.DataFrame(ls),
        'daily_inventory':pd.DataFrame(stock),
        'products':pd.DataFrame([dict(sku=s,line='Hogar',abc_class='A',supplier_id='PR1') for s in ('S1','S2')]),
        'customers':pd.DataFrame([dict(customer_id='C1',segment='Mayoristas',signup_date='2025-01-01')]),
        'price_list':pd.DataFrame([dict(sku=s,effective_date='2025-01-01',list_price=100) for s in ('S1','S2')]),
        'supplier_costs':pd.DataFrame([dict(sku=s,supplier_id='PR1',effective_date='2025-01-01',unit_cost=50) for s in ('S1','S2')]),
        'ref_line_min_margin':pd.DataFrame([dict(line='Hogar',min_margin_pct=25)])}
    return PricingData(CUTOFF,tables)


class ControlledCurve:
    """Test counterfactual: it allows verifying the economics without trusting an ML fit.

    Observed range of the price index: 0.9 to 1.1 (prices 90 to 110 with reference list 100).
    """
    def __init__(self,elasticity=0):
        self.elasticity = elasticity
        self.metadata = {'trained_until':str(CUTOFF),'model_id':'prueba-global',
            'evaluation':{'model':{'wape':.1},'baseline_mean_28d':{'wape':.2}},
            'support_by_sku':{'S1':{'index_price_p05':.9,'index_price_p95':1.1,'list_levels':1,
                'price_variation_pct':5,'days_with_sale':100,'horizon_error_pct':5}}}

    def predict(self, features):
        return 10*features.index_price.to_numpy()**(-self.elasticity)


def request(**kw):
    return PricingRequest(**{'sku':'S1','new_cost':60,'cutoff_date':CUTOFF,**kw})


def remove_sales(data, days):
    ids = data.tables['orders'].loc[lambda p:p.date.isin(days),'order_id']
    data.tables['detail_orders'] = data.tables['detail_orders'].loc[lambda d:~d.order_id.isin(ids)]


def test_viable_maximizes_gain_and_reads_margin_from_the_catalog(data):
    r = simulate(data,daily_panel(data),ControlledCurve(),request(reference_elasticity=0))
    assert r.status == 'VIABLE' and r.recommended_price == 130 and r.increase_percentage == pytest.approx(30)
    assert r.current_gain == 14000 and r.estimated_gain == 19600
    assert r.current_demand == 280 and r.estimated_demand == 280
    assert r.previous_cost == 50 and r.margin_drop_pp == 10 and r.margin_deterioration
    assert r.margin_min_price == 80
    # Smallest increase that keeps margin and profit: (110-60)*280 = 14000.
    assert r.viable_min_price == 110 and r.min_increase_viable_pct == pytest.approx(10)
    assert r.confidence.level == 'low' and any('extrapolada' in m for m in r.confidence.reasons)
    data.tables['ref_line_min_margin']['min_margin_pct'] = 60
    r = simulate(data,daily_panel(data),ControlledCurve(),request())
    assert r.status == 'INVIABLE' and r.margin_min_price == 150 and r.recommended_price is None
    assert 'margen' in r.reason and r.viable_min_price is None
    assert any('bajo el mínimo de la línea Hogar' in a for a in r.warnings)


def test_operational_reference_does_not_lower_documentary_margin(data):
    data.tables['ref_line_min_margin']['min_margin_pct'] = 10
    result = simulate(data, daily_panel(data), ControlledCurve(), request())
    assert result.min_margin_pct == 25
    assert result.margin_min_price == 80
    assert any('se aplica el mayor: 25%' in a for a in result.warnings)


def test_pricing_consumes_documentary_rule(data, monkeypatch):
    monkeypatch.setattr('pricing.optimizer.documentary_margin', lambda line, cutoff: 40)
    result = simulate(data, daily_panel(data), ControlledCurve(), request())
    assert result.min_margin_pct == 40 and result.margin_min_price == 100


def test_infeasible_due_to_demand_drop_does_not_recommend_the_least_bad(data):
    r = simulate(data,daily_panel(data),ControlledCurve(elasticity=5),request())
    assert r.status == 'INVIABLE' and r.recommended_price is None
    assert r.estimated_gain < r.current_gain
    assert 'caída estimada de demanda' in r.reason
    assert all(b.estimated_demand <= a.estimated_demand for a,b in zip(r.scenarios,r.scenarios[1:]))


def test_reference_elasticity_governs_outside_the_support(data):
    # With cost 65, at the observed maximum (110) the profit is 45*280 < 14000: only raising further saves it.
    p = daily_panel(data)
    flat = simulate(data,p,ControlledCurve(),request(new_cost=65,reference_elasticity=0))
    elastic = simulate(data,p,ControlledCurve(),request(new_cost=65,reference_elasticity=6))
    assert flat.status == 'VIABLE' and elastic.status == 'INVIABLE'
    assert 'caída estimada de demanda' in elastic.reason
    # Within the observed range (up to 110) the model rules; above it, the elasticity used.
    curve = elastic.curve
    assert curve.model_elasticity == 0 and curve.data_weight == pytest.approx(5/30)
    assert curve.used_elasticity == pytest.approx(6*(1-5/30))
    within = [e for e in elastic.scenarios if not e.extrapolated]
    outside = [e for e in elastic.scenarios if e.extrapolated]
    assert within and all(e.estimated_demand == 280 for e in within)
    assert outside[-1].estimated_demand == pytest.approx(280*(130/110)**-curve.used_elasticity)
    assert all(e.model_demand == 280 for e in outside)


def test_stockout_is_not_read_as_demand_drop(data):
    days = pd.date_range(end=CUTOFF-pd.Timedelta(days=3),periods=5)
    inv = data.tables['daily_inventory']
    inv.loc[(inv.sku=='S1') & inv.date.isin(days),['initial_stock','final_stock']] = 0
    remove_sales(data,days)
    p = daily_panel(data)
    assert not p[(p.sku=='S1') & p.date.isin(days)].trainable.any()
    r = simulate(data,p,ControlledCurve(),request(reference_elasticity=0))
    assert r.sold_units_28d == 230 and r.current_demand == 280
    assert r.censored_days_stock == 5 and any('quiebre' in a for a in r.warnings)


def test_stock_at_cutoff_warns_but_does_not_decide(data):
    inv = data.tables['daily_inventory']
    inv.loc[(inv.sku=='S1') & (inv.date==pd.Timestamp(CUTOFF)),['initial_stock','final_stock']] = 0
    p = daily_panel(data)
    today = p[(p.sku=='S1') & (p.date==pd.Timestamp(CUTOFF))].iloc[0]
    assert today.censored_stock and not today.trainable
    r = simulate(data,p,ControlledCurve(),request(reference_elasticity=0))
    assert r.status == 'VIABLE' and r.estimated_demand == 280
    assert r.stock_current == 0 and r.coverage_days == 0
    assert any('abastecimiento' in a for a in r.warnings)


def test_days_without_sale_with_stock_are_observed_zeros(data):
    remove_sales(data,[pd.Timestamp(CUTOFF)])
    p = daily_panel(data)
    today = p[p.date==pd.Timestamp(CUTOFF)]
    assert today.trainable.all() and (today.quantity==0).all()
    assert (today.mean_28d==10).all()


def test_price_does_not_reveal_whether_there_was_a_sale(data):
    data.tables['detail_orders']['net_value'] = 900
    base = daily_panel(data)
    remove_sales(data,[pd.Timestamp(CUTOFF)])
    without_sale = daily_panel(data)
    cutoff = lambda p: p.loc[p.date==pd.Timestamp(CUTOFF),'index_price'].to_numpy()
    np.testing.assert_allclose(cutoff(base),.9)
    np.testing.assert_allclose(cutoff(without_sale),cutoff(base))


def test_future_does_not_change_panel_fingerprint_or_context(data):
    tables = {k:v.copy() for k,v in data.tables.items()}
    for name,field in [('orders','date'),('daily_inventory','date'),
                         ('supplier_costs','effective_date'),('price_list','effective_date')]:
        future = tables[name].iloc[[-1]].copy()
        future[field] = pd.Timestamp(CUTOFF)+pd.Timedelta(days=1)
        if name == 'orders': future['order_id'] = 'FUT'
        tables[name] = pd.concat([tables[name],future],ignore_index=True)
    line = tables['detail_orders'].iloc[[-1]].assign(order_id='FUT',quantity=999999)
    tables['detail_orders'] = pd.concat([tables['detail_orders'],line],ignore_index=True)
    other = PricingData(CUTOFF,tables)
    assert other.fingerprint == data.fingerprint
    pd.testing.assert_frame_equal(daily_panel(data),daily_panel(other))


def test_lags_do_not_use_same_day_sales(data):
    original = daily_panel(data)
    ids = data.tables['orders'].loc[lambda p:p.date==pd.Timestamp(CUTOFF),'order_id']
    data.tables['detail_orders'].loc[lambda x:x.order_id.isin(ids),['quantity','net_value']] = [10000,1]
    modified = daily_panel(data)
    columns = ['mean_7d','mean_28d','discount_28d','index_price','segment_1_28d','channel_1_28d']
    pd.testing.assert_frame_equal(original[columns],modified[columns])


def test_effective_price_discounts_and_floor_rounded_up(data):
    data.tables['detail_orders']['net_value'] = 900
    r = simulate(data,daily_panel(data),ControlledCurve(),request(reference_elasticity=0))
    assert r.current_price == 90 and r.current_list_price == 100
    assert r.suggested_list_price >= r.recommended_price
    s = request(new_cost=60.001)
    r = simulate(data,daily_panel(data),ControlledCurve(),s)
    assert r.margin_min_price == 80.01
    assert all(e.margin_pct >= 25 for e in r.scenarios if e.meets_margin)


def test_missing_inventory_at_cutoff_is_lack_of_evidence(data):
    data.tables['daily_inventory'] = data.tables['daily_inventory'].loc[lambda x:x.date != pd.Timestamp(CUTOFF)]
    with pytest.raises(InsufficientData,match='inventario'):
        simulate(data,daily_panel(data),ControlledCurve(),request())


def test_future_model_is_rejected_and_oscillations_are_declared(data):
    model = ControlledCurve(); model.metadata['trained_until'] = '2026-10-01'
    with pytest.raises(InsufficientData,match='posteriores'):
        simulate(data,daily_panel(data),model,request())
    r = simulate(data,daily_panel(data),ControlledCurve(-1),request())
    assert r.curve.monotonicity_adjustment and r.confidence.level == 'low'
    assert all(e.estimated_demand == 280 for e in r.scenarios if not e.extrapolated)
    assert r.scenarios[-1].model_demand > r.scenarios[-1].estimated_demand


def test_global_catboost_training_and_roundtrip_without_pickle(data,tmp_path):
    ds = data.tables['detail_orders']
    ds.loc[ds.sku=='S2',['quantity','net_value']] = [20,2000]
    p = daily_panel(data)
    model = train(data,p,iterations=8,depth=3)
    goal = model.metadata
    assert goal['trained_sku'] == 2 and goal['evaluation']['evaluated_sku'] == 2
    assert goal['evaluation']['validation_start'] < goal['evaluation']['origin'] < str(CUTOFF)
    model.save(tmp_path/'2026-09-30')
    recovered = DemandModel.load(tmp_path/'2026-09-30')
    base = future_context(p,'S1',CUTOFF,7,100)
    expensive = future_context(p,'S1',CUTOFF,7,130)
    assert np.all(recovered.predict(expensive) <= recovered.predict(base)+1e-7)
    assert np.all(recovered.predict(base) >= 0)
    np.testing.assert_allclose(model.predict(base),recovered.predict(base))
    # Artifacts folder: the latest one trained up to the cutoff is used, never a later one.
    shutil.copytree(tmp_path/'2026-09-30',tmp_path/'2026-10-15')
    later = tmp_path/'2026-10-15'/'metadata.json'
    later.write_text(json.dumps({**goal,'trained_until':'2026-10-15'}),encoding='utf-8')
    assert DemandModel.for_cutoff(tmp_path,CUTOFF).metadata['trained_until'] == str(CUTOFF)
    assert DemandModel.for_cutoff(tmp_path,Date(2026,10,20)).metadata['trained_until'] == '2026-10-15'
    with pytest.raises(FileNotFoundError):
        DemandModel.for_cutoff(tmp_path,Date(2026,9,1))
    (tmp_path/'2026-09-30'/'model.cbm').write_bytes(b'alterado')
    with pytest.raises(InsufficientData,match='manifiesto'):
        DemandModel.load(tmp_path/'2026-09-30')


def test_api_records_simulation_and_rejects_cutoff_and_values(monkeypatch,data):
    from core import app as api
    from pricing import service
    result = simulate(data,daily_panel(data),ControlledCurve(),request(reference_elasticity=0))
    monkeypatch.setattr(service,'simulate_configured',lambda request:result)
    api.store.simulated_date = CUTOFF
    customer = TestClient(api.app)
    body = request().model_dump(mode='json')
    r = customer.post('/pricing/simulate',json=body)
    assert r.status_code == 200 and r.json()['status'] == 'VIABLE'
    assert r.json()['query_id'] in api.store.queries
    assert api.store.event_log[-1].type == 'simulated_pricing'
    assert not api.store.sandbox
    assert customer.post('/pricing/simulate',json={**body,'cutoff_date':'2026-09-29'}).status_code == 409
    assert customer.post('/pricing/simulate',json={**body,'new_cost':0}).status_code == 422
    assert customer.post('/pricing/simulate',json={**body,'max_increase_pct':-1}).status_code == 422
    assert customer.post('/pricing/simulate',json={**body,'reference_elasticity':7}).status_code == 422


def test_api_model_not_ready_is_503(monkeypatch):
    from core import app as api
    from pricing import service
    def missing(_): raise FileNotFoundError('model.cbm')
    monkeypatch.setattr(service,'simulate_configured',missing)
    api.store.simulated_date = CUTOFF
    assert TestClient(api.app).post('/pricing/simulate',json=request().model_dump(mode='json')).status_code == 503
