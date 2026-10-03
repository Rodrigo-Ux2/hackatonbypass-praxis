"""Registro de escenarios: agregar un tipo de alerta es registrar sus consultas, acciones y políticas aquí,
sin tocar el grafo. Guía: docs/guia-agregar-escenario.md."""

from collections.abc import Callable
from dataclasses import dataclass

import psycopg

from agentes.acciones import alternativas_mora
from agentes.consultas import consultas_mora
from agentes.politicas import FIN_POL_004, COM_POL_002, OPE_POL_007, Extracto
from agentes.retencion import alternativas_retencion
from contratos.alerta import Alerta, TipoAlerta
from contratos.consulta import ConsultaRegistrada
from contratos.paquete import Alternativa


@dataclass(frozen=True)
class Escenario:
    tipo: TipoAlerta
    contexto: str
    politicas: tuple[Extracto, ...]
    consultas: Callable[[psycopg.Connection, Alerta], list[ConsultaRegistrada]]
    alternativas: Callable[[dict[str, ConsultaRegistrada]], list[Alternativa]]


ESCENARIOS: dict[TipoAlerta, Escenario] = {
    TipoAlerta.cliente_en_fuga: Escenario(
        tipo=TipoAlerta.cliente_en_fuga,
        contexto=("Caso comercial independiente: interrupción de recompra, no abandono confirmado. "
                  "La mora tiene su propio expediente. Investiga relaciones sin asumir causalidad. "
                  "No hay CRM, motivo de salida ni evidencia causal: etiqueta la causa como hipótesis o desconocida. "
                  "Una aprobación no demuestra éxito; una exposición no es recuperación garantizada."),
        politicas=(*FIN_POL_004, *COM_POL_002, *OPE_POL_007),
        consultas=lambda conexion, alerta: [],  # EvidenciaCliente proporciona métricas y herramientas al corte.
        alternativas=alternativas_retencion,
    ),
    TipoAlerta.mora_creciente: Escenario(
        tipo=TipoAlerta.mora_creciente,
        contexto=("Un cliente paga cada vez más tarde frente a su propio histórico. Interesa si el deterioro es "
                  "sostenido, cuánto saldo está vencido y en qué tramo, si sigue comprando y si supera su cupo."),
        politicas=FIN_POL_004,
        consultas=lambda conexion, alerta: consultas_mora(conexion, alerta.entidad.entidad_id, alerta.fecha_simulada),
        alternativas=alternativas_mora,
    ),
}
