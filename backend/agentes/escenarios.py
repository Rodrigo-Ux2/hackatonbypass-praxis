"""Registro de escenarios: agregar un tipo de alerta es registrar sus consultas, acciones y políticas aquí,
sin tocar el grafo. Guía: docs/guia-agregar-escenario.md."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import psycopg

from agentes.acciones import alternativas_mora
from agentes import descuentos, margen, quiebre
from agentes.consultas import consultas_mora
from agentes.politicas import FIN_POL_004, COM_POL_002, OPE_POL_007, Extracto
from agentes.retencion import alternativas_retencion
from datos.mora import consultas as consultas_mora_snapshot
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
    # Evidencia calculada sobre el snapshot al corte (CSV o vistas), sin SQL propio del escenario.
    desde_snapshot: Callable[[Any, Alerta], list[ConsultaRegistrada]] | None = None
    # Preguntas adicionales para el evaluador: (alternativas, consultas) -> (estado, preguntas noul).
    preguntas_jev: Callable[[list[Alternativa], dict[str, ConsultaRegistrada]], tuple[dict, dict]] | None = None


ESCENARIOS: dict[TipoAlerta, Escenario] = {
    TipoAlerta.cliente_en_fuga: Escenario(
        tipo=TipoAlerta.cliente_en_fuga,
        contexto=("Caso comercial independiente: interrupción o deterioro parcial, no abandono confirmado. "
                  "La mora tiene su propio expediente. Investiga relaciones sin asumir causalidad. "
                  "Distingue actividad residual, ticket, frecuencia, mezcla y migración interna; "
                  "un cambio de canal o vendedor con continuidad total no demuestra fuga. "
                  "No confirmes estacionalidad anual con un solo ciclo. Cohortes compartidas no prueban "
                  "responsabilidad del vendedor/proveedor ni bajas simultáneas. Explica consecuencias posibles "
                  "del hecho y de cada sugerencia, supuestos y evidencia faltante. Si la causa no se encuentra, "
                  "indica investigar y seguir si el patrón persiste o se extiende; no inventes una explicación. "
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
        desde_snapshot=consultas_mora_snapshot,
    ),
    TipoAlerta.descuento_fuera_politica: Escenario(
        tipo=TipoAlerta.descuento_fuera_politica,
        contexto=descuentos.CONTEXTO,
        politicas=COM_POL_002,
        consultas=lambda conexion, alerta: [],
        alternativas=descuentos.alternativas_descuentos,
        desde_snapshot=descuentos.evidencia,
    ),
    TipoAlerta.margen_erosion: Escenario(
        tipo=TipoAlerta.margen_erosion,
        contexto=margen.CONTEXTO_MARGEN,
        politicas=(*OPE_POL_007, *COM_POL_002),
        consultas=lambda conexion, alerta: [],
        alternativas=margen.alternativas_margen,
        desde_snapshot=margen.evidencia,
    ),
    TipoAlerta.quiebre_stock: Escenario(
        tipo=TipoAlerta.quiebre_stock,
        contexto=quiebre.CONTEXTO,
        politicas=OPE_POL_007,
        consultas=lambda conexion, alerta: [],
        alternativas=quiebre.alternativas_quiebre,
        desde_snapshot=quiebre.evidencia,
        preguntas_jev=quiebre.preguntas_jev,
    ),
    TipoAlerta.precio_fuera_lista: Escenario(
        tipo=TipoAlerta.precio_fuera_lista,
        contexto=margen.CONTEXTO_PRECIO,
        politicas=(*OPE_POL_007, *COM_POL_002),
        consultas=lambda conexion, alerta: [],
        alternativas=margen.alternativas_margen,
        desde_snapshot=margen.evidencia,
    ),
}
