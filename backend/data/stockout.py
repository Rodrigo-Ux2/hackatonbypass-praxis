"""Replenishment control (OPE-POL-007 §2 coverage and §3 suppliers) and replenishment options, without LLM.

Official coverage: stock ÷ 30-day average outflows per SKU and warehouse, against the minimum of its class
(A 10, B 7, C 5 days; critical with fewer than 5 and orders pending dispatch). An order that did not arrive on its
expected date is delayed. The real danger is measured by projecting the stock with the LightGBM model's demand
(if one is trained up to the cutoff) against the next reliable arrival: an overdue order does not count as
supply. For each replenishment option, arrival, supplier history, cost and margin effect are computed.
The probability of success and the danger judgment come from JEV in the graph, with this evidence.
"""
import math
from datetime import date as Date, timedelta

import pandas as pd

from knowledge.catalog import coverages, min_margin, policies_for
from data import margin as m
from data.customers import evidence
from inventory.data import CITY_WAREHOUSES

VERSION = 'control-abastecimiento-1'
HORIZON = 30          # days ahead in which the stockout is measured
DEMAND_DAYS = 30       # official coverage average
CRITICAL = 5             # days: critical if there are also orders pending dispatch
SERIES_DAYS = 30


def rules(cutoff: Date) -> dict | None:
    """Minimum coverage per class and excerpts of OPE-POL-007 in force; None before their validity."""
    if not policies_for('inventory', cutoff):
        return None
    chunks = [f for f in policies_for('inventory', cutoff) if f.code == 'OPE-POL-007']
    critical = [f.metadata['lowest_coverage_days'] for f in chunks if 'lowest_coverage_days' in f.metadata]
    return {'coverage': coverages(cutoff), 'critical_days': critical[0] if critical else CRITICAL,
            'ids': sorted(f.id for f in chunks)}


def episode(sku: str, warehouse: str, since: Date) -> str:
    return f'stockout:{sku}:{warehouse}:{since}'


def parts(episode_: str) -> tuple[str, str, Date]:
    _, sku, warehouse, since = episode_.split(':')
    return sku, warehouse, Date.fromisoformat(since)


# ---------------------------------------------------------------- inputs at the cutoff

def _cutoff(data) -> pd.Timestamp:
    return data.daily.date.max()


def _snapshot(data) -> pd.DataFrame:
    """Stock at the cutoff and 30-day average outflows (definition of v_cobertura_inventario)."""
    cutoff = _cutoff(data)
    d = data.daily
    today = d.loc[d.date == cutoff, ['sku', 'warehouse_id', 'final_stock']].set_index(['sku', 'warehouse_id'])
    last = d.loc[(d.date > cutoff-timedelta(days=DEMAND_DAYS)) & (d.date <= cutoff)]
    today['demand_30d'] = last.groupby(['sku', 'warehouse_id']).outflows.mean()
    catalog = data.products.set_index('sku')
    today = today.reset_index()
    for col in ('abc_class', 'supplier_id', 'line'):
        today[col] = today.sku.map(catalog[col]) if col in catalog else None
    today['coverage_days'] = (today.final_stock/today.demand_30d).where(today.demand_30d > 0)
    return today


def _dispatch_pending(snapshot) -> dict[tuple[str, str], int]:
    """Units of orders in Pending dispatch status at the cutoff (final status of the kit)."""
    result: dict[tuple[str, str], int] = {}
    for r in snapshot.lines:
        if r.get('status') == 'Pendiente de despacho':
            key = (r['sku'], CITY_WAREHOUSES.get(r.get('city')))
            result[key] = result.get(key, 0)+int(float(r['quantity']))
    return result


