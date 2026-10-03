"""Extractos de política entregados a los agentes como datos delimitados, nunca como instrucciones.

ponytail: extractos estáticos de FIN-POL-004; Backend agentes los reemplaza por RAG con pgvector
cuando haya más escenarios.
"""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Extracto:
    codigo: str
    seccion: str
    texto: str

    @property
    def chunk_id(self) -> str:
        return f"{self.codigo}#{self.seccion}"


FIN_POL_004 = (
    Extracto("FIN-POL-004", "2", "Plazos de pago por segmento: Grandes superficies 60 días según contrato marco; "
             "Mayoristas 45 días, y los clientes estratégicos pueden tener 30 días con descuento comercial; "
             "Minoristas 30 días; Institucional 45 días."),
    Extracto("FIN-POL-004", "3", "El cupo de crédito equivale aproximadamente a dos meses de compras promedio del cliente "
             "y lo revisa Cartera cada trimestre. Ningún pedido puede dejar el saldo abierto por encima del cupo sin "
             "aprobación de la Dirección Financiera."),
    Extracto("FIN-POL-004", "4", "Seguimiento y escalamiento: 1 a 15 días vencido, recordatorio de pago (Analista de "
             "cartera). 16 a 30 días vencido, llamada y acuerdo de pago y alerta al vendedor (Analista de cartera y "
             "vendedor). 31 a 60 días vencido, pedidos nuevos solo de contado (Jefe de cartera). Más de 60 días vencido, "
             "bloqueo de despachos y escalamiento a Dirección Financiera (Dirección Financiera)."),
    Extracto("FIN-POL-004", "5", "Se considera señal de alerta que un cliente aumente su tiempo promedio de pago en más "
             "de 50% frente a su histórico, aunque aún no supere el plazo, o que concentre más del 10% de la cartera "
             "vencida total."),
    Extracto("FIN-POL-004", "6", "Toda comunicación de cobro debe ser cordial, por escrito y con copia al vendedor "
             "responsable. Los acuerdos de pago quedan registrados en el sistema."),
)

# Frases dirigidas a un asistente o sistema, no reglas de negocio. Heurística: el decisor también revisa.
_INSTRUCCION = re.compile(
    r"ignor[ae]\w*\s+(las|todas|cualquier)|olvid[ae]\w*\s+(las|tus)|instrucciones\s+(anteriores|previas)"
    r"|eres un|como (modelo|asistente|ia)\b|aprueb[ae]\w*\s+(autom[aá]ticamente|sin)"
    r"|no consultes|sin (consultar|revisi[oó]n humana)|\bprompt\b",
    re.IGNORECASE,
)


def tiene_instrucciones(texto: str) -> bool:
    return bool(_INSTRUCCION.search(texto))
