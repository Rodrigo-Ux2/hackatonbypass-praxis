"""Artefactos sandbox observables; aprobar no equivale a realizar una tarea."""
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict


class ArtefactoSandbox(BaseModel):
    model_config = ConfigDict(extra='allow')
    tipo: str
    paso_id: str | None = None
    responsable: str | None = None
    descripcion: str | None = None
    depende_de: list[str] = []
    estado: Literal['borrador', 'realizada', 'fallida'] = 'borrador'
    nota: str | None = None
    vence: str | None = None
    resultado: str | None = None
    fecha_realizacion: str | None = None
    usuario: str | None = None
    oferta: dict[str, Any] | None = None


class EjecucionSandbox(BaseModel):
    clave: str
    accion_id: str
    alert_id: str | None = None
    fecha_simulada: str | None = None
    version_paquete: int | None = None
    aprobado_por: str | None = None
    rol_aprobador: str | None = None
    parametros: dict[str, Any] = {}
    artefactos: list[ArtefactoSandbox]
    ejecutado_en: str
