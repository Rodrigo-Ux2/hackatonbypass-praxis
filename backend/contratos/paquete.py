"""Contrato Decision Package y decisión humana (plan, sección 6.2). Lo produce el Orquestador."""

from datetime import date, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, model_validator

from contratos.alerta import Confianza, NivelConfianza

VERSION_PAQUETE = "2.0"


class Causa(BaseModel):
    texto: str
    confianza: Confianza
    query_ids: list[str] = Field(min_length=1)
    estado: str = "hipotesis"


class Afirmacion(BaseModel):
    texto: str
    valores: list[float] = Field(description="Cifras citadas en el texto, verificadas contra la consulta")
    query_id: str
    referencias: list['ReferenciaMetrica'] = []


class ReferenciaMetrica(BaseModel):
    columna: str
    fila: int = Field(ge=0)
    valor: float
    unidad: str
    entidad: str
    fecha_corte: date


class PoliticaAplicable(BaseModel):
    codigo: str
    seccion: str
    extracto: str
    chunk_id: str
    marcado_sospechoso: bool = False
    version: str = "3"
    vigente_desde: date = date(2026, 1, 1)
    documento_hash: str | None = None


class ImpactoEsperado(BaseModel):
    monto_cop: int | None = Field(default=None, ge=0, description="Nulo significa no cuantificado, nunca cero implícito")
    formula_id: str
    supuestos: list[str] = []
    query_ids: list[str] = Field(min_length=1)
    naturaleza: str = "escenario_condicional"
    horizonte_dias: int | None = None


class PasoAccion(BaseModel):
    paso_id: str
    tipo: str
    descripcion: str
    responsable: str
    depende_de: list[str] = []


class Alternativa(BaseModel):
    accion_id: str
    descripcion: str
    parametros: dict[str, Any] = {}
    impacto_esperado: ImpactoEsperado
    permitida_por: str = Field(description="Regla del catálogo que habilita la acción")
    responsable: str
    riesgos: list[str] = []
    pasos: list[PasoAccion] = []
    roles_permitidos: list[str] = []
    restricciones: list[str] = []
    componentes: list[str] = []
    consecuencias: dict[str, str] = {}


class ProveedorDecisor(StrEnum):
    jev = "jev"
    alternativa = "alternativa"


class Urgencia(StrEnum):
    alta = "alta"
    media = "media"
    baja = "baja"


class Probabilidad(BaseModel):
    valor: bool
    probabilidad: float = Field(ge=0, le=1)


class Decisor(BaseModel):
    proveedor: ProveedorDecisor
    accion_id: str
    probabilidad: float = Field(ge=0, le=1)
    cumple_politica: Probabilidad
    evidencia_suficiente: Probabilidad
    urgencia: Urgencia
    confidence: float | None = Field(default=None, ge=0, le=1)
    probabilidades: dict[str, float] = {}
    modelo: str | None = None
    motivo_fallback: str | None = None
    calibrado_en_dominio: bool = False


class ConfianzaGlobal(BaseModel):
    valor: float | None = Field(default=None, ge=0, le=1)
    nivel: NivelConfianza


class Recomendacion(BaseModel):
    estratega_accion_id: str
    decisor: Decisor | None = Field(default=None, description="Vacío mientras el decisor no haya respondido")
    discrepancia: bool
    confianza_global: ConfianzaGlobal


class ResultadoVerificacion(StrEnum):
    ok = "ok"
    evidencia_insuficiente = "evidencia_insuficiente"


class Verificacion(BaseModel):
    cifras_verificadas: int = Field(ge=0)
    cifras_no_verificadas: list[str] = []
    resultado: ResultadoVerificacion


class Trazas(BaseModel):
    trace_id: str
    modelos: list[str]
    prompt_version: str
    tokens: int = Field(ge=0)
    costo_usd: float = Field(ge=0)


class RechazoPrevio(BaseModel):
    alert_id: str
    motivo: str
    decidido_en: datetime