def supplier_history(data, supplier: str, sku: str | None = None) -> dict:
    """Delivery compliance at the cutoff: orders whose expected date has passed and how many arrived on time."""
    cutoff = _cutoff(data)
    po = data.purchase_orders.loc[(data.purchase_orders.supplier_id == supplier) & (data.purchase_orders.expected_date <= cutoff)]
    received = po.received_date.notna() & (po.received_date <= cutoff)
    on_time = received & (po.received_date <= po.expected_date)
    open = po.loc[~received]
    return {'overdue_orders_at_cutoff': len(po), 'delivered_on_time': int(on_time.sum()),
            'compliance_pct': round(100*float(on_time.mean()), 1) if len(po) else None,
            'open_delayed_orders': len(open),
            'sku_supplied_has': bool(sku and (data.purchase_orders.loc[(data.purchase_orders.supplier_id == supplier)
                                                                   & (data.purchase_orders.po_date <= cutoff)].sku == sku).any())}


def _plan_ml(data, model, keys: list[tuple[str, str]]) -> tuple[dict, str | None]:
    """Daily demand and recommended purchase of the first period of the LightGBM plan, per SKU and warehouse."""
    if model is None or not keys:
        return {}, None
    from inventory.planning import build_plan
    cutoff = _cutoff(data)
    forecast = model.forecast(data, cutoff, 1)
    index = pd.MultiIndex.from_frame(forecast[['sku', 'warehouse_id']])
    forecast = forecast.loc[index.isin(keys)]
    if forecast.empty:
        return {}, None
    plan = build_plan(data, forecast, model.metadata, cutoff)
    result = {}
    for r in plan.results:
        month = r.months[0]
        days = (month.end-month.start).days+1
        result[(r.sku, r.warehouse_id)] = {
            'daily_demand': month.forecast_demand/days, 'period_demand': round(month.forecast_demand, 1),
            'start_period': month.start, 'end_period': month.end, 'stock_security': month.stock_security,
            'recommended_quantity_to_buy': month.recommended_quantity_to_buy,
            'total_quantity_to_receive': month.total_quantity_to_receive_recommended, 'method': month.method}
    return result, model.metadata.get('trained_until')


# ---------------------------------------------------------------- daily control

