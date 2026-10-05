"""Application state persisted before the English translation.

``centinela_app.estado`` keeps the JSON written by the previous versions: Spanish keys and enumerated
values. ``to_english`` converts it when it is loaded; the next write stores it in the new format. The audit
events already stored in ``centinela_app.auditoria`` are never rewritten (that table is append-only): the
converted copies are marked ``legacy`` so their hash chain is verified by its links.
"""
import re
from typing import Any

from adapters.vocabulary import english

_IDENTIFIER = re.compile(r'^[a-z_][a-z0-9_]*$')
# Values under these keys are free text typed by people or produced by the model: never translated.
_FREE_TEXT = {
    'nota', 'motivo', 'texto', 'resumen', 'titulo', 'pregunta', 'respuesta', 'mensaje', 'descripcion', 'etiqueta',
    'usuario', 'que_paso', 'quien', 'que_hacer', 'titular', 'razon', 'detalle', 'limitacion', 'alcance', 'aviso',
    'observacion', 'conclusion', 'causa_texto', 'sql_hash', 'trace_id', 'thread', 'ident',
}


def is_legacy(content: dict[str, Any]) -> bool:
    return 'alertas' in content or 'fecha_simulada' in content


def _value(value: str) -> str:
    if _IDENTIFIER.match(value):
        return english(value)
    if ':' in value and ' ' not in value:   # composite keys: "cliente:C0496:tramo:mas_60"
        return ':'.join(english(p) if _IDENTIFIER.match(p) else p for p in value.split(':'))
    return value


def _convert(node: Any, key: str | None = None) -> Any:
    if isinstance(node, dict):
        return {english(k) if _IDENTIFIER.match(k) else k: _convert(v, k) for k, v in node.items()}
    if isinstance(node, list):
        return [_convert(x, key) for x in node]
    if isinstance(node, str) and key not in _FREE_TEXT:
        return _value(node)
    return node


def to_english(content: dict[str, Any]) -> dict[str, Any]:
    state = _convert(content)
    for event in state.get('event_log', []):
        event['legacy'] = True
    return state