class EvaluacionBeneficio(BaseModel):
    """Juicio del Analista sobre si una práctica fuera de política trajo beneficio. Es contexto, no dictamen."""
    clasificacion: str = Field(description="solo_mala_practica, beneficio_aparente o no_concluyente")
    justificacion: str
    query_ids: list[str] = Field(min_length=1)
    modifica_resultado: bool = Field(default=False, description="Siempre falso: la política fija resultado y medidas")
    alcance: str = ("Justificación para el gerente. No cambia el resultado del control ni las medidas que exige "
                    "la política; una comparación con pares no prueba que el descuento causara las ventas.")


class EvaluacionOpcion(BaseModel):
    accion_id: str
    probabilidad_exito: float = Field(ge=0, le=1, description="Probabilidad de que la opción resuelva el caso a tiempo")
    probabilidad_riesgo: float = Field(ge=0, le=1, description="Probabilidad de un riesgo material para el negocio")


class EvaluacionOpciones(BaseModel):
    """Juicio del evaluador (JEV o respaldo) sobre el peligro del caso y cada opción. No está calibrado."""
    proveedor: ProveedorDecisor
    modelo: str | None = None
    probabilidad_peligro: float | None = Field(default=None, ge=0, le=1)
    opciones: list[EvaluacionOpcion] = []
    calibrado_en_dominio: bool = False
    alcance: str = ("Probabilidades del evaluador sobre la evidencia calculada; no están calibradas con resultados de "
                    "la empresa ni sustituyen las cifras de riesgo-beneficio de cada opción.")


class DecisionPackage(BaseModel):
    version_schema: str = VERSION_PAQUETE
    alert_id: str
    version_paquete: int = Field(default=1, ge=1)
    resumen: str = Field(description="Nivel 1: una frase en lenguaje de negocio")
    que_paso: str
    causa: Causa
    afirmaciones: list[Afirmacion] = Field(min_length=1)
    politica_aplicable: list[PoliticaAplicable] = []
    alternativas: list[Alternativa] = Field(min_length=1, max_length=3)
    recomendacion: Recomendacion
    riesgos_y_supuestos: list[str]
    memoria_aplicada: list[RechazoPrevio] = []
    verificacion: Verificacion
    trazas: Trazas | None = Field(default=None, description="Vacío en datos de ejemplo sin modelo")
    creado_en: datetime
    evidencia_faltante: list[str] = []
    alertas_relacionadas: list[str] = []
    fecha_corte: date | None = None
    data_version: str | None = None
    policy_version: str = "kit-3"
    evaluacion_beneficio: EvaluacionBeneficio | None = None
    evaluacion_opciones: EvaluacionOpciones | None = None

    @model_validator(mode="after")
    def _recomendacion_en_alternativas(self) -> "DecisionPackage":
        ids = {a.accion_id for a in self.alternativas}
        if self.recomendacion.estratega_accion_id not in ids:
            raise ValueError("estratega_accion_id debe ser una de las alternativas")
        return self


class TipoDecision(StrEnum):
    aprobar = "aprobar"
    editar = "editar"
    rechazar = "rechazar"


class DecisionHumana(BaseModel):
    decision: TipoDecision
    accion_id: str | None = None
    parametros: dict[str, Any] | None = None
    motivo: str | None = None
    usuario: str = Field(min_length=1)
    rol: str = Field(min_length=1)
    version_paquete: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _campos_por_decision(self) -> "DecisionHumana":
        if self.decision in (TipoDecision.aprobar, TipoDecision.editar) and not self.accion_id:
            raise ValueError("aprobar o editar requiere accion_id")
        if self.decision == TipoDecision.editar and not self.parametros:
            raise ValueError("editar requiere parametros")
        if self.decision == TipoDecision.rechazar and len((self.motivo or "").strip()) < 10:
            raise ValueError("rechazar requiere un motivo de al menos una frase")
        return self