def replenishment_control(snapshot, data, model=None) -> dict | None:
    """Abnormal SKU-warehouse rows at the cutoff, with their projection and status; None before the policy."""
    cutoff = _cutoff(data).date()
    r = rules(cutoff)
    if r is None:
        return None
    snap = _snapshot(data)
    snap['min_value'] = snap.abc_class.map(r['coverage'])
    pending_items = data.pending_items(pd.Timestamp(cutoff))
    overdue = pending_items.loc[pending_items.delayed]
    overdue_keys = set(zip(overdue.sku, overdue.warehouse_id))
    dispatch = _dispatch_pending(snapshot)
    candidates = snap.loc[(snap.coverage_days < snap.min_value)
                          | [(s, b) in overdue_keys for s, b in zip(snap.sku, snap.warehouse_id)]]
    ml, trained = _plan_ml(data, model, list(zip(candidates.sku, candidates.warehouse_id)))
    rows = []
    for f in candidates.itertuples():
        key = (f.sku, f.warehouse_id)
        po = pending_items.loc[(pending_items.sku == f.sku) & (pending_items.warehouse_id == f.warehouse_id)]
        own_overdue = po.loc[po.delayed].sort_values('expected_date')
        future = po.loc[~po.delayed].sort_values('expected_date')
        plan = ml.get(key)
        demand = plan['daily_demand'] if plan else float(f.demand_30d or 0)
        stock = float(f.final_stock)
        days = stock/demand if demand > 0 else None
        stockout = cutoff+timedelta(days=math.floor(days)) if days is not None else None
        arrival = future.expected_date.iloc[0].date() if len(future) else None
        horizon = cutoff+timedelta(days=HORIZON)
        without_stock = _days_without_stock(stockout, None, arrival, horizon)
        pnet = m.pace(snapshot, f.sku, cutoff)['net_price_cop']
        cost = m.current_cost(snapshot, f.sku, cutoff)
        units = without_stock*demand
        dispatch_pending = dispatch.get(key, 0)
        coverage = None if pd.isna(f.coverage_days) else round(float(f.coverage_days), 1)
        critical = coverage is not None and coverage < r['critical_days'] and dispatch_pending > 0
        danger = stockout is not None and stockout <= horizon and (arrival is None or stockout < arrival)
        if critical:
            status = 'critical'
        elif danger and (len(own_overdue) or (coverage is not None and coverage < f.min_value)):
            status = 'in_danger'
        elif len(own_overdue):
            status = 'delayed_po'
        else:
            status = 'below_min'
        rows.append({
            'sku': f.sku, 'warehouse_id': f.warehouse_id, 'line': f.line, 'abc_class': f.abc_class,
            'supplier_id': f.supplier_id, 'stock': stock, 'demand_30d': round(float(f.demand_30d or 0), 2),
            'coverage_days': coverage, 'min_coverage_days': int(f.min_value),
            'dispatch_pending_units': dispatch_pending,
            'projected_daily_demand': round(demand, 2),
            'demand_method': 'lightgbm' if plan else 'avg_outflows_30d',
            'days_until_stockout': round(days, 1) if days is not None else None, 'estimated_stockout_date': stockout,
            'overdue_pos': len(own_overdue),
            'overdue_po': own_overdue.po_id.iloc[0] if len(own_overdue) else None,
            'supplier_overdue_po': own_overdue.supplier_id.iloc[0] if len(own_overdue) else None,
            'expected_date_overdue_po': own_overdue.expected_date.iloc[0].date() if len(own_overdue) else None,
            'overdue_po_units': int(own_overdue.pending_quantity.sum()),
            'next_arrival': arrival, 'next_arrival_units': int(future.pending_quantity.iloc[0]) if len(future) else 0,
            'days_without_stock_without_action': without_stock,
            'net_price_cop': pnet, 'current_cost_cop': cost,
            'sales_in_risk_cop': round(units*pnet) if pnet else 0,
            'margin_in_risk_cop': round(units*(pnet-cost)) if pnet and cost else 0,
            'ml_recommended_quantity': plan['recommended_quantity_to_buy'] if plan else None,
            'ml_total_quantity': plan['total_quantity_to_receive'] if plan else None,
            'status': status})
    order = {'critical': 0, 'in_danger': 1, 'delayed_po': 2, 'below_min': 3}
    rows.sort(key=lambda x: (order[x['status']], -x['sales_in_risk_cop']))
    return {'cutoff_date': cutoff, 'policy': r['ids'], 'coverages': r['coverage'], 'horizon_days': HORIZON,
            'trained_model_until': trained, 'rows': rows}


def _days_without_stock(stockout: Date | None, option_arrival: Date | None, current_arrival: Date | None, horizon: Date) -> int:
    """Days without stock within the horizon between the stockout and the first useful arrival."""
    if stockout is None or stockout > horizon:
        return 0
    end = min(d for d in (option_arrival, current_arrival, horizon) if d is not None)
    return max(0, (end-stockout).days)


# ---------------------------------------------------------------- replenishment options

def line_suppliers(snapshot, data, row: dict) -> list[dict]:
    """Current and alternate suppliers of the same line, with lead time, compliance and estimated cost.

    The kit has no quotes from alternate suppliers: the cost is estimated with the cost/list ratio of their
    other products of the line applied to this SKU's list. It is a declared assumption.
    """
    cutoff = _cutoff(data).date()
    products = data.products
    suppliers = data.suppliers.set_index('supplier_id')
    list_price = m.current_list(snapshot, row['sku'], cutoff)
    candidates = sorted(set(products.loc[products.line == row['line'], 'supplier_id']))
    rows = []
    for supplier in candidates:
        current = supplier == row['supplier_id']
        if current:
            cost, base = row['current_cost_cop'], 'costo vigente del SKU'
            range = (cost, cost)
        else:
            reasons = []
            for sku in products.loc[(products.line == row['line']) & (products.supplier_id == supplier), 'sku']:
                c, l = m.current_cost(snapshot, sku, cutoff), m.current_list(snapshot, sku, cutoff)
                if c and l:
                    reasons.append(c/l)
            if not reasons or not list_price:
                continue
            reasons = pd.Series(reasons)
            cost = round(float(reasons.median())*list_price)
            range = (round(float(reasons.quantile(.25))*list_price), round(float(reasons.quantile(.75))*list_price))
            base = f'relación costo/lista de {len(reasons)} SKU del proveedor en la línea (mediana; rango intercuartil)'
        h = supplier_history(data, supplier, row['sku'])
        lead = int(suppliers.loc[supplier, 'lead_time_days'])
        rows.append({'supplier_id': supplier, 'current_is': current, 'country': suppliers.loc[supplier].get('country'),
                      'lead_time_days': lead, 'estimated_arrival': cutoff+timedelta(days=lead),
                      **h, 'unit_cost_cop': cost, 'min_cost_cop': range[0], 'max_cost_cop': range[1], 'cost_base': base,
                      'cost_difference_pct': round(100*(cost/row['current_cost_cop']-1), 1) if row['current_cost_cop'] else None})
    return rows


