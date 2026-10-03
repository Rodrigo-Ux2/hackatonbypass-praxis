"""Orquestador: dispara y reanuda el grafo de cada alerta y convierte cada falla en un estado del contrato."""

import logging
import os
import uuid
from collections.abc import Callable
from typing import Any

import psycopg
from langgraph.types import Command

from agentes import ejecutor
from agentes.consultas import conectar
from agentes.errores import FalloAgente
from agentes.escenarios import ESCENARIOS, Escenario
from agentes.grafo import Dependencias, crear_grafo
from agentes.modelos import ClaudeAnthropic, ClienteClaude
from contratos.alerta import Alerta, EstadoAlerta
from contratos.consulta import ConsultaRegistrada
from contratos.paquete import DecisionHumana, TipoDecision
from plataforma.almacen import Almacen

log = logging.getLogger("centinela.orquestador")
Evidencia = Callable[[Alerta, Escenario], list[ConsultaRegistrada]]


def evidencia_postgres(url: str) -> Evidencia:
    def evidencia(alerta: Alerta, escenario: Escenario) -> list[ConsultaRegistrada]:
        try:
            with conectar(url) as conexion:
                return escenario.consultas(conexion, alerta)
        except psycopg.Error as error:
            raise FalloAgente("datos_no_disponibles",
                              f"No se pudo consultar la base de datos ({error.__class__.__name__})") from error
    return evidencia


class Orquestador:
    def __init__(self, claude: ClienteClaude, almacen: Almacen, evidencia: Evidencia) -> None:
        self._almacen = almacen
        self._grafo = crear_grafo(Dependencias(claude=claude, almacen=almacen, evidencia=evidencia))
        self._hilos: dict[str, str] = {}

    def soporta(self, alerta: Alerta) -> bool:
        return alerta.tipo in ESCENARIOS

    def analizar(self, alert_id: str) -> None:
        # Un hilo nuevo por análisis: un reintento desde `error` no hereda estado del intento anterior.
        hilo = f"{alert_id}-{uuid.uuid4().hex[:8]}"
        self._hilos[alert_id] = hilo
        self._correr(alert_id, {"alert_id": alert_id, "hilo": hilo})

    def en_pausa(self, alert_id: str) -> bool:
        hilo = self._hilos.get(alert_id)
        return hilo is not None and self._grafo.get_state(self._config(hilo)).next == ("aprobacion",)

    def validar_decision(self, alert_id: str, decision: DecisionHumana) -> None:
        if decision.decision == TipoDecision.rechazar or not decision.parametros:
            return
        paquete = self._almacen.paquetes[alert_id]
        alternativa = next((a for a in paquete.alternativas if a.accion_id == decision.accion_id), None)
        if alternativa is not None:
            ejecutor.validar(alternativa, decision.parametros)

    def reanudar(self, alert_id: str, decision: DecisionHumana) -> None:
        self._correr(alert_id, Command(resume=decision.model_dump(mode="json")))

    def reiniciar(self) -> None:
        self._hilos.clear()

    @staticmethod
    def _config(hilo: str) -> dict[str, Any]:
        return {"configurable": {"thread_id": hilo}}

    def _correr(self, alert_id: str, entrada: Any) -> None:
        try:
            self._grafo.invoke(entrada, self._config(self._hilos[alert_id]))
        except FalloAgente as fallo:
            self._fallar(alert_id, fallo.codigo, fallo.mensaje)
        except Exception as error:  # nunca se traga: queda en estado, bitácora y log
            log.exception("Fallo inesperado del grafo de %s", alert_id)
            self._fallar(alert_id, "error_interno", repr(error))

    def _fallar(self, alert_id: str, codigo: str, mensaje: str) -> None:
        self._almacen.registrar("error_agente", alert_id, {"codigo": codigo, "mensaje": mensaje})
        self._almacen.cambiar_estado(alert_id, EstadoAlerta.error, "orquestador")


def crear_orquestador(almacen: Almacen) -> Orquestador | None:
    """Sin clave de Claude o sin base de datos no hay orquestador; la API responde 503 al pedir un análisis."""
    url = os.environ.get("DATABASE_URL")
    if not os.environ.get("ANTHROPIC_API_KEY") or not url:
        return None
    return Orquestador(ClaudeAnthropic(), almacen, evidencia_postgres(url))
