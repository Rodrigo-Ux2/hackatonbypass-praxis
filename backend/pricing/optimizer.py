"""Maximizes the expected profit with price bounded by minimum margin and maximum increase."""
from datetime import date as Date
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
import math

import numpy as np
import pandas as pd

from contracts.pricing import (PricingConfidence, DemandCurve, PriceScenario, PricingResult,
    PricingRequest)
from pricing.data import InsufficientData, future_context, current_price
from knowledge.catalog import InvalidPolicy, min_margin as documentary_margin

# Observed price amplitude with which the model's elasticity weighs fully.
RELIABLE_WIDTH_PCT = 30.0


def _cents(value, rounding=ROUND_CEILING):
    return float(Decimal(str(value)).quantize(Decimal('.01'),rounding=rounding))


def _curve(model, base, prices, reference, since):
    """Total demand by price (ascending). From the current price, lower envelope per row:
    demand never rises with the price."""
    union = pd.concat([base.assign(index_price=p/reference) for p in prices], ignore_index=True)
    gross = np.asarray(model.predict(union),dtype=float).reshape(len(prices),len(base))
    if not np.isfinite(gross).all() or np.any(gross < 0):
        raise InsufficientData('Predicciones de demanda inválidas')
    i = next(k for k,p in enumerate(prices) if p >= since)
    adjusted = gross.copy()
    adjusted[i:] = np.minimum.accumulate(gross[i:],axis=0)
    return gross.sum(axis=1), adjusted.sum(axis=1), bool(np.any(gross-adjusted > 1e-7))