def options(snapshot, data, row: dict, suppliers: list[dict]) -> list[dict]:
    """Expedite the current supplier, change supplier or cover the gap with an alternate, with its risk-benefit."""
    cutoff = _cutoff(data).date()
    d = row['projected_daily_demand']
    if d <= 0 or not row['net_price_cop'] or not row['current_cost_cop']:
        return []
    current = next((p for p in suppliers if p['current_is']), None)
    alternate = [p for p in suppliers if not p['current_is']]
    min_value = min_margin(row['line'], cutoff)
    pnet, cost = row['net_price_cop'], row['current_cost_cop']
    stockout = row['estimated_stockout_date']
    horizon = cutoff+timedelta(days=HORIZON)
    current_lead = current['lead_time_days'] if current else 0
    # Bridge: what is sold while the current supplier could deliver a new order, plus the minimum coverage.
    bridge = math.ceil(d*(current_lead+row['min_coverage_days']))
    # Full change: replace the overdue order or buy what the LightGBM plan asks for the period.
    plan = max(row['overdue_po_units'], row['ml_total_quantity'] or 0, bridge)

    def option(type, p, quantity, description):
        without_stock = _days_without_stock(stockout, p['estimated_arrival'], row['next_arrival'], horizon)
        protected_items = (row['days_without_stock_without_action']-without_stock)*d
        difference = quantity*(p['unit_cost_cop']-cost)
        worst = quantity*(p['max_cost_cop']-cost)
        margin_pct = round(100*(1-p['unit_cost_cop']/pnet), 1)
        protected = round(protected_items*(pnet-cost))
        return {'option': type, 'supplier_id': p['supplier_id'], 'description': description, 'quantity': int(quantity),
                'estimated_arrival': p['estimated_arrival'],
                'arrives_before_stockout': stockout is None or p['estimated_arrival'] <= stockout,
                'days_without_stock_with_option': without_stock, 'days_without_stock_without_action': row['days_without_stock_without_action'],
                'protected_units': round(protected_items, 1), 'protected_sales_cop': round(protected_items*pnet),
                'protected_margin_cop': protected, 'unit_cost_cop': p['unit_cost_cop'],
                'total_cost_difference_cop': round(difference), 'case_worst_cost_difference_cop': round(worst),
                'unit_margin_pct': margin_pct, 'current_unit_margin_pct': round(100*(1-cost/pnet), 1),
                'min_margin_pct': min_value, 'meets_min_margin': margin_pct >= min_value,
                'net_benefit_cop': round(protected-difference), 'case_worst_net_benefit_cop': round(protected-worst),
                'compliance_pct': p['compliance_pct'],
                'open_delayed_orders': p['open_delayed_orders'],
                'sku_supplied_has': p['sku_supplied_has'], 'lead_time_days': p['lead_time_days'],
                'cost_base': p['cost_base']}

    result = []
    if current:
        result.append(option('expedite_current_supplier', current, bridge,
                                f"Pedir a {current['supplier_id']} una entrega urgente de {bridge} unidades y confirmar la orden vencida"))
    if alternate:
        # Best alternate: the one that avoids the most days without stock and, among them, the one with the best net benefit with the full purchase.
        evaluated = [(option('change_supplier', p, plan, ''), p) for p in alternate]
        _, best = max(evaluated, key=lambda x: (x[0]['arrives_before_stockout'], -x[0]['days_without_stock_with_option'],
                                                 x[0]['net_benefit_cop'], (x[1]['compliance_pct'] or 0)))
        result.append(option('change_supplier', best, plan,
                                f"Comprar {plan} unidades a {best['supplier_id']} en reemplazo del abastecimiento de {row['supplier_id']}"))
        result.append(option('alternate_supplier_bridge', best, bridge,
                                f"Cubrir el hueco con {bridge} unidades de {best['supplier_id']} y mantener la orden de {row['supplier_id']}"))
    return result


