"""Guardrails y ejecución en sandbox: ninguna acción toca sistemas reales."""

from datetime import datetime, timedelta, timezone
from typing import Any

from agentes.acciones import filas, por_nombre
from contratos.alerta import Alerta
from contratos.consulta import ConsultaRegistrada
from contratos.paquete import Alternativa
from plataforma.almacen import Almacen

INMUTABLES = ("cliente_id",)


class AccionNoPermitida(Exception):
    pass


def validar(alternativa: Alternativa, parametros: dict[str, Any]) -> None:
    sobrantes = set(parametros) - set(alternativa.parametros)
    if sobrantes:
        raise AccionNoPermitida(f"Parámetros no permitidos: {', '.join(sorted(sobrantes))}")
    for clave in INMUTABLES:
        if clave in alternativa.parametros and parametros.get(clave) != alternativa.parametros[clave]:
            raise AccionNoPermitida(f"No se puede cambiar {clave} de la acción propuesta")


def _pesos(monto: int) -> str:
    return "$ " + f"{monto:,}".replace(",", ".")


def _artefactos(alerta: Alerta, alternativa: Alternativa, parametros: dict[str, Any],
                consultas: dict[str, ConsultaRegistrada]) -> list[dict[str, Any]]:
    cliente = parametros.get("cliente_id", alerta.entidad.entidad_id)
    desde = alerta.fecha_simulada.isoformat()
    tarea = {"tipo": "tarea", "responsable": alternativa.responsable, "descripcion": alternativa.descripcion,
             "vence": (alerta.fecha_simulada + timedelta(days=2)).isoformat()}
    if alternativa.accion_id == "recordatorio_pago":
        vencido = filas(por_nombre(consultas, "exposicion_cliente"))[0]["saldo_vencido_cop"]
        return [{"tipo": "borrador_correo", "para": f"Cliente {cliente}", "copia": "Vendedor responsable",
                 "asunto": "Recordatorio de pago",
                 "cuerpo": (f"Estimado cliente: a la fecha registramos un saldo vencido de {_pesos(vencido)}. "
                            "Le agradecemos ponerse al día o contactarnos para acordar un plan de pago.")}]
    if alternativa.accion_id == "pedidos_solo_contado":
        return [{"tipo": "condicion_comercial", "cliente_id": cliente, "condicion": "solo_contado", "desde": desde}, tarea]
    if alternativa.accion_id == "bloqueo_despachos":
        return [{"tipo": "condicion_comercial", "cliente_id": cliente, "condicion": "despachos_bloqueados", "desde": desde}, tarea]
    return [tarea]


def ejecutar(almacen: Almacen, alerta: Alerta, alternativa: Alternativa, parametros: dict[str, Any],
             consultas: dict[str, ConsultaRegistrada]) -> dict[str, Any]:
    clave = f"{alerta.alert_id}:{alternativa.accion_id}"
    if clave in almacen.sandbox:  # idempotente por alerta y acción
        return almacen.sandbox[clave]
    resultado = {"clave": clave, "accion_id": alternativa.accion_id,
                 "artefactos": _artefactos(alerta, alternativa, parametros, consultas),
                 "ejecutado_en": datetime.now(timezone.utc).isoformat(),
                 "fecha_simulada": almacen.fecha_simulada.isoformat()}  # desde aquí cuenta la verificación de resultado
    almacen.sandbox[clave] = resultado
    return resultado
