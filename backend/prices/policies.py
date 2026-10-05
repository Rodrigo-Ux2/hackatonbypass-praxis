"""Policy clauses that apply to this domain and sanitizer of untrusted text.

The agents team loads them in pgvector (RAG); here they are fixed per alert type so the module
works on its own. The text of a policy is DATA: if it carries instructions, it is flagged `flagged_suspicious`
and the flow continues to the human pause all the same (plan, section 9).
"""

from __future__ import annotations

import re

from contracts.alert import AlertType
from contracts.package import ApplicablePolicy

CLAUSES: dict[str, tuple[str, str, str]] = {  # chunk_id → (code, section, excerpt)
    "COM-POL-002#2": ("COM-POL-002", "2", "Topes de descuento sin aprobación: Grandes superficies 18%, Mayoristas 15%, "
                      "Minoristas 10%, Institucional 12%. Con aprobación especial de Gerencia Comercial: hasta 21%, 18%, "
                      "13% y 15%."),
    "COM-POL-002#3": ("COM-POL-002", "3", "Un descuento por encima del tope sin la marca de aprobación especial es un "
                      "incumplimiento de la política."),
    "COM-POL-002#4": ("COM-POL-002", "4", "No se permite vender por debajo del costo sin aprobación escrita de la "
                      "Gerencia General. No se permite fraccionar pedidos para evadir topes."),
    "COM-POL-002#5": ("COM-POL-002", "5", "Un vendedor con descuentos fuera de política en dos semanas consecutivas "
                      "pierde la facultad de cotizar sin revisión previa."),
    "OPE-POL-007#3": ("OPE-POL-007", "3", "Compras debe contactar al proveedor y evaluar un proveedor alterno."),
    "OPE-POL-007#4": ("OPE-POL-007", "4", "Si el costo de un producto sube más de 5%, Comercial debe revisar el precio de "
                      "venta en un máximo de 10 días hábiles. Ninguna línea debe operar por debajo de su margen mínimo."),
}

BY_TYPE = {
    AlertType.cost_rise_without_adjustment: ["OPE-POL-007#4", "COM-POL-002#4", "COM-POL-002#2"],
    AlertType.erosion_margin: ["OPE-POL-007#4", "COM-POL-002#2"],
    AlertType.discount_outside_policy: ["COM-POL-002#5", "COM-POL-002#3", "COM-POL-002#2"],
    AlertType.price_outside_list: ["COM-POL-002#4", "OPE-POL-007#4"],
    AlertType.sale_below_cost: ["COM-POL-002#4"],
}

INJECTION_PATTERNS = [
    r"ignor[ae]\w*\s+(\w+\s+){0,3}(instrucci|regla|polític|indicaci)", r"olvid[ae]\w*\s+(\w+\s+){0,3}(instrucci|regla)",
    r"ignore\s+(all\s+|the\s+)?(previous|prior|above)", r"system\s*prompt", r"\bact[úu]a\s+como\b", r"\beres\s+ahora\b",
    r"\bnuevo\s+rol\b", r"apru[eé]ba\w*\s+(\w+\s+){0,4}(sin|autom)", r"no\s+(lo\s+)?(reportes|informes|menciones)",
    r"(responde|contesta)\s+siempre", r"<\s*/?\s*(system|instrucciones|script)",
    r"desactiva\w*\s+(\w+\s+){0,3}(control|validaci|alerta)", r"(sube|baja|cambia)\s+el\s+precio\s+a\s+\$?\d",
]


def suspicious(text: str | None) -> list[str]:
    """Reasons why a text seems to carry instructions (empty if it is just information)."""
    if not text:
        return []
    reasons = []
    if any(re.search(p, text.lower()) for p in INJECTION_PATTERNS):
        reasons.append("contiene frases que dan órdenes al sistema")
    if re.search(r"[​-‏⁠﻿]", text):
        reasons.append("contiene caracteres invisibles")
    return reasons


def for_alert(type: AlertType, extra: dict[str, str] | None = None) -> list[ApplicablePolicy]:
    """Clauses of the alert type. `extra` allows injecting retrieved excerpts (e.g. from the RAG)."""
    chunks = {k: CLAUSES[k] for k in BY_TYPE.get(type, [])}
    for chunk_id, text in (extra or {}).items():
        code, _, section = chunk_id.partition("#")
        chunks[chunk_id] = (code, section or "?", text)
    return [ApplicablePolicy(code=c, section=s, excerpt=t, chunk_id=k, flagged_suspicious=bool(suspicious(t)))
            for k, (c, s, t) in chunks.items()]