def salvageable(row: dict, options_: list[dict]) -> str:
    if not options_ or row['days_without_stock_without_action'] == 0:
        return 'without_projected_stockout'
    if any(o['arrives_before_stockout'] for o in options_):
        return 'salvageable'
    if any(o['days_without_stock_with_option'] < row['days_without_stock_without_action'] for o in options_):
        return 'salvageable_partially'
    return 'not_salvageable'


# ---------------------------------------------------------------- recorded evidence

def sku_evidence(snapshot, data, model, sku: str, warehouse: str, control: dict | None = None) -> list:
    control = control or replenishment_control(snapshot, data, model)
    if control is None:
        raise ValueError('OPE-POL-007 no estaba vigente al corte')
    row = next((f for f in control['rows'] if f['sku'] == sku and f['warehouse_id'] == warehouse), None)
    if row is None:
        raise ValueError(f'{sku} en {warehouse} ya no está bajo el mínimo ni tiene órdenes vencidas al corte')
    cutoff = control['cutoff_date']
    suppliers = line_suppliers(snapshot, data, row)
    options_ = options(snapshot, data, row, suppliers)
    parameters = {'sku': sku, 'warehouse_id': warehouse, 'data_version': snapshot.version, 'formula_version': VERSION,
                  'trained_model_until': str(control['trained_model_until'])}
    summary = {**row, 'salvageable': salvageable(row, options_), 'horizon_days': HORIZON,
               'trained_model_until': control['trained_model_until']}
    t = data.purchase_orders
    purchase_orders = t.loc[(t.sku == sku) & (t.warehouse_id == warehouse) & (t.po_date <= pd.Timestamp(cutoff))].sort_values('po_date').tail(8)
    po_rows = [{'po_id': o.po_id, 'supplier_id': o.supplier_id, 'po_date': o.po_date.date(),
                 'expected_date': o.expected_date.date(), 'quantity': int(o.quantity),
                 'received_at_cutoff': bool(pd.notna(o.received_date) and o.received_date <= pd.Timestamp(cutoff)),
                 'overdue_days': max(0, (pd.Timestamp(cutoff)-o.expected_date).days)
                     if not (pd.notna(o.received_date) and o.received_date <= pd.Timestamp(cutoff)) else 0}
                for o in purchase_orders.itertuples()]
    d = data.daily
    series = d.loc[(d.sku == sku) & (d.warehouse_id == warehouse) & (d.date > pd.Timestamp(cutoff)-timedelta(days=SERIES_DAYS))]
    series_rows = [{'date': x.date.date(), 'final_stock': float(x.final_stock), 'outflows': float(x.outflows),
                    'inputs': float(x.inputs)} for x in series.itertuples()]
    return [evidence('sku_replenishment', cutoff, [summary], parameters),
            evidence('series_stock_sku', cutoff, series_rows, parameters),
            evidence('sku_purchase_orders', cutoff, po_rows, parameters),
            evidence('alternate_suppliers', cutoff, suppliers, parameters),
            evidence('replenishment_options', cutoff, options_, parameters)]
