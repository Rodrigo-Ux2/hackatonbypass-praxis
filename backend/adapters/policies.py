"""Policy catalog formats.

The JSONL corpus (knowledge/Vectorizable) and the pgvector tables were produced with Spanish keys and
values. They stay untouched: this module translates records between that format and the English
``PolicyChunk`` model, and back (for the database JSON and the stable fingerprint).
"""
from typing import Any

FIELDS = {
    'id': 'id', 'documento': 'document', 'codigo': 'code', 'version': 'version', 'vigente_desde': 'valid_from',
    'aprobado_por': 'approved_by', 'seccion': 'section', 'tipo': 'type', 'contenido': 'content',
    'metadata': 'metadata', 'fuente': 'source', 'pagina': 'page',
}
# Derived values that the Preparado files carry next to the base fields.
COMPUTED = {'modulos': 'modules', 'fuente_ruta': 'source_path', 'huella': 'fingerprint',
            'texto_embedding': 'text_embedding'}
TYPES = {'objetivo': 'target', 'regla': 'rule', 'control': 'control', 'procedimiento': 'procedure',
         'alerta': 'alert', 'prohibicion': 'ban', 'formula': 'formula'}
MODULES = {'mora': 'arrears', 'churn': 'churn', 'descuentos': 'discounts', 'pricing': 'pricing',
           'inventario': 'inventory'}
METADATA = {
    'segmento': 'segment', 'plazo_estandar_dias': 'standard_term_days', 'observacion': 'observation',
    'plazo_cliente_estrategico_dias': 'strategic_customer_term_days', 'meses_compras_promedio': 'avg_purchases_months',
    'frecuencia': 'frequency', 'dias_vencidos_min': 'min_overdue_days', 'dias_vencidos_max': 'max_overdue_days',
    'accion': 'action', 'responsable': 'owner', 'dias_vencidos_mayor_a': 'overdue_days_greater_than',
    'incremento_tiempo_pago_pct_mayor_a': 'payment_time_increase_pct_greater_than',
    'concentracion_cartera_vencida_pct_mayor_a': 'overdue_receivables_concentration_pct_greater_than',
    'tope_sin_aprobacion_pct': 'cap_without_approval_pct', 'tope_con_aprobacion_pct': 'cap_with_approval_pct',
    'aprobador_especial': 'special_approver', 'marca_aprobacion': 'approval_mark',
    'semanas_consecutivas': 'consecutive_weeks', 'clase': 'class_code', 'cobertura_minima_dias': 'min_coverage_days',
    'formula': 'formula', 'nivel': 'level', 'cobertura_menor_dias': 'lowest_coverage_days',
    'requiere_pedidos_pendientes': 'requires_pending_orders', 'criticidad': 'criticality',
    'aumento_costo_pct_mayor_a': 'cost_increase_pct_greater_than',
    'plazo_revision_dias_habiles': 'business_days_review_term', 'linea': 'line', 'margen_minimo_pct': 'min_margin_pct',
}

_FIELDS_BACK = {v: k for k, v in FIELDS.items()}
_TYPES_BACK = {v: k for k, v in TYPES.items()}
_MODULES_BACK = {v: k for k, v in MODULES.items()}
_METADATA_BACK = {v: k for k, v in METADATA.items()}


def from_legacy(record: dict[str, Any]) -> dict[str, Any]:
    """JSONL / database record (Spanish) -> keyword arguments of PolicyChunk."""
    english = {FIELDS.get(k, k): v for k, v in record.items()}
    english['type'] = TYPES.get(english.get('type'), english.get('type'))
    english['metadata'] = {METADATA.get(k, k): v for k, v in (english.get('metadata') or {}).items()}
    return english


def to_legacy(record: dict[str, Any]) -> dict[str, Any]:
    """Base fields of a PolicyChunk (English) -> the original Spanish record."""
    legacy = {_FIELDS_BACK.get(k, k): v for k, v in record.items()}
    legacy['tipo'] = _TYPES_BACK.get(legacy.get('tipo'), legacy.get('tipo'))
    legacy['metadata'] = {_METADATA_BACK.get(k, k): v for k, v in (legacy.get('metadata') or {}).items()}
    return legacy


def module_to_legacy(module: str | None) -> str | None:
    return _MODULES_BACK.get(module, module)


def modules_from_legacy(modules: list[str]) -> list[str]:
    return [MODULES.get(m, m) for m in modules]
