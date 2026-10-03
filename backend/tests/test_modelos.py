from types import SimpleNamespace

import anthropic
import httpx2
import pydantic
import pytest

from agentes.errores import FalloAgente
from agentes.modelos import MODELO_RAPIDO, MODELO_RAZONAR, ClaudeAnthropic


class Esquema(pydantic.BaseModel):
    texto: str


class _Mensajes:
    def __init__(self, resultado):
        self.resultado, self.kwargs = resultado, None

    def parse(self, **kwargs):
        self.kwargs = kwargs
        if isinstance(self.resultado, Exception):
            raise self.resultado
        return self.resultado


def _claude(resultado):
    mensajes = _Mensajes(resultado)
    return ClaudeAnthropic(cliente=SimpleNamespace(beta=SimpleNamespace(messages=mensajes))), mensajes


def _respuesta(stop="end_turn", parsed=Esquema(texto="ok"), detalles=None, modelo=MODELO_RAZONAR):
    return SimpleNamespace(stop_reason=stop, stop_details=detalles, parsed_output=parsed, model=modelo,
                           usage=SimpleNamespace(input_tokens=1000, output_tokens=500))


def _llamar(claude, modelo=MODELO_RAZONAR):
    return claude.estructurado(modelo=modelo, sistema="s", mensajes=[{"role": "user", "content": "x"}], esquema=Esquema)


def test_respuesta_valida_trae_datos_y_costo():
    claude, _ = _claude(_respuesta())
    r = _llamar(claude)
    assert r.datos == Esquema(texto="ok") and r.tokens_entrada == 1000
    assert r.costo_usd == pytest.approx((1000 * 2 + 500 * 10) / 1_000_000)


def test_sonnet_lleva_respaldo_y_haiku_no():
    claude, mensajes = _claude(_respuesta())
    _llamar(claude)
    assert mensajes.kwargs["fallbacks"] == "default"
    assert mensajes.kwargs["betas"] == ["server-side-fallback-2026-07-01"]
    claude, mensajes = _claude(_respuesta(modelo=MODELO_RAPIDO))
    _llamar(claude, MODELO_RAPIDO)
    assert "fallbacks" not in mensajes.kwargs and mensajes.kwargs["output_format"] is Esquema


def test_rechazo_del_modelo():
    claude, _ = _claude(_respuesta(stop="refusal", parsed=None, detalles=SimpleNamespace(category="cyber")))
    with pytest.raises(FalloAgente) as fallo:
        _llamar(claude)
    assert fallo.value.codigo == "rechazo_del_modelo" and "cyber" in fallo.value.mensaje


def test_respuesta_cortada_es_invalida():
    claude, _ = _claude(_respuesta(stop="max_tokens", parsed=None))
    with pytest.raises(FalloAgente) as fallo:
        _llamar(claude)
    assert fallo.value.codigo == "respuesta_invalida"


def test_esquema_incumplido_es_respuesta_invalida():
    try:
        Esquema.model_validate({})
    except pydantic.ValidationError as error:
        validacion = error
    claude, _ = _claude(validacion)
    with pytest.raises(FalloAgente) as fallo:
        _llamar(claude)
    assert fallo.value.codigo == "respuesta_invalida"


def test_sin_conexion_es_modelo_no_disponible():
    error = anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))
    claude, _ = _claude(error)
    with pytest.raises(FalloAgente) as fallo:
        _llamar(claude)
    assert fallo.value.codigo == "modelo_no_disponible"
