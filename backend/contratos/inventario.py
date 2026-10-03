"""Contrato independiente de alertas: planificación mensual, en unidades físicas."""
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field


class ReajusteOrden(BaseModel):
    oc_id: str
    sku: str
    bodega_id: str
    proveedor_id: str
    fecha_esperada: date
    accion: Literal['mantener', 'aumentar', 'reducir', 'cancelar']
    cantidad_actual: int = Field(ge=0)
    cantidad_recomendada: int = Field(ge=0)
    diferencia_unidades: int
    motivo: str


class MesInventario(BaseModel):
    mes: str
    inicio: date
    fin: date
    periodo_parcial: bool
    demanda_pronosticada: float = Field(ge=0)
    demanda_planificada_unidades: int = Field(ge=0)
    metodo: str
    inventario_actual: float = Field(ge=0)
    inventario_inicial_proyectado: float = Field(ge=0)
    ordenes_pendientes: int = Field(ge=0)
    dias_stock_seguridad: int = Field(ge=0)
    stock_seguridad: int = Field(ge=0)
    necesidad_neta_unidades: float
    cantidad_recomendada_a_comprar: int = Field(ge=0)
    cantidad_orden_nueva: int = Field(ge=0)
    cantidad_total_a_recibir_recomendada: int = Field(ge=0)
    inventario_final_proyectado: float = Field(ge=0)
    reajustes_ordenes: list[ReajusteOrden]
    advertencias: list[str]


class PlanSkuBodega(BaseModel):
    sku: str
    bodega_id: str
    clase_abc: str
    fuente_clase_abc: str
    inventario_actual: float = Field(ge=0)
    ordenes_pendientes_total: int = Field(ge=0)
    ordenes_retrasadas_unidades: int = Field(ge=0)
    meses: list[MesInventario]
    ordenes_fuera_plan: list[ReajusteOrden]


class FilaAbastecimiento(BaseModel):
    sku: str
    bodega_id: str
    linea: str | None
    clase_abc: str
    proveedor_id: str | None
    estado: Literal['critico', 'en_peligro', 'oc_retrasada', 'bajo_minimo']
    existencia: float
    demanda_30d: float
    cobertura_dias: float | None
    cobertura_minima_dias: int
    pendientes_despacho_unidades: int
    demanda_diaria_proyectada: float
    metodo_demanda: Literal['lightgbm', 'promedio_salidas_30d']
    dias_hasta_quiebre: float | None
    fecha_quiebre_estimada: date | None
    ocs_vencidas: int
    oc_vencida: str | None
    oc_vencida_proveedor: str | None
    oc_vencida_fecha_esperada: date | None
    oc_vencida_unidades: int
    proxima_llegada: date | None
    proxima_llegada_unidades: int
    dias_sin_stock_sin_accion: int
    ventas_en_riesgo_cop: int
    margen_en_riesgo_cop: int
    cantidad_recomendada_ml: int | None
    alert_id: str | None = None
    bandeja: str | None = None


class ControlAbastecimiento(BaseModel):
    fecha_corte: date
    politica: list[str]
    coberturas: dict[str, int]
    horizonte_dias: int
    modelo_entrenado_hasta: str | None = Field(description='Modelo LightGBM usado para la demanda; nulo si se usó el promedio de 30 días')
    filas: list[FilaAbastecimiento]


class PlanInventario(BaseModel):
    version: str = '1.0'
    fecha_corte: date
    objetivo_demanda: str
    modelo_entrenado_hasta: date
    meses_solicitados: int
    politica_cobertura: dict[str, int]
    evaluacion_proveedores_aplicada: bool = False
    contexto_proveedores: list[dict[str, Any]]
    validacion_modelo: dict[str, Any]
    advertencias: list[str]
    resultados: list[PlanSkuBodega]
