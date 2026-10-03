"""Feedback de utilidad separado de resultados observados y de atribución causal."""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


class SeguimientoEntrada(BaseModel):
    fecha: date
    tipo: Literal["contacto", "observacion", "resultado"]
    nota: str = Field(min_length=10, max_length=2000)
    usuario: str = Field(min_length=1, max_length=100)


class Seguimiento(SeguimientoEntrada):
    seguimiento_id: str
    alert_id: str
    registrado_en: datetime


class ResultadoHorizonte(BaseModel):
    horizonte_dias: int
    fecha_horizonte: date
    estado: Literal["pendiente", "observado"]
    recompro: bool | None = None
    dias_hasta_recompra: int | None = None
    ventas_cop: int | None = None
    margen_cop: int | None = None
    atribuible_a_accion: bool = False
    query_id: str | None = None


class Seguimientos(BaseModel):
    registros: list[Seguimiento] = []
    resultados: list[ResultadoHorizonte] = []
