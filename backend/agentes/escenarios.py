"""Registro de escenarios: agregar un tipo de alerta es registrar sus consultas, acciones y políticas aquí,
sin tocar el grafo. Guía: docs/guia-agregar-escenario.md."""

from collections.abc import Callable
from dataclasses import dataclass

import psycopg

from agentes.acciones import alternativas_mora
from agentes.consultas import consultas_mora
from agentes.politicas import FIN_POL_004, Extracto
from agentes.riesgo_mora import riesgo_mora
from contratos.alerta import Alerta, TipoAlerta
from contratos.consulta import ConsultaRegistrada
from contratos.paquete import Alternativa
from vigia.mora import consulta_deteccion


@dataclass(frozen=True)
class Escenario:
    tipo: TipoAlerta
    contexto: str
    politicas: tuple[Extracto, ...]
    consultas: Callable[[psycopg.Connection, Alerta], list[ConsultaRegistrada]]
    alternativas: Callable[[dict[str, ConsultaRegistrada]], list[Alternativa]]


ESCENARIOS: dict[TipoAlerta, Escenario] = {
    TipoAlerta.mora_creciente: Escenario(
        tipo=TipoAlerta.mora_creciente,
        contexto=("Un cliente paga cada vez más tarde frente a su propio histórico. Interesa si el deterioro es "
                  "sostenido, cuánto saldo está vencido y en qué tramo, si sigue comprando y si supera su cupo. "
                  "deteccion_mora es lo que vio el Vigía: mediana de días de pago de facturas recientes frente al "
                  "histórico. riesgo_mora_ml y factores_riesgo_ml son un modelo estadístico entrenado con el historial "
                  "de facturas hasta el día simulado: es evidencia de apoyo, no prueba. Si lo citas, preséntalo como "
                  "probabilidad estimada por el modelo, con su puesto entre los clientes; si dice sin_modelo, no lo uses."),
        politicas=FIN_POL_004,
        consultas=lambda conexion, alerta: [
            consulta_deteccion(conexion, alerta.entidad.entidad_id, alerta.fecha_simulada),
            *consultas_mora(conexion, alerta.entidad.entidad_id, alerta.fecha_simulada),
            *riesgo_mora(conexion, alerta.entidad.entidad_id, alerta.fecha_simulada),
        ],
        alternativas=alternativas_mora,
    ),
}
