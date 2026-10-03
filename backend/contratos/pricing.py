"""Simulación de nuevo costo. Precios netos unitarios y ganancias brutas en COP."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class SolicitudPricing(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    sku: str = Field(min_length=1,max_length=32)
    nuevo_costo: float = Field(gt=0)
    fecha_corte: date
    horizonte_dias: int = Field(default=28,ge=1,le=90)
    aumento_max_pct: float = Field(default=30,ge=0,le=100)
    puntos_grid: int = Field(default=31,ge=3,le=101)
    elasticidad_referencia: float = Field(default=2.0,ge=0,le=6,
        description='Elasticidad precio (positiva) que se asume donde los datos no muestran el precio simulado')


class EscenarioPrecio(BaseModel):
    precio: float
    margen_pct: float
    demanda_modelo: float = Field(description='Salida directa de CatBoost; plana fuera del rango observado')
    demanda_estimada: float
    ganancia_esperada: float
    cumple_margen: bool
    mantiene_ganancia: bool
    extrapolado: bool


class CurvaDemanda(BaseModel):
    precio_min_observado: float
    precio_max_observado: float
    variacion_precio_historica_pct: float
    elasticidad_modelo: float | None
    elasticidad_referencia: float
    elasticidad_usada: float
    peso_datos: float = Field(ge=0,le=1,description='Parte de la elasticidad usada que proviene del modelo')
    ajuste_monotonia: bool


class ConfianzaPricing(BaseModel):
    nivel: Literal['baja','media','alta']
    indicador: float = Field(ge=0,le=1)
    naturaleza: str = 'heuristica_no_calibrada_no_es_probabilidad_de_exito'
    motivos: list[str]


class ResultadoPricing(BaseModel):
    version_schema: str = '1.0'
    sku: str
    fecha_corte: date
    horizonte_dias: int
    modelo_id: str
    datos_sha256: str
    precio_actual: float
    precio_lista_actual: float
    costo_anterior: float
    nuevo_costo: float
    precio_recomendado: float | None = Field(description='Solo si el estado es VIABLE')
    precio_lista_sugerido: float | None
    precio_mejor_evaluado: float | None = Field(description='Precio admisible de mayor ganancia; lo describen '
        'porcentaje_aumento, demanda_estimada y ganancia_estimada')
    porcentaje_aumento: float | None
    precio_minimo_viable: float | None = Field(description='Menor precio evaluado que cumple margen y ganancia histórica')
    aumento_minimo_viable_pct: float | None
    demanda_actual: float = Field(description='Demanda del horizonte al ritmo de los días con stock de los últimos 28')
    unidades_vendidas_28d: float
    demanda_modelo_precio_actual: float
    demanda_estimada: float | None
    caida_demanda_pct: float | None
    ganancia_actual: float
    ganancia_sin_ajuste: float
    ganancia_estimada: float | None
    margen_actual_pct: float
    margen_con_nuevo_costo_pct: float
    margen_minimo_pct: float
    caida_margen_pp: float
    deterioro_margen: bool
    precio_minimo_margen: float
    stock_actual: float
    cobertura_dias: float | None
    dias_censurados_stock: int
    curva: CurvaDemanda
    estado: Literal['VIABLE','INVIABLE']
    motivo: str
    confianza: ConfianzaPricing
    advertencias: list[str]
    escenarios: list[EscenarioPrecio]
    supuestos: list[str]
    consulta_id: str | None = None
