"""Control de margen al día simulado: líneas (metricas.yaml), revisiones de precio y precios fuera de lista."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class PuntoMargen(BaseModel):
    fecha: date = Field(description='Último día de la ventana de 7 días')
    margen_pct: float | None
    margen_minimo_pct: float | None
    ventas_cop: int


class CausaLinea(BaseModel):
    episodio: str
    componente: str = Field(description='sku: todo el puente de los SKU de la causa; descuento_fuera_politica: exceso sobre el tope')
    aporte_pp: float
    parte: float = Field(description='Fracción de la caída que explica esta causa')
    alert_id: str | None = Field(default=None, description='Nulo para la causa que vigila el control de descuentos')


class LineaMargen(BaseModel):
    linea: str
    estado: Literal['normal', 'caida', 'bajo_minimo', 'sin_datos']
    margen_7d_pct: float | None
    base_8_ventanas_pct: float | None
    caida_pp: float | None
    desviacion_base_pp: float | None
    z: float | None = Field(description='Caída en desviaciones de la línea base; fuerza de la señal, no probabilidad')
    margen_28d_pct: float | None
    margen_proyectado_pct: float | None = Field(description='Precios y volumen de 28 días con los costos vigentes')
    margen_minimo_pct: float
    ventas_7d_cop: int
    margen_perdido_mes_cop: int
    parte_explicada: float | None
    residuo_pp: float | None = Field(description='Caída sin causa detectada; si no supera el umbral, la caída queda explicada')
    causas_explicacion: list[CausaLinea]
    explicada_por: str | None = Field(description='Alerta de la causa principal si las causas detectadas explican la caída')
    alert_id: str | None = Field(description='Alerta propia de la línea, si la caída no tiene causa detectada')
    serie: list[PuntoMargen]


class SkuRevision(BaseModel):
    sku: str
    linea: str | None
    costo_anterior_cop: float
    costo_nuevo_cop: float
    alza_pct: float
    lista_vigente_cop: float | None
    lista_revisada: bool
    margen_neto_antes_pct: float | None
    margen_neto_ahora_pct: float | None
    margen_minimo_pct: float | None
    margen_perdido_mes_cop: int
    lineas_bajo_costo_desde_alza: int


class RevisionPrecio(BaseModel):
    proveedor_id: str
    fecha_alza: date
    fecha_limite: date
    estado: Literal['en_plazo', 'vencida', 'revisada']
    dias_habiles_restantes: int
    alza_max_pct: float
    lineas: list[str]
    margen_perdido_mes_cop: int
    ventas_bajo_costo: int
    skus: list[SkuRevision]
    alert_id: str | None


class DerivaCosto(BaseModel):
    sku: str
    linea: str
    proveedor_id: str | None
    fecha_lista: date
    costo_referencia_cop: float
    costo_vigente_cop: float
    alza_acumulada_pct: float
    lista_vigente_cop: float
    margen_lista_pct: float | None
    margen_minimo_pct: float
    margen_perdido_mes_cop: int


class PrecioFueraLista(BaseModel):
    sku: str
    linea: str
    precio_unitario_cop: float
    lista_vigente_cop: float
    costo_unitario_cop: float
    lineas: int
    vendedores: str
    numero_vendedores: int
    lineas_bajo_costo: int
    fuga_cop: int
    fuga_mensual_cop: int
    desde: date
    hasta: date
    alert_id: str | None


class ControlMargen(BaseModel):
    fecha_corte: date
    politica: list[str]
    umbral_caida_pp: float
    umbral_alza_pct: float
    plazo_dias_habiles: int
    lineas: list[LineaMargen]
    revisiones: list[RevisionPrecio]
    deriva: list[DerivaCosto]
    precios_fuera_lista: list[PrecioFueraLista]
