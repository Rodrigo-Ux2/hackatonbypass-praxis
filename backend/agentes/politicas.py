"""Extractos de política entregados a los agentes como datos delimitados, nunca como instrucciones.

ponytail: extractos estáticos de FIN-POL-004; Backend agentes los reemplaza por RAG con pgvector
cuando haya más escenarios.
"""

import re
import hashlib
from datetime import date
from dataclasses import dataclass


@dataclass(frozen=True)
class Extracto:
    codigo: str
    seccion: str
    texto: str
    version: str = "3"
    vigente_desde: date = date(2026, 1, 1)

    @property
    def huella(self) -> str:
        return hashlib.sha256(f"{self.codigo}:{self.version}:{self.texto}".encode()).hexdigest()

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

COM_POL_002 = (
    Extracto("COM-POL-002", "2", "Topes sin aprobación por segmento: Grandes superficies 18%, Mayoristas 15%, "
             "Minoristas 10%, Institucional 12%. Con aprobación especial de Gerencia Comercial: hasta 21%, 18%, 13% y 15%, respectivamente."),
    Extracto("COM-POL-002", "3", "Cuando un negocio justifique un descuento superior al tope, el vendedor solicita "
             "aprobación a la Gerencia Comercial. Las líneas aprobadas quedan marcadas con aprobación especial = 'S'."),
    Extracto("COM-POL-002", "4", "No se permite vender por debajo del costo sin aprobación escrita de la Gerencia General. "
             "No se permite fraccionar pedidos para evadir topes."),
    Extracto("COM-POL-002", "5", "Control Comercial revisa semanalmente los descuentos por vendedor y región. Un vendedor con "
             "descuentos fuera de política en dos semanas consecutivas pierde la facultad de cotizar sin revisión previa."),
)
OPE_POL_007 = (
    Extracto("OPE-POL-007", "2", "Cobertura mínima: clase A 10 días, clase B 7 días, clase C 5 días. La cobertura se calcula "
             "como existencia final / demanda promedio diaria de los últimos 30 días, por SKU y bodega. Si la cobertura es menor "
             "a 5 días y hay pedidos pendientes de despacho, el caso es crítico."),
    Extracto("OPE-POL-007", "3", "Una orden de compra que no llega en la fecha esperada se marca como retrasada. Compras debe "
             "contactar al proveedor el mismo día y evaluar un proveedor alterno o una entrega parcial urgente."),
    Extracto("OPE-POL-007", "4", "Si el costo de un producto sube más de 5%, Comercial debe revisar el precio de venta en un "
             "máximo de 10 días hábiles. Ninguna línea debe operar por debajo de su margen mínimo: Hogar 25%, Aseo 22%, "
             "Alimentos 15%, Bebidas 18%, Cuidado personal 25%, Mascotas 22%, Papelería 28%."),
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
