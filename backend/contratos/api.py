"""Respuestas de la API pública (plan, sección 6.3)."""

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel

from contratos.alerta import Alerta
from contratos.consulta import ConsultaRegistrada
from contratos.paquete import DecisionPackage
from contratos.ejecucion import EjecucionSandbox


class EstadoSimulacion(BaseModel):
    fecha_simulada: date
    fecha_inicio: date
    fecha_fin: date


class ResultadoAvance(BaseModel):
    fecha_simulada: date
    alertas_creadas: list[str]


class ListaAlertas(BaseModel):
    total_en_riesgo_cop: int
    alertas: list[Alerta]


class DetalleAlerta(BaseModel):
    alerta: Alerta
    paquete: DecisionPackage | None
    consultas: list[ConsultaRegistrada]
    ejecuciones: list[EjecucionSandbox] = []


class EventoBitacora(BaseModel):
    secuencia: int
    tipo: str
    alert_id: str | None
    datos: dict[str, Any]
    en: datetime
    huella_anterior: str
    huella: str


class Bitacora(BaseModel):
    integra: bool
    eventos: list[EventoBitacora]


class Error(BaseModel):
    codigo: str
    mensaje: str
    detalle: Any = None
