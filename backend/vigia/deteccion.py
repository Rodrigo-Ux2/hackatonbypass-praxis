"""Lo que entrega un detector: la causa para deduplicar, la evidencia y cómo armar la alerta con el id asignado."""

from collections.abc import Callable
from dataclasses import dataclass

from contratos.alerta import Alerta, TipoAlerta
from contratos.consulta import ConsultaRegistrada


@dataclass(frozen=True)
class Deteccion:
    tipo: TipoAlerta
    clave_causa: str
    consultas: list[ConsultaRegistrada]
    armar: Callable[[str], Alerta]