def simulate(data, panel, model, request: PricingRequest):
    cutoff = request.cutoff_date; sku = request.sku; horizon = request.horizon_days
    if data.cutoff != cutoff:
        raise InsufficientData('El corte de datos no coincide con la solicitud')
    if Date.fromisoformat(model.metadata['trained_until']) > cutoff:
        raise InsufficientData('El modelo fue entrenado con datos posteriores al corte solicitado')
    if sku not in model.metadata['support_by_sku']:
        raise InsufficientData('SKU sin soporte en el modelo global entrenado')
    product = data.tables['products'].loc[lambda x: x.sku == sku]
    if len(product) != 1:
        raise InsufficientData('SKU desconocido o duplicado en catálogo')
    line = product.iloc[0].line
    policies = data.tables['ref_line_min_margin'].loc[lambda x: x.line == line]
    if len(policies) != 1:
        raise InsufficientData('Falta un margen mínimo único para la línea')
    min_margin = float(policies.iloc[0].min_margin_pct)
    if not 0 <= min_margin < 100:
        raise InsufficientData('Margen mínimo fuera del rango válido')
    try:
        min_document = documentary_margin(str(line), cutoff)
    except InvalidPolicy as exc:
        raise InsufficientData(str(exc)) from exc
    reference_margin = min_margin
    # A more demanding operational reference is kept; it never lowers the documentary floor.
    min_margin = max(reference_margin, min_document)
    history = panel[panel.sku == sku]
    if history.empty or history.date.min() > pd.Timestamp(cutoff)-pd.Timedelta(days=27):
        raise InsufficientData('Faltan 28 días completos para comparar ganancia histórica')
    recent = history[history.date > pd.Timestamp(cutoff)-pd.Timedelta(days=28)]
    today = history[history.date == pd.Timestamp(cutoff)]
    if today.empty or not today.stock_known.all():
        raise InsufficientData('Falta inventario por bodega al corte')
    effective = current_price(panel,sku,cutoff)
    previous_cost = effective['cost']; list_price = effective['list_price']; reference = effective['reference_list']
    current = _cents(effective['net_price'])
    new = request.new_cost
    floor = _cents(Decimal(str(new))/(1-Decimal(str(min_margin))/100))
    ceiling = _cents(current*(1+request.max_increase_pct/100),ROUND_FLOOR)
    grid = {_cents(p) for p in np.linspace(current,ceiling,request.points_grid)}
    if current <= floor <= ceiling:
        grid.add(floor)
    grid = sorted(p for p in grid if current <= p <= ceiling)
    base = future_context(panel,sku,cutoff,horizon,current)

    # Curve: CatBoost within the observed price range; outside, explicit elasticity.
    support = model.metadata['support_by_sku'][sku]
    low = support['index_price_p05']*reference; high = support['index_price_p95']*reference
    prices = sorted(set(grid) | {low, high})
    gross, adjusted, adjustment = _curve(model,base,prices,reference,current)
    model_by_price = dict(zip(prices,gross)); curve = dict(zip(prices,adjusted))
    jump = math.log(high/low) if low > 0 else 0
    model_elasticity = (max(0.,min(6.,-math.log(curve[high]/curve[low])/jump))
        if jump > .005 and curve[high] > 0 and curve[low] > 0 else None)
    weight = 0. if model_elasticity is None else min(1.,support['price_variation_pct']/RELIABLE_WIDTH_PCT)
    elasticity = weight*(model_elasticity or 0)+(1-weight)*request.reference_elasticity

    def demand(price):
        return curve[price] if price <= high else curve[high]*(price/high)**-elasticity

    # Current demand at the pace of the days with stock: a stockout is not read as a demand drop.
    current_demand = float(base.groupby('warehouse_id').mean_28d.first().sum()*horizon)
    historical_gain = (current-previous_cost)*current_demand
    scenarios = []
    for price in grid:
        q = demand(price); gain = (price-new)*q
        scenarios.append(PriceScenario(price=price,margin_pct=100*(1-new/price),
            model_demand=float(model_by_price[price]),estimated_demand=float(q),expected_gain=float(gain),
            meets_margin=price+1e-9 >= floor,keeps_gain=gain+1e-8 >= historical_gain,
            extrapolated=not low-1e-9 <= price <= high+1e-9))
    q_current = scenarios[0].estimated_demand
    eligible = [e for e in scenarios if e.meets_margin]
    best = max(eligible,key=lambda e:(e.expected_gain,-e.price),default=None)
    viable = best is not None and best.keeps_gain
    min_value = next((e for e in eligible if e.keeps_gain), None)
    drop = 100*(best.estimated_demand/q_current-1) if best and q_current > 0 else None
    if viable:
        reason = ('El precio recomendado cumple el margen mínimo de la línea y su ganancia esperada '
                  'iguala o supera la ganancia histórica.')
    elif best is None:
        reason = (f'El precio mínimo que exige el margen de la línea ({floor:.2f}) supera el aumento '
                  f'máximo permitido ({ceiling:.2f}).')
    elif max((e.price-new)*q_current for e in eligible)+1e-8 >= historical_gain:
        reason = ('Subir el precio compensaría el nuevo costo si la demanda se mantuviera, pero la caída '
                  f'estimada de demanda ({drop:.1f}% en el precio de mayor ganancia) impide recuperar la '
                  'ganancia histórica dentro del aumento máximo.')
    else:
        reason = ('Aun sin caída de demanda, ningún precio dentro del aumento máximo recupera la ganancia '
                  'histórica con el nuevo costo.')

    warnings = []
    if reference_margin != min_document:
        warnings.append(f'El margen de referencia ({reference_margin:g}%) difiere de OPE-POL-007 '
                            f'({min_document:g}%); se aplica el mayor: {min_margin:g}%.')
    new_margin = 100*(1-new/current)
    if new_margin < min_margin:
        warnings.append(f'Con el nuevo costo y el precio actual el margen queda en {new_margin:.1f}%, '
                            f'bajo el mínimo de la línea {line} ({min_margin:g}%).')
    # Contrast: the same curve anchored to recent demand instead of the forecast level.
    anchored = max(((e.price-new)*current_demand*e.estimated_demand/q_current for e in eligible
                   if q_current > 0), default=None)
    level_sensitive = anchored is not None and (anchored+1e-8 >= historical_gain) != viable
    if level_sensitive:
        warnings.append(f'El estado depende del nivel pronosticado: con la demanda reciente sería '
                            f'{"VIABLE" if not viable else "INVIABLE"}.')
    stock = float(today.final_stock.clip(lower=0).sum())
    daily = (best.estimated_demand if best else q_current)/horizon
    coverage = stock/daily if daily > 0 else None
    if coverage is not None and coverage < horizon:
        warnings.append(f'El stock actual ({stock:.0f} u) cubre {coverage:.0f} de {horizon} días de demanda '
                            'estimada; sin reposición la venta quedaría limitada. Es abastecimiento, no cambia el estado.')
    censored = int(recent.censored_stock.sum())
    if censored:
        warnings.append(f'{censored} días-bodega con quiebre o sin inventario en los últimos 28 días '
                            'se excluyeron de la demanda actual en lugar de leerse como demanda baja.')

    # Confidence: the main limiting factor is how much the SKU's price has varied.
    evaluated = best.price if best else current
    score = .25+.6*weight
    reasons = [f'El precio esperado del SKU varió {support["price_variation_pct"]:.1f}% (p05 a p95); '
               f'{100*(1-weight):.0f}% de la elasticidad usada es la de referencia, no un dato observado.',
               'Relación observacional: la confianza no valida una elasticidad causal.']
    if evaluated > high+1e-9:
        score = min(score,.5)
        reasons.append(f'El precio evaluado está {100*(evaluated/high-1):.1f}% sobre el máximo observado; '
                       'ahí la demanda es extrapolada.')
    if adjustment:
        score = min(score,.4); reasons.append('Se corrigieron oscilaciones del modelo con una envolvente decreciente.')
    if support['days_with_sale'] < 30:
        score = min(score,.3); reasons.append('Pocos días con venta para este SKU.')
    if censored/len(recent) > .1:
        score = min(score,.4); reasons.append('Más del 10% del historial reciente está censurado por stock.')
    met = model.metadata['evaluation']
    wape = met['model']['wape']; wape_base = met['baseline_mean_28d']['wape']
    if wape is None or wape > .35 or (wape_base is not None and wape > wape_base):
        score = min(score,.4)
        reasons.append('En la validación a 28 días el modelo tuvo error alto o no mejoró a la media reciente.')
    error_sku = support.get('horizon_error_pct')
    if error_sku is None or error_sku > 40:
        score = min(score,.35)
        reasons.append('El pronóstico a 28 días de este SKU falló por más de 40% en validación o no pudo medirse.')
    if current_demand > 0 and abs(q_current/current_demand-1) > .3:
        score = min(score,.4)
        reasons.append(f'A precio actual el modelo espera {100*(q_current/current_demand-1):+.0f}% frente a la demanda '
                       'reciente (estacionalidad o sesgo).')
    if level_sensitive:
        score = min(score,.35); reasons.append('El estado cambia si la demanda se ancla a la reciente.')
    if (cutoff-Date.fromisoformat(model.metadata['trained_until'])).days > 30:
        score = min(score,.3); reasons.append('Modelo con más de 30 días de antigüedad al corte.')
    level = 'high' if score >= .7 else 'medium' if score >= .4 else 'low'

    return PricingResult(sku=sku,cutoff_date=cutoff,horizon_days=horizon,
        model_id=model.metadata['model_id'],data_sha256=data.fingerprint,
        current_price=current,current_list_price=list_price,previous_cost=previous_cost,new_cost=new,
        recommended_price=best.price if viable else None,
        suggested_list_price=_cents(best.price/effective['net_factor']) if viable else None,
        evaluated_best_price=best.price if best else None,
        increase_percentage=100*(best.price/current-1) if best else None,
        viable_min_price=min_value.price if min_value else None,
        min_increase_viable_pct=100*(min_value.price/current-1) if min_value else None,
        current_demand=current_demand,sold_units_28d=float(recent.quantity.sum()),
        current_price_model_demand=q_current,
        estimated_demand=best.estimated_demand if best else None,demand_drop_pct=drop,
        current_gain=historical_gain,gain_without_adjustment=scenarios[0].expected_gain,
        estimated_gain=best.expected_gain if best else None,
        current_margin_pct=100*(1-previous_cost/current),margin_with_new_cost_pct=new_margin,
        min_margin_pct=min_margin,margin_drop_pp=100*(new-previous_cost)/current,
        margin_deterioration=new > previous_cost,margin_min_price=floor,
        stock_current=stock,coverage_days=coverage,censored_days_stock=censored,
        curve=DemandCurve(observed_min_price=low,observed_max_price=high,
            historical_price_variation_pct=support['price_variation_pct'],model_elasticity=model_elasticity,
            reference_elasticity=request.reference_elasticity,used_elasticity=elasticity,
            data_weight=weight,monotonicity_adjustment=adjustment),
        status='VIABLE' if viable else 'INVIABLE',reason=reason,
        confidence=PricingConfidence(level=level,indicator=score,reasons=reasons),
        warnings=warnings,scenarios=scenarios,assumptions=[
            'Precios netos unitarios y ganancia bruta en COP; sin impuestos, costos fijos, logística ni canibalización.',
            'Precio actual: lista vigente con la mezcla de descuentos de los últimos 28 días; el precio de lista '
            'sugerido conserva esa mezcla.',
            'Ganancia actual = (precio actual - costo anterior) x demanda actual; ganancia esperada = '
            '(precio - nuevo costo) x demanda estimada.',
            'Demanda actual: promedio diario de los días con stock de los últimos 28, por bodega, llevado al horizonte.',
            'Demanda estimada: CatBoost global en el rango de precios observado del SKU; por encima, se prolonga desde '
            'el máximo observado con la elasticidad usada (mezcla de la del modelo y la de referencia según la '
            'variación histórica de precios).',
            'El stock no limita la demanda estimada ni el estado; la cobertura se informa como advertencia.',
            'Contexto de demanda y mezcla comercial congelado al corte; solo avanza el calendario.',
            'INVIABLE: ningún precio que cumpla el margen mínimo, hasta el aumento máximo, alcanza la ganancia actual. '
            'Demanda y ganancia estimadas describen entonces el mejor precio evaluado, que no se recomienda.',
            'VIABLE/INVIABLE es un resultado condicional de la simulación, no garantía causal ni autorización de cambio.',
            'Bodega inferida por ciudad; el stock solo marca días censurados, nunca predice demanda.'])
