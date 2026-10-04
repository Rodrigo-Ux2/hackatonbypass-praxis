"""Punto único de llamada a Claude: salida estructurada, rechazos, respaldo del servidor y costo."""

from dataclasses import dataclass
from collections.abc import Callable
from typing import Any, Generic, Protocol, TypeVar

import anthropic
import pydantic

from agentes.errores import FalloAgente

MODELO_RAZONAR = "claude-sonnet-5-5"
MODELO_RAPIDO = "claude-haiku-4-5"
MODELO_INFORME = "claude-opus-5-5"  # informes en lenguaje natural para el gerente
# USD por millón de tokens (entrada, salida), tarifas públicas de la API.
PRECIOS = {MODELO_RAZONAR: (2.0, 10.0), MODELO_RAPIDO: (1.0, 5.0), MODELO_INFORME: (4.0, 20.0)}
# Respaldo del servidor ante rechazos de seguridad (Sonnet 5.5 y Opus 5.5); en Sonnet 5.5 se admite solo la forma "default".
RESPALDO: dict[str, Any] = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}

T = TypeVar("T", bound=pydantic.BaseModel)


@dataclass(frozen=True)
class Respuesta(Generic[T]):
    datos: T
    modelo: str
    tokens_entrada: int
    tokens_salida: int
    costo_usd: float


class ClienteClaude(Protocol):
    def estructurado(self, *, modelo: str, sistema: str, mensajes: list[dict[str, Any]],
                     esquema: type[T], max_tokens: int = 16000) -> Respuesta[T]: ...


def costo(modelo: str, entrada: int, salida: int) -> float:
    precio_entrada, precio_salida = PRECIOS.get(modelo, PRECIOS[MODELO_RAZONAR])
    return round((entrada * precio_entrada + salida * precio_salida) / 1_000_000, 6)


class ClaudeAnthropic:
    def __init__(self, cliente: Any = None, registrar_uso: Callable[[dict], None] | None = None) -> None:
        # max_retries reintenta conexión, 408, 409, 429 y 5xx con espera exponencial.
        self._cliente = cliente or anthropic.Anthropic(max_retries=2, timeout=120.0)
        self._registrar_uso = registrar_uso

    def con_registro(self, registrar_uso: Callable[[dict], None]) -> 'ClaudeAnthropic':
        return ClaudeAnthropic(cliente=self._cliente, registrar_uso=registrar_uso)

    def estructurado(self, *, modelo: str, sistema: str, mensajes: list[dict[str, Any]],
                     esquema: type[T], max_tokens: int = 16000) -> Respuesta[T]:
        extra = RESPALDO if modelo in (MODELO_RAZONAR, MODELO_INFORME) else {}
        try:
            respuesta = self._cliente.beta.messages.parse(
                model=modelo, max_tokens=max_tokens, system=sistema, messages=mensajes,
                output_format=esquema, **extra)
        except pydantic.ValidationError as error:
            raise FalloAgente("respuesta_invalida",
                              f"La respuesta no cumple el esquema ({error.error_count()} errores)") from error
        except anthropic.APIConnectionError as error:
            raise FalloAgente("modelo_no_disponible", "No hubo conexión con la API de Claude") from error
        except anthropic.APIStatusError as error:
            raise FalloAgente("modelo_no_disponible", f"La API de Claude respondió {error.status_code}") from error

        uso = respuesta.usage
        if self._registrar_uso:
            cache = (getattr(uso, 'cache_creation_input_tokens', 0) or 0) + (getattr(uso, 'cache_read_input_tokens', 0) or 0)
            self._registrar_uso({'proveedor': 'claude', 'modelo': respuesta.model,
                'tokens_entrada': uso.input_tokens + cache, 'tokens_salida': uso.output_tokens,
                'costo_usd': costo(respuesta.model, uso.input_tokens, uso.output_tokens)
                    if respuesta.model in PRECIOS and not cache else None})
        if respuesta.stop_reason == "refusal":
            categoria = respuesta.stop_details.category if respuesta.stop_details else None
            raise FalloAgente("rechazo_del_modelo", f"El modelo declinó la solicitud (categoría: {categoria})")
        if respuesta.stop_reason == "max_tokens" or respuesta.parsed_output is None:
            raise FalloAgente("respuesta_invalida", f"Respuesta incompleta (stop_reason={respuesta.stop_reason})")
        uso = respuesta.usage
        return Respuesta(datos=respuesta.parsed_output, modelo=respuesta.model,
                         tokens_entrada=uso.input_tokens, tokens_salida=uso.output_tokens,
                         costo_usd=costo(respuesta.model, uso.input_tokens, uso.output_tokens))
