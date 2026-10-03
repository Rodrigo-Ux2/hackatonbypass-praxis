"""Control semanal de descuentos (COM-POL-002): pasa o no pasa por vendedor."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class ControlVendedor(BaseModel):
    vendedor_id: str
    region: str | None
    resultado: Literal['PASA', 'NO PASA']
    lineas: int
    lineas_fuera_politica: int = Field(description='Descuento efectivo sobre el tope aplicable')
    lineas_sobre_tope_sin_aprobacion: int
    lineas_sobre_tope_especial: int
    lineas_bajo_costo: int = Field(description='Fuera de política y además bajo costo')
    lineas_bajo_costo_dentro_tope: int = Field(description='Bajo costo con descuento permitido: precio o costo, no '
                                               'práctica del vendedor; se informa sin reprobar la semana')
    lineas_precio_fuera_lista: int = Field(description='Fuera de política con precio unitario distinto de la lista')
    lineas_aprobables: int = Field(description='Fuera de política pero dentro del tope con aprobación especial')
    descuento_max_pct: float | None
    exceso_descuento_cop: int
    perdida_bajo_costo_cop: int
    ventas_netas_cop: int
    semanas_consecutivas_no_pasa: int
    pierde_facultad_cotizar: bool
    alert_id: str | None = None


class ControlSemanal(BaseModel):
    semana_inicio: date
    semana_fin: date
    politica: list[str]
    umbral_semanas_consecutivas: int
    pasan: int
    no_pasan: int
    vendedores: list[ControlVendedor]
