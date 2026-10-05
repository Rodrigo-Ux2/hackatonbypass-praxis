"""Stable identifiers across the English translation.

Alert IDs are hashes of their episode key (``F-<sha256(episode)>``). The keys are now written in English
(``churning_customer:C0013:2026-07-31``), but alerts already stored in ``centinela_app.estado`` carry IDs computed
on the original Spanish keys (``cliente_en_fuga:C0013:2026-07-31``). Hashing the original form keeps every ID
identical to the one the previous version produced, so a detection never duplicates a stored alert and links to
an alert keep working.
"""
import hashlib
import re

from adapters.vocabulary import spanish

_CODE = re.compile(r'^[a-z][a-z0-9_]*$')

# Key segments as the original code wrote them. Only words that appear in hashed keys belong here.
LEGACY_SEGMENTS: dict[str, str] = {
    'customer': 'cliente',
    'salesperson': 'vendedor',
    'supplier': 'proveedor',
    'line': 'linea',
    'warehouse_sku': 'sku_bodega',
    'discounts': 'descuentos',
    'below_cost': 'bajo_costo',
    'stockout': 'quiebre',
    'arrears': 'mora',
    'deterioration_customer': 'cliente_deterioro',
    'churning_customer': 'cliente_en_fuga',
    'margin': 'margen',
    'cost': 'costo',
    'price': 'precio',
    'drift': 'deriva',
    'min_value': 'minimo',
    'sales': 'ventas',
    'receivables': 'cartera',
    'bucket': 'tramo',
    'over_60': 'mas_60',
    'on_time': 'al_dia',
    # alert types (prices module keys are "<type>|<cause>")
    'erosion_margin': 'margen_erosion',
    'growing_arrears': 'mora_creciente',
    'stockout_stock': 'quiebre_stock',
    'discount_outside_policy': 'descuento_fuera_politica',
    'price_outside_list': 'precio_fuera_lista',
    'sale_below_cost': 'venta_bajo_costo',
    'cost_rise_without_adjustment': 'alza_costo_sin_ajuste',
    'delayed_po': 'oc_retrasada',
    'receivables_concentration': 'concentracion_cartera',
    'overdue_receivables': 'cartera_vencida',
    'over_credit_limit': 'sobrecupo',
    'statistical_anomaly': 'anomalia_estadistica',
}


def legacy_key(key: str) -> str:
    """Key in the form the original code wrote it: each ':' or '|' separated segment, translated back."""
    out, segment = [], []
    for ch in key + '\0':
        if ch in ':|\0':
            word = ''.join(segment)
            out.append(LEGACY_SEGMENTS.get(word, word))
            if ch != '\0':
                out.append(ch)
            segment = []
        else:
            segment.append(ch)
    return ''.join(out)


def key_hash(key: str, length: int = 12) -> str:
    """sha256 prefix of the key's original form (the hash every stored alert ID was built with)."""
    return hashlib.sha256(legacy_key(key).encode()).hexdigest()[:length]


def legacy_form(value):
    """Value as the original code wrote it: identifier keys and code values back in their Spanish wording.

    Used to hash content (recorded evidence) so its ID matches the one computed before the translation.
    """
    if isinstance(value, dict):
        return {spanish(k) if isinstance(k, str) else k: legacy_form(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [legacy_form(v) for v in value]
    if isinstance(value, str) and value and all(_CODE.match(p) for p in value.split(', ')):
        return ', '.join(spanish(p) for p in value.split(', '))
    return value
