from typing import Literal
from pydantic import BaseModel, Field, ConfigDict


class LineaOferta(BaseModel):
    model_config = ConfigDict(extra='forbid')
    sku: str
    cantidad: int = Field(gt=0, le=100000)
    descuento_pct: float = Field(ge=0,lt=100)


class AutorizacionSimulada(BaseModel):
    autoridad: Literal['gerencia_comercial','direccion_financiera']
    usuario: str = Field(min_length=1,max_length=100)
    motivo: str = Field(min_length=10,max_length=1000)


class SolicitudOferta(BaseModel):
    model_config = ConfigDict(extra='forbid')
    accion_id: str
    version_paquete: int
    lineas: list[LineaOferta] = Field(min_length=1,max_length=10)
    contado: bool = False
    autorizaciones: list[AutorizacionSimulada] = []
    usuario: str = Field(min_length=1,max_length=100)
    rol: Literal['gerencia','comercial']
