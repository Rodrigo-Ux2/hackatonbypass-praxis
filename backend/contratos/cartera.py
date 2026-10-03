"""Control de cartera (FIN-POL-004) al día simulado: antigüedad, cupo, concentración y tendencia de pago."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

Tramo = Literal['al_dia', '1_15', '16_30', '31_60', 'mas_60']


class TramoCartera(BaseModel):
    tramo: Tramo
    saldo_cop: int = Field(description='Saldo abierto de las facturas en el tramo; al_dia aún no vence')
    facturas: int
    clientes: int


class ClienteCartera(BaseModel):
    cliente_id: str
    segmento: str
    saldo_abierto_cop: int
    saldo_vencido_cop: int
    max_dias_vencido: int | None = Field(description='Días de la factura abierta más atrasada; negativo si ninguna vence')
    tramo: Tramo
    cupo_cop: int
    sobre_cupo: bool
    pct_vencido_total: float | None
    mediana_dias_pago_historica: float | None = None
    mediana_dias_pago_reciente: float | None = None
    tendencia: bool = Field(False, description='La mediana reciente supera 1,5 veces la histórica (FIN-POL-004 sección 5)')
    alert_ids: list[str] = []


class ControlCartera(BaseModel):
    fecha_corte: date
    vencido_total_cop: int
    clientes_mas_15: int = Field(description='Clientes con una factura de más de 15 días vencida')
    clientes_sobre_cupo: int
    clientes_concentracion: int = Field(description='Clientes con más del 10% del vencido total')
    clientes_tendencia: int
    tramos: list[TramoCartera]
    clientes: list[ClienteCartera] = Field(description='Clientes con al menos un disparador de FIN-POL-004 o una '
                                           'alerta de cartera, de mayor a menor vencido')
