"""Consulta registrada: la unidad de evidencia (plan, sección 6.0)."""

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


class ConsultaRegistrada(BaseModel):
    query_id: str
    nombre: str = Field(description="Nombre de la consulta del catálogo, p. ej. tendencia_dias_pago")
    parametros: dict[str, Any]
    fecha_corte: date = Field(description="Día simulado con el que se ejecutó")
    columnas: list[str]
    filas: list[list[Any]]
    recortado: bool = False
    sql_hash: str
    ejecutada_en: datetime
    duracion_ms: int | None = None
