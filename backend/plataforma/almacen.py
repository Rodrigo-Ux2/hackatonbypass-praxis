"""Estado en memoria de la API mientras no exista base de datos de aplicación.

ponytail: todo vive en memoria y se pierde al reiniciar; Plataforma lo reemplaza por Postgres
(alertas, bitácora, memoria, sandbox y checkpointer de LangGraph) en un solo cambio.
"""

import asyncio
import hashlib
import json
import re
import threading
from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from contratos.alerta import Alerta, CambioEstado, EstadoAlerta, transicion_valida
from contratos.api import EventoBitacora
from contratos.consulta import ConsultaRegistrada
from contratos.paquete import DecisionHumana, DecisionPackage, RechazoPrevio, TipoDecision
from vigia.deteccion import Deteccion

DATOS_EJEMPLO = Path(__file__).with_name("datos_ejemplo.json")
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
        # El grafo corre en otro hilo: el candado protege estados y la cadena de huellas.
        self._candado = threading.RLock()
        self._suscriptores: dict[asyncio.Queue, asyncio.AbstractEventLoop] = {}
        self._cargar()

    def _cargar(self) -> None:
        crudo = json.loads(DATOS_EJEMPLO.read_text(encoding="utf-8"))
        self.alertas = {a["alert_id"]: Alerta.model_validate(a) for a in crudo["alertas"]}
        self.paquetes = {p["alert_id"]: DecisionPackage.model_validate(p) for p in crudo["paquetes"]}
        self.consultas = {c["query_id"]: ConsultaRegistrada.model_validate(c) for c in crudo["consultas"]}
        self.fecha_simulada = date.fromisoformat(crudo["fecha_corte"])
        self.bitacora: list[EventoBitacora] = []
        # Memoria de decisiones: motivos de rechazo por "tipo:entidad".
        self.memoria: dict[str, list[RechazoPrevio]] = {}
        # Acciones ejecutadas en sandbox, por clave de idempotencia "alerta:accion".
        self.sandbox: dict[str, dict[str, Any]] = {}

    # --- reloj
    def avanzar(self, dias: int, vigia: Callable[[date], list[Deteccion]] | None = None) -> tuple[date, list[Alerta]]:
        """Atómico: si el Vigía falla, el reloj no se mueve. Con varios días se detecta una vez, en el día final."""
        with self._candado:
            nueva = min(self.fecha_simulada + timedelta(days=dias), FECHA_FIN)
            detecciones = vigia(nueva) if vigia is not None and nueva != self.fecha_simulada else []
            self.fecha_simulada = nueva
            self.registrar("reloj_avanzado", None, {"fecha_simulada": nueva.isoformat()})
            creadas = [alerta for d in detecciones if (alerta := self._agregar(d)) is not None]
        for alerta in creadas:
            self.publicar("alerta_creada", {"alert_id": alerta.alert_id, "tipo": alerta.tipo,
                                            "titulo": alerta.titulo, "severidad": alerta.severidad})
        return nueva, creadas

    def reiniciar(self, dia: date | None) -> date:
        """Con un día inicial se descartan las alertas de ejemplo posteriores: ese día todavía no existían."""
        with self._candado:
            self._cargar()
            if dia:
                self.fecha_simulada = dia
                futuras = [a for a in self.alertas.values() if a.fecha_simulada > dia]
                for alerta in futuras:
                    del self.alertas[alerta.alert_id]
                    self.paquetes.pop(alerta.alert_id, None)
            self.registrar("simulacion_reiniciada", None, {"fecha_simulada": self.fecha_simulada.isoformat()})
            return self.fecha_simulada

    # --- alertas
    def _agregar(self, deteccion: Deteccion) -> Alerta | None:
        # ponytail: una alerta por causa en cada simulación, aunque se haya rechazado; reabrirla cuando el problema
        # vuelva tras resolverse llega con la verificación de resultado.
        if any(a.tipo == deteccion.tipo and a.clave_causa == deteccion.clave_causa for a in self.alertas.values()):
            return None
        numeros = [int(m[1]) for a in self.alertas if (m := re.fullmatch(r"A-(\d+)", a))]
        alerta = deteccion.armar(f"A-{max(numeros, default=0) + 1:04d}")
        for consulta in deteccion.consultas:
            self.consultas[consulta.query_id] = consulta
        self.alertas[alerta.alert_id] = alerta
        self.registrar("alerta_creada", alerta.alert_id, {
            "tipo": alerta.tipo, "clave_causa": alerta.clave_causa, "detector": alerta.detector.model_dump()})
        return alerta

    def cambiar_estado(self, alert_id: str, hacia: EstadoAlerta, actor: str) -> Alerta:
        with self._candado:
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
        with self._candado:
            if self.alertas[alert_id].estado != EstadoAlerta.propuesta:
                raise TransicionInvalida("Solo se decide sobre alertas en estado propuesta")
            hacia = EstadoAlerta.rechazada if decision.decision == TipoDecision.rechazar else EstadoAlerta.aprobada
            alerta = self.cambiar_estado(alert_id, hacia, actor=decision.usuario)
            self.registrar("decision_humana", alert_id, decision.model_dump(mode="json"))
            return alerta

    # --- memoria de decisiones
    @staticmethod
    def _clave_memoria(alerta: Alerta) -> str:
        return f"{alerta.tipo}:{alerta.entidad.entidad_id}"

    def recordar_rechazo(self, alerta: Alerta, motivo: str) -> None:
        with self._candado:
            previo = RechazoPrevio(alert_id=alerta.alert_id, motivo=motivo, decidido_en=_ahora())
            self.memoria.setdefault(self._clave_memoria(alerta), []).append(previo)

    def rechazos(self, alerta: Alerta) -> list[RechazoPrevio]:
        return list(self.memoria.get(self._clave_memoria(alerta), []))

    # --- bitácora encadenada
    def registrar(self, tipo: str, alert_id: str | None, datos: dict[str, Any]) -> EventoBitacora:
        with self._candado:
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
        self._suscriptores[cola] = asyncio.get_running_loop()
        return cola

    def desuscribir(self, cola: asyncio.Queue) -> None:
        self._suscriptores.pop(cola, None)

    def publicar(self, evento: str, datos: dict[str, Any]) -> None:
        # Puede llamarse desde el hilo del grafo: cada cola se alimenta dentro de su propio event loop.
        for cola, loop in list(self._suscriptores.items()):
            try:
                loop.call_soon_threadsafe(self._encolar, cola, (evento, datos))
            except RuntimeError:
                self.desuscribir(cola)

    def _encolar(self, cola: asyncio.Queue, item: tuple[str, dict[str, Any]]) -> None:
        try:
            cola.put_nowait(item)
        except asyncio.QueueFull:
            self.desuscribir(cola)
