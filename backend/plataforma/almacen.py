"""Estado en memoria de la API mientras no existan Vigía, Orquestador y base de datos.

ponytail: todo vive en memoria y se pierde al reiniciar; Plataforma lo reemplaza por Postgres
(alertas, bitácora y checkpointer de LangGraph) cuando los otros módulos publiquen datos reales.
"""

import asyncio
import hashlib
import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from contratos.alerta import Alerta, CambioEstado, EstadoAlerta, transicion_valida
from contratos.api import EventoBitacora
from contratos.consulta import ConsultaRegistrada
from contratos.paquete import DecisionHumana, DecisionPackage, TipoDecision

# CENTINELA_DATOS permite cargar otro archivo con el mismo formato (p. ej. herramientas/generar_datos_precios.py)
DATOS_EJEMPLO = Path(os.environ.get("CENTINELA_DATOS") or Path(__file__).with_name("datos_ejemplo.json"))
FECHA_INICIO = date(2025, 10, 1)
FECHA_FIN = date(2026, 9, 30)
HUELLA_INICIAL = "0" * 64


class TransicionInvalida(Exception):
    pass


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _huella(anterior: str, cuerpo: dict[str, Any]) -> str:
    return hashlib.sha256((anterior + json.dumps(cuerpo, sort_keys=True, default=str)).encode()).hexdigest()


class Almacen:
    def __init__(self) -> None:
        crudo = json.loads(DATOS_EJEMPLO.read_text(encoding="utf-8"))
        self.alertas = {a["alert_id"]: Alerta.model_validate(a) for a in crudo["alertas"]}
        self.paquetes = {p["alert_id"]: DecisionPackage.model_validate(p) for p in crudo["paquetes"]}
        self.consultas = {c["query_id"]: ConsultaRegistrada.model_validate(c) for c in crudo["consultas"]}
        self.fecha_simulada = date.fromisoformat(crudo["fecha_corte"])
        self.bitacora: list[EventoBitacora] = []
        self._suscriptores: set[asyncio.Queue] = set()

    # --- reloj
    def avanzar(self, dias: int) -> date:
        self.fecha_simulada = min(self.fecha_simulada + timedelta(days=dias), FECHA_FIN)
        self.registrar("reloj_avanzado", None, {"fecha_simulada": self.fecha_simulada.isoformat()})
        return self.fecha_simulada

    def reiniciar(self, dia: date | None) -> date:
        estado = Almacen()
        self.alertas, self.paquetes, self.consultas = estado.alertas, estado.paquetes, estado.consultas
        self.bitacora = []
        self.fecha_simulada = dia or estado.fecha_simulada
        self.registrar("simulacion_reiniciada", None, {"fecha_simulada": self.fecha_simulada.isoformat()})
        return self.fecha_simulada

    # --- alertas
    def cambiar_estado(self, alert_id: str, hacia: EstadoAlerta, actor: str) -> Alerta:
        alerta = self.alertas[alert_id]
        if not transicion_valida(alerta.estado, hacia):
            raise TransicionInvalida(f"No se puede pasar de {alerta.estado} a {hacia}")
        desde = alerta.estado
        alerta.estado = hacia
        alerta.historial_estados.append(CambioEstado(estado=hacia, actor=actor, en=_ahora()))
        self.registrar("cambio_estado", alert_id, {"desde": desde, "hacia": hacia, "actor": actor})
        self.publicar("alerta_estado", {"alert_id": alert_id, "desde": desde, "hacia": hacia})
        return alerta

    def decidir(self, alert_id: str, decision: DecisionHumana) -> Alerta:
        if self.alertas[alert_id].estado != EstadoAlerta.propuesta:
            raise TransicionInvalida("Solo se decide sobre alertas en estado propuesta")
        hacia = EstadoAlerta.rechazada if decision.decision == TipoDecision.rechazar else EstadoAlerta.aprobada
        alerta = self.cambiar_estado(alert_id, hacia, actor=decision.usuario)
        self.registrar("decision_humana", alert_id, decision.model_dump(mode="json"))
        return alerta

    # --- bitácora encadenada
    def registrar(self, tipo: str, alert_id: str | None, datos: dict[str, Any]) -> EventoBitacora:
        anterior = self.bitacora[-1].huella if self.bitacora else HUELLA_INICIAL
        cuerpo = {"secuencia": len(self.bitacora) + 1, "tipo": tipo, "alert_id": alert_id, "datos": datos, "en": _ahora()}
        evento = EventoBitacora(**cuerpo, huella_anterior=anterior, huella=_huella(anterior, cuerpo))
        self.bitacora.append(evento)
        return evento

    def bitacora_integra(self) -> bool:
        anterior = HUELLA_INICIAL
        for e in self.bitacora:
            cuerpo = e.model_dump(exclude={"huella_anterior", "huella"})
            if e.huella_anterior != anterior or e.huella != _huella(anterior, cuerpo):
                return False
            anterior = e.huella
        return True

    # --- eventos en vivo
    def suscribir(self) -> asyncio.Queue:
        cola: asyncio.Queue = asyncio.Queue(maxsize=100)
        self._suscriptores.add(cola)
        return cola

    def desuscribir(self, cola: asyncio.Queue) -> None:
        self._suscriptores.discard(cola)

    def publicar(self, evento: str, datos: dict[str, Any]) -> None:
        for cola in list(self._suscriptores):
            try:
                cola.put_nowait((evento, datos))
            except asyncio.QueueFull:
                self._suscriptores.discard(cola)
