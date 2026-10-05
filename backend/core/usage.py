"""Adds only per-response usage events; graph traces are not summed again."""
from contracts.usage import AIUsage, ModelUsage, SupplierUsage


def summarize(events, *, persistent: bool) -> AIUsage:
    groups = {}
    dates = []
    for event in events:
        if event.type != 'ai_usage':
            continue
        d = event.data
        key = (d['supplier'], d['model'])
        group = groups.setdefault(key, ModelUsage(supplier=key[0], model=key[1]))
        group.calls += 1
        group.input_tokens += d['input_tokens']
        group.output_tokens += d['output_tokens']
        if d.get('cost_usd') is None:
            group.calls_without_rate += 1
        else:
            group.cost_usd += d['cost_usd']
        dates.append(event.at)
    suppliers = []
    for name in ('claude', 'jev'):
        models = sorted((m for m in groups.values() if m.supplier == name), key=lambda m: m.model)
        for m in models:
            m.cost_usd = round(m.cost_usd, 9)
        suppliers.append(SupplierUsage(supplier=name, models=models,
            calls=sum(m.calls for m in models), input_tokens=sum(m.input_tokens for m in models),
            output_tokens=sum(m.output_tokens for m in models),
            cost_usd=round(sum(m.cost_usd for m in models), 9),
            calls_without_rate=sum(m.calls_without_rate for m in models)))
    return AIUsage(suppliers=suppliers, calls=sum(p.calls for p in suppliers),
        tokens=sum(p.input_tokens + p.output_tokens for p in suppliers),
        cost_usd=round(sum(p.cost_usd for p in suppliers), 9),
        calls_without_rate=sum(p.calls_without_rate for p in suppliers),
        since=min(dates) if dates else None, until=max(dates) if dates else None, persistent=persistent,
        scope='Respuestas con uso informado desde la activación del registro, incluidos chat, informes y agentes. '
                'Las ejecuciones anteriores y los fallos sin datos de uso no se pueden reconstruir. '
                'Importes estimados con las tarifas configuradas del backend, no una factura del proveedor. '
                'Las fechas corresponden al momento de cada llamada, no a la fecha de corte de los datos.')
