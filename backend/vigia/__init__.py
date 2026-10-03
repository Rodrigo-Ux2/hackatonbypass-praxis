"""Vigía: detección determinística sobre las vistas al día simulado (plan, sección 8; ADR-01)."""

import os
from collections.abc import Callable
from datetime import date

import psycopg

from agentes.consultas import conectar
from contratos.alerta import Alerta, TipoAlerta
from vigia.cartera import detectar_cartera
from vigia.deteccion import Deteccion
from vigia.mora import detectar_mora
from vigia.resultados import VERIFICADORES, Revision

# El orden importa: la alerta de tendencia se crea antes de que los detectores de cartera se supriman o fusionen en ella.
DETECTORES = {TipoAlerta.mora_creciente: detectar_mora, TipoAlerta.cartera_vencida: detectar_cartera}

Vigia = Callable[[date], list[Deteccion]]
# Verificación de resultado de una alerta ejecutada a un horizonte; None si su tipo todavía no tiene verificador.
Monitor = Callable[[Alerta, date, int], Revision | None]


class DatosNoDisponibles(Exception):
    pass


def vigia_postgres(url: str) -> Vigia:
    def revisar(corte: date) -> list[Deteccion]:
        try:
            with conectar(url) as conexion:
                return [d for detectar in DETECTORES.values() for d in detectar(conexion, corte)]
        except psycopg.Error as error:
            raise DatosNoDisponibles(f"No se pudo consultar la base de datos ({error.__class__.__name__})") from error
    return revisar


def monitor_postgres(url: str) -> Monitor:
    def verificar(alerta: Alerta, ejecucion: date, horizonte: int) -> Revision | None:
        verificador = VERIFICADORES.get(alerta.tipo)
        if verificador is None:
            return None
        try:
            with conectar(url) as conexion:
                return verificador(conexion, alerta, ejecucion, horizonte)
        except psycopg.Error as error:
            raise DatosNoDisponibles(f"No se pudo consultar la base de datos ({error.__class__.__name__})") from error
    return verificar


def crear_vigia() -> Vigia | None:
    """Sin base de datos no hay Vigía: el reloj avanza sin detectar."""
    url = os.environ.get("DATABASE_URL")
    return vigia_postgres(url) if url else None


def crear_monitor() -> Monitor | None:
    """Sin base de datos no hay verificación de resultado: las alertas ejecutadas quedan en ese estado."""
    url = os.environ.get("DATABASE_URL")
    return monitor_postgres(url) if url else None
