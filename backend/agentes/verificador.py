"""Verificador de cifras: todo número que escribe un agente debe existir en la evidencia que lo respalda."""

import re
from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from contratos.consulta import ConsultaRegistrada

# 48.647.744 · 29,8 · 14,1 · 2026 · 48,6 millones. No toma dígitos pegados a letras o guiones bajos (C0496, 1_15).
NUMERO = re.compile(r"(?<![\w.,])(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?(?!\w)(\s*(?:millones|M)\b)?")


def cifras(texto: str) -> list[tuple[str, float, int, bool]]:
    """(texto original, valor, decimales escritos, expresado en millones) por cada cifra del texto."""
    resultado = []
    for m in NUMERO.finditer(texto):
        entero, decimales, millones = m.group(1), m.group(2) or "", m.group(3)
        valor = float(f"{entero.replace('.', '')}.{decimales or '0'}")
        fin = m.end(2) if m.group(2) else m.end(1)
        original = texto[m.start():fin] + ("%" if texto[fin:fin + 1] == "%" else "")
        resultado.append((original, valor, len(decimales), bool(millones)))
    return resultado


def _numeros_en(valor: Any) -> set[float]:
    if isinstance(valor, bool) or valor is None:
        return set()
    if isinstance(valor, (int, float)):
        return {float(valor)}
    if isinstance(valor, str):
        return {v for _, v, _, _ in cifras(valor)}
    return set()


def valores_de(consulta: ConsultaRegistrada) -> set[float]:
    valores: set[float] = set()
    for fila in consulta.filas:
        for celda in fila:
            valores |= _numeros_en(celda)
    for parametro in consulta.parametros.values():
        valores |= _numeros_en(parametro)
    return valores


def permitidos_globales(consultas: dict[str, ConsultaRegistrada], textos_politica: list[str],
                        extra: Iterable[float] = ()) -> set[float]:
    permitidos = {float(v) for v in extra}
    for consulta in consultas.values():
        permitidos |= valores_de(consulta)
    for texto in textos_politica:
        permitidos |= _numeros_en(texto)
    return permitidos


def _coincide(valor: float, decimales: int, millones: bool, permitidos: Iterable[float]) -> bool:
    escala = 1_000_000 if millones else 1
    return any(round(p / escala, decimales) == round(valor, decimales) for p in permitidos)


def verificar_textos(textos: list[str], permitidos: set[float]) -> tuple[int, list[str]]:
    verificadas, fallas = 0, []
    for texto in textos:
        for original, valor, decimales, millones in cifras(texto):
            if _coincide(valor, decimales, millones, permitidos):
                verificadas += 1
            else:
                fallas.append(original)
    return verificadas, fallas


def _decimales(valor: float) -> int:
    return max(0, -Decimal(repr(valor)).as_tuple().exponent)


def verificar_analisis(analisis: dict[str, Any], consultas: dict[str, ConsultaRegistrada],
                       textos_politica: list[str]) -> tuple[int, list[str]]:
    de_politica = permitidos_globales({}, textos_politica)
    globales = permitidos_globales(consultas, textos_politica)
    total, fallas = 0, []

    if not analisis["afirmaciones"]:
        fallas.append("No hay ningún hallazgo con evidencia: incluye al menos uno que cite una consulta")
    for afirmacion in analisis["afirmaciones"]:
        consulta = consultas.get(afirmacion["query_id"])
        if consulta is None:
            fallas.append(f"«{afirmacion['texto']}» cita {afirmacion['query_id']}, que no existe en la evidencia")
            continue
        propios = valores_de(consulta) | de_politica
        for valor in afirmacion["valores"]:
            if _coincide(valor, _decimales(valor), False, propios):
                total += 1
            else:
                fallas.append(f"El valor {valor} no está en {afirmacion['query_id']}")
        verificadas, sin_respaldo = verificar_textos([afirmacion["texto"]], propios)
        total += verificadas
        fallas += [f"«{x}» no está en {afirmacion['query_id']}" for x in sin_respaldo]

    if not analisis["causa"]["query_ids"]:
        fallas.append("La causa no cita ninguna consulta")
    for query_id in analisis["causa"]["query_ids"]:
        if query_id not in consultas:
            fallas.append(f"La causa cita {query_id}, que no existe en la evidencia")

    libres = [analisis["que_paso"], analisis["causa"]["texto"], *analisis["riesgos_y_supuestos"]]
    beneficio = analisis.get("evaluacion_beneficio")
    if beneficio is not None:
        if not beneficio["query_ids"]:
            fallas.append("La evaluación de beneficio no cita ninguna consulta")
        for query_id in beneficio["query_ids"]:
            if query_id not in consultas:
                fallas.append(f"La evaluación de beneficio cita {query_id}, que no existe en la evidencia")
        libres.append(beneficio["justificacion"])
    verificadas, sin_respaldo = verificar_textos(libres, globales)
    total += verificadas
    fallas += [f"«{x}» no aparece en ninguna consulta ni política" for x in sin_respaldo]
    return total, fallas
