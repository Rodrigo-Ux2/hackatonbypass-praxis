"""Deterministic purchases after forecasting. It does not evaluate suppliers or issue orders."""
import math

import pandas as pd

from contracts.inventory import InventoryMonth, InventoryPlan, WarehouseSkuPlan, OrderReadjustment
from inventory.features import at_cutoff
from knowledge.catalog import coverages


def readjust(order, quantity, reason):
    current = int(order.pending_quantity)
    difference = quantity - current
    action = 'keep' if difference == 0 else 'cancel' if quantity == 0 else 'increase' if difference > 0 else 'reduce'
    return OrderReadjustment(po_id=order.po_id, sku=order.sku, warehouse_id=order.warehouse_id,
        supplier_id=order.supplier_id, expected_date=order.expected_date.date(),
        action=action, current_quantity=current, recommended_quantity=quantity,
        difference_units=difference, reason=reason)


def build_plan(data, forecast, metadata, cutoff, *, additional_days=None):
    """additional_days: later extension per (SKU, warehouse); never modifies features/model.

    The POs with the nearest arrival are kept first; the surplus is trimmed from the
    last ones. An extra need increases the last PO of the period, or proposes a new one.
    recommended_quantity_to_buy is the increment, NOT the total of the PO after readjustments.
    """
    cutoff = pd.Timestamp(cutoff)
    coverage = coverages(cutoff.date())
    additional_days = additional_days or {}
    if any(not isinstance(v, int) or not 0 <= v <= 365 for v in additional_days.values()):
        raise ValueError('Días adicionales de seguridad inválidos')
    if forecast.empty or not forecast.origin.eq(cutoff).all():
        raise ValueError('El pronóstico no corresponde al corte de planificación')
    if not forecast.forecast_demand.map(lambda x: math.isfinite(x) and x >= 0).all():
        raise ValueError('Demanda pronosticada inválida')
    if forecast.duplicated(['sku', 'warehouse_id', 'start']).any():
        raise ValueError('Periodo duplicado en pronóstico')
    current_items = data.daily.loc[data.daily.date == cutoff].set_index(['sku', 'warehouse_id'])
    if current_items.empty:
        raise ValueError('Se requiere inventario exacto al corte; no se arrastra una foto obsoleta')
    pending_items = data.pending_items(cutoff)
    catalog = data.products.set_index('sku')
    # For replay prior to the final snapshot, ABC is reconstructed, also in the policy.
    historical_abc = at_cutoff(data.daily, cutoff).set_index(['sku', 'warehouse_id']).historical_abc_class
    results = []
    for (sku, warehouse), group in forecast.groupby(['sku', 'warehouse_id'], sort=True):
        group = group.sort_values('start')
        if (sku, warehouse) not in current_items.index:
            raise ValueError(f'Sin inventario actual para {sku}/{warehouse}')
        current = float(current_items.loc[(sku, warehouse), 'final_stock'])
        class_code = str(catalog.loc[sku, 'abc_class']) if cutoff >= data.catalog_date else historical_abc.loc[(sku, warehouse)]
        abc_source = 'current_catalog' if cutoff >= data.catalog_date else 'sales_90d_at_cutoff'
        po = pending_items.loc[(pending_items.sku == sku) & (pending_items.warehouse_id == warehouse)]
        balance = current
        months = []
        for row in group.itertuples():
            input, end = row.start, row.end
            month = po.loc[po.expected_date.between(input, end)].sort_values(['expected_date', 'po_id'])
            days = (end - input).days + 1
            demand = float(row.forecast_demand)
            demand_units = math.ceil(demand)
            security_days = coverage[class_code] + additional_days.get((sku, warehouse), 0)
            security = math.ceil(demand / days * security_days)
            pending = int(month.pending_quantity.sum())
            # Requested formula, kept untruncated to explain excesses.
            net = demand + security - balance - pending
            total_need = max(0, math.ceil(demand_units + security - balance))
            additional = max(0, total_need - pending)
            remaining = total_need
            adjustments = []
            purchase_orders = list(month.itertuples())
            for i, order in enumerate(purchase_orders):
                assigned = min(int(order.pending_quantity), remaining)
                if i == len(purchase_orders) - 1:
                    assigned = remaining  # If missing, this PO is increased; another one is not created for the same increment.
                remaining -= assigned
                adjustments.append(readjust(order, assigned,
                    f'Necesidad del periodo: {total_need} unidades; asignación por fecha esperada y oc_id.'))
            new = remaining if not purchase_orders else 0
            warnings = []
            if (po.delayed).any():
                warnings.append('Órdenes vencidas excluidas de suministro disponible: confirmar llegada antes de comprar duplicado.')
            first_arrival = month.expected_date.min() if not month.empty else end
            if demand and balance < demand / days * (first_arrival - input).days:
                warnings.append('Posible quiebre antes de la primera llegada: adelantar/confirmar entrega. El balance mensual no asegura disponibilidad diaria.')
            if new:
                warnings.append('La nueva orden requiere acordar una fecha de entrega dentro del periodo.')
            final = max(0., balance + total_need - demand_units)
            months.append(InventoryMonth(month=input.strftime('%Y-%m'), start=input.date(), end=end.date(),
                partial_period=input.day != 1, forecast_demand=round(demand, 6),
                planned_demand_units=demand_units, method=row.method,
                current_inventory=current, projected_initial_inventory=balance,
                pending_orders=pending, days_stock_security=security_days,
                stock_security=security, net_need_units=net,
                recommended_quantity_to_buy=additional, new_order_quantity=new,
                total_quantity_to_receive_recommended=total_need,
                projected_final_inventory=final, orders_readjustments=adjustments, warnings=warnings))
            balance = final  # Inventory is consumed and carried over; the initial snapshot is not reused each month.
        outside = po.loc[(po.expected_date <= cutoff) | (po.expected_date > group.end.max())]
        results.append(WarehouseSkuPlan(sku=sku, warehouse_id=warehouse, abc_class=class_code, abc_class_source=abc_source,
            current_inventory=current, total_pending_orders=int(po.pending_quantity.sum()),
            delayed_orders_units=int(po.loc[po.delayed, 'pending_quantity'].sum()), months=months,
            orders_outside_plan=[readjust(o, int(o.pending_quantity),
                'Confirmar llegada: orden vencida; no se descuenta del suministro.' if o.delayed
                else 'Entrega posterior al horizonte: conservar hasta ampliar el plan.') for o in outside.itertuples()]))
    suppliers_ids = set(po.supplier_id for po in pending_items.itertuples()) | set(data.products.supplier_id)
    context = data.suppliers.loc[data.suppliers.supplier_id.isin(suppliers_ids)].to_dict('records')
    validation = metadata.get('validation', {})
    notices = [
        'Las recomendaciones requieren aprobación; no modifican órdenes de compra.',
        'El inventario futuro supone aplicar los reajustes y recibir el suministro recomendado en su periodo.',
        'No se modelan lotes mínimos, capacidad, caducidad ni restricciones contractuales de cancelación.',
        'El riesgo de proveedores lo evalúa JEV en cada caso de quiebre (/inventario/riesgo y Bandeja); no participa del forecasting.',
        'Las órdenes de compra registradas se reciben completas; sin eventos de recepción parcial no se reconstruyen saldos parciales.',
        *metadata.get('limitations', [])]
    if validation and not validation.get('exceeds_baseline_mae'):
        notices.append('LightGBM no supera el baseline de 30 días en MAE: revisar validación antes de operar compras.')
    return InventoryPlan(cutoff_date=cutoff.date(), demand_target=data.target,
        trained_model_until=metadata['trained_until'], requested_months=int(forecast.horizon.max()),
        coverage_policy=coverage, applied_suppliers_evaluation=bool(additional_days),
        suppliers_context=context, model_validation={k: v for k, v in validation.items()
            if k in ('global', 'baseline_30d', 'by_horizon', 'exceeds_baseline_mae')},
        warnings=notices, results=results)
