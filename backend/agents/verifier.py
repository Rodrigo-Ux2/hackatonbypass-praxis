"""Figure verifier: every number an agent writes must exist in the evidence that backs it."""

import re
from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from contracts.query import RecordedQuery

# 48.647.744 · 29,8 · 14,1 · 2026 · 48,6 millones. Does not take digits attached to letters or underscores (C0496, 1_15).
NUMBER = re.compile(r"(?<![\w.,])(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?(?!\w)(\s*(?:millones|M)\b)?")


def figures(text: str) -> list[tuple[str, float, int, bool]]:
    """(original text, value, written decimals, expressed in millions) for each figure in the text."""
    result = []
    for m in NUMBER.finditer(text):
        integer, decimals, millions = m.group(1), m.group(2) or "", m.group(3)
        value = float(f"{integer.replace('.', '')}.{decimals or '0'}")
        end = m.end(2) if m.group(2) else m.end(1)
        original = text[m.start():end] + ("%" if text[end:end + 1] == "%" else "")
        result.append((original, value, len(decimals), bool(millions)))
    return result


def _numbers_in(value: Any) -> set[float]:
    if isinstance(value, bool) or value is None:
        return set()
    if isinstance(value, (int, float)):
        return {float(value)}
    if isinstance(value, str):
        return {v for _, v, _, _ in figures(value)}
    return set()


def values_of(query: RecordedQuery) -> set[float]:
    values: set[float] = set()
    for row in query.rows:
        for cell in row:
            values |= _numbers_in(cell)
    for parameter in query.parameters.values():
        values |= _numbers_in(parameter)
    return values


def global_allowed(queries: dict[str, RecordedQuery], policy_texts: list[str],
                        extra: Iterable[float] = ()) -> set[float]:
    allowed = {float(v) for v in extra}
    for query in queries.values():
        allowed |= values_of(query)
    for text in policy_texts:
        allowed |= _numbers_in(text)
    return allowed


def _matches(value: float, decimals: int, millions: bool, allowed: Iterable[float]) -> bool:
    scale = 1_000_000 if millions else 1
    return any(round(p / scale, decimals) == round(value, decimals) for p in allowed)


def verify_texts(texts: list[str], allowed: set[float]) -> tuple[int, list[str]]:
    verified, failures = 0, []
    for text in texts:
        for original, value, decimals, millions in figures(text):
            if _matches(value, decimals, millions, allowed):
                verified += 1
            else:
                failures.append(original)
    return verified, failures


def _decimals(value: float) -> int:
    return max(0, -Decimal(repr(value)).as_tuple().exponent)


def verify_analysis(analysis: dict[str, Any], queries: dict[str, RecordedQuery],
                       policy_texts: list[str], *, strict: bool = False) -> tuple[int, list[str]]:
    policy = global_allowed({}, policy_texts)
    global_ = global_allowed(queries, policy_texts)
    total, failures = 0, []

    if not analysis["claims"]:
        failures.append("No hay ningún hallazgo con evidencia: incluye al menos uno que cite una consulta")
    for claim in analysis["claims"]:
        query = queries.get(claim["query_id"])
        if query is None:
            failures.append(f"«{claim['text']}» cita {claim['query_id']}, que no existe en la evidencia")
            continue
        own = values_of(query) | policy
        references=claim.get('references',[])
        if strict and (claim['values'] or figures(claim['text'])) and not references:
            failures.append('Cada cifra necesita referencia a columna, fila, entidad, unidad y corte')
        backed=[]
        for ref in references:
            if hasattr(ref,'model_dump'): ref=ref.model_dump(mode='json')
            if ref['column'] not in query.columns or not 0<=ref['row']<len(query.rows):
                failures.append('Referencia a celda inexistente'); continue
            row=dict(zip(query.columns,query.rows[ref['row']]))
            value=row[ref['column']]
            entities={str(v) for k,v in {**query.parameters,**row}.items()
                       if k in ('customer_id','salesperson_id','sku','line','supplier_id','entity_id')}
            column=ref['column'].lower()
            unit=('COP' if column.endswith('_cop') or column in ('sales','cost','credit_limit') else
                    '%' if 'pct' in column else 'points' if column.endswith('_pp') else 'días' if 'days' in column else
                    'times' if 'times' in column else 'coefficient' if column=='cv' else 'quantity')
            if (isinstance(value,bool) or not isinstance(value,(int,float)) or float(value)!=ref['value']
                or ref['unit']!=unit or ref['entity'] not in entities
                or str(ref['cutoff_date'])!=str(query.cutoff_date)):
                failures.append('Valor, unidad, entidad o corte incompatible con la celda citada')
            else: backed.append(ref['value'])
        if references:
            for value in claim['values']:
                if not _matches(value,_decimals(value),False,backed):
                    failures.append('Cifra sin referencia válida a su métrica')
            text=claim['text'].lower()
            if re.search(r'\b(pesos|deuda|saldo|ventas|margen en pesos)\b|\$',text) and not any(r['unit']=='COP' for r in references):
                # A percentage share of receivables does not assert a monetary amount.
                if '%' not in text and 'porcentaje' not in text:
                    failures.append('El texto afirma dinero pero cita una magnitud no monetaria')
        for value in claim["values"]:
            if _matches(value, _decimals(value), False, own):
                total += 1
            else:
                failures.append(f"El valor {value} no está en {claim['query_id']}")
        verified, without_backing = verify_texts([claim["text"]], set(backed) if strict else own)
        total += verified
        failures += [f"«{x}» no está en {claim['query_id']}" for x in without_backing]

    if not analysis["cause"]["query_ids"]:
        failures.append("La causa no cita ninguna consulta")
    for query_id in analysis["cause"]["query_ids"]:
        if query_id not in queries:
            failures.append(f"La causa cita {query_id}, que no existe en la evidencia")

    free = [analysis["what_happened"], analysis["cause"]["text"], *analysis["risks_and_assumptions"]]
    benefit = analysis.get("benefit_evaluation")
    if benefit is not None:
        if not benefit["query_ids"]:
            failures.append("La evaluación de beneficio no cita ninguna consulta")
        for query_id in benefit["query_ids"]:
            if query_id not in queries:
                failures.append(f"La evaluación de beneficio cita {query_id}, que no existe en la evidencia")
        free.append(benefit["justification"])
    verified, without_backing = verify_texts(free, global_)
    total += verified
    failures += [f"«{x}» no aparece en ninguna consulta ni política" for x in without_backing]
    return total, failures
