"""Vigía: detección determinística sobre las vistas al día simulado (plan, sección 8; ADR-01)."""

import os
from collections.abc import Callable
from datetime import date

import psycopg

from agentes.consultas import conectar
from contratos.alerta import TipoAlerta
from vigia.deteccion import Deteccion
from vigia.mora import detectar_mora

DETECTORES = {TipoAlerta.mora_creciente: detectar_mora}

Vigia = Callable[[date], list[Deteccion]]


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


def crear_vigia() -> Vigia | None:
    """Sin base de datos no hay Vigía: el reloj avanza sin detectar."""
    url = os.environ.get("DATABASE_URL")
    return vigia_postgres(url) if url else None
