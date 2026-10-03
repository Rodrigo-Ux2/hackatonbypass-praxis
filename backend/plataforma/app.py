"""API pública de Centinela (plan, sección 6.3). Datos de ejemplo más las alertas que crea el Vigía al avanzar el reloj."""

import os
from collections.abc import AsyncIterable
from datetime import date

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent

from agentes.ejecutor import AccionNoPermitida
from agentes.orquestador import crear_orquestador
from contratos.alerta import Alerta, Bandeja, EstadoAlerta, Severidad, TipoAlerta
from contratos.api import Bitacora, DetalleAlerta, Error, EstadoSimulacion, ListaAlertas, ResultadoAvance
from contratos.paquete import DecisionHumana
from plataforma.almacen import FECHA_FIN, FECHA_INICIO, Almacen, TransicionInvalida
from vigia import DatosNoDisponibles, crear_monitor, crear_vigia

app = FastAPI(title="Centinela API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)
almacen = Almacen()
orquestador = crear_orquestador(almacen)
vigia = crear_vigia()
monitor = crear_monitor()

RESPUESTAS_ERROR = {codigo: {"model": Error} for codigo in (404, 409, 422, 503)}


def _error(status: int, codigo: str, mensaje: str, detalle=None) -> JSONResponse:
    return JSONResponse(status_code=status, content=Error(codigo=codigo, mensaje=mensaje, detalle=detalle).model_dump())


@app.exception_handler(HTTPException)
async def _http_error(_: Request, exc: HTTPException) -> JSONResponse:
    codigo, mensaje = exc.detail if isinstance(exc.detail, tuple) else ("error", str(exc.detail))
    return _error(exc.status_code, codigo, mensaje)


@app.exception_handler(RequestValidationError)
async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    detalle = [{"campo": ".".join(map(str, e["loc"])), "mensaje": e["msg"]} for e in exc.errors()]
    return _error(422, "validacion", "La solicitud no cumple el contrato", detalle)


def _alerta_o_404(alert_id: str) -> Alerta:
    if alert_id not in almacen.alertas:
        raise HTTPException(404, ("no_encontrada", f"No existe la alerta {alert_id}"))
    return almacen.alertas[alert_id]


def _estado_simulacion() -> EstadoSimulacion:
    return EstadoSimulacion(fecha_simulada=almacen.fecha_simulada, fecha_inicio=FECHA_INICIO, fecha_fin=FECHA_FIN)


@app.get("/simulacion", response_model=EstadoSimulacion)
def estado_simulacion() -> EstadoSimulacion:
    return _estado_simulacion()


def _lanzar_analisis(alert_id: str, tareas: BackgroundTasks) -> None:
    almacen.cambiar_estado(alert_id, EstadoAlerta.en_analisis, "orquestador")
    tareas.add_task(orquestador.analizar, alert_id)


@app.post("/simulacion/avanzar", response_model=ResultadoAvance, responses=RESPUESTAS_ERROR)
def avanzar(tareas: BackgroundTasks, dias: int = Query(1, ge=1, le=31)) -> ResultadoAvance:
    """Detecta, verifica el resultado de las alertas ejecutadas y analiza solas las alertas nuevas de Bandeja.
    Sin DATABASE_URL el reloj avanza sin detectar ni verificar."""
    try:
        fecha, creadas = almacen.avanzar(dias, vigia, monitor)
    except DatosNoDisponibles as exc:
        raise HTTPException(503, ("datos_no_disponibles", str(exc))) from exc
    for alerta in creadas:
        if alerta.bandeja == Bandeja.bandeja and orquestador is not None and orquestador.soporta(alerta):
            _lanzar_analisis(alerta.alert_id, tareas)
    return ResultadoAvance(fecha_simulada=fecha, alertas_creadas=[a.alert_id for a in creadas])


@app.post("/simulacion/reiniciar", response_model=EstadoSimulacion, responses=RESPUESTAS_ERROR)
def reiniciar(dia: date | None = None) -> EstadoSimulacion:
    if dia and not FECHA_INICIO <= dia <= FECHA_FIN:
        raise HTTPException(422, ("fuera_de_rango", f"El día debe estar entre {FECHA_INICIO} y {FECHA_FIN}"))
    if orquestador is not None:
        orquestador.reiniciar()
    almacen.reiniciar(dia)
    return _estado_simulacion()


@app.get("/alertas", response_model=ListaAlertas)
def listar_alertas(
    estado: EstadoAlerta | None = None,
    bandeja: Bandeja | None = None,
    tipo: TipoAlerta | None = None,
    severidad: Severidad | None = None,
) -> ListaAlertas:
    filtros = {"estado": estado, "bandeja": bandeja, "tipo": tipo, "severidad": severidad}
    alertas = [
        a for a in almacen.alertas.values()
        if all(valor is None or getattr(a, campo) == valor for campo, valor in filtros.items())
    ]
    alertas.sort(key=lambda a: a.impacto.monto_cop, reverse=True)
    return ListaAlertas(total_en_riesgo_cop=sum(a.impacto.monto_cop for a in alertas), alertas=alertas)


@app.get("/alertas/{alert_id}", response_model=DetalleAlerta, responses=RESPUESTAS_ERROR)
def detalle_alerta(alert_id: str) -> DetalleAlerta:
    alerta = _alerta_o_404(alert_id)
    paquete = almacen.paquetes.get(alert_id)
    ids = set(alerta.evidence_refs) | set(alerta.impacto.query_ids) | {m.query_id for m in alerta.metricas}
    if paquete:
        ids |= {a.query_id for a in paquete.afirmaciones} | set(paquete.causa.query_ids)
        ids |= {q for alt in paquete.alternativas for q in alt.impacto_esperado.query_ids}
    seguimiento = almacen.seguimientos.get(alert_id, [])
    ids |= {m.query_id for s in seguimiento for m in s.metricas}
    consultas = [almacen.consultas[q] for q in sorted(ids) if q in almacen.consultas]
    return DetalleAlerta(alerta=alerta, paquete=paquete, consultas=consultas, seguimiento=seguimiento)


@app.post("/alertas/{alert_id}/analizar", status_code=202, response_model=Alerta, responses=RESPUESTAS_ERROR)
def analizar(alert_id: str, tareas: BackgroundTasks) -> Alerta:
    alerta = _alerta_o_404(alert_id)
    if orquestador is None:
        raise HTTPException(503, ("sin_credenciales", "Falta ANTHROPIC_API_KEY o DATABASE_URL en el entorno de la API"))
    if not orquestador.soporta(alerta):
        raise HTTPException(409, ("tipo_no_soportado", f"Todavía no hay agentes para alertas de tipo {alerta.tipo}"))
    if alerta.estado not in (EstadoAlerta.nueva, EstadoAlerta.error):
        raise HTTPException(409, ("transicion_invalida", f"No se puede analizar una alerta en estado {alerta.estado}"))
    _lanzar_analisis(alert_id, tareas)
    return alerta


@app.post("/alertas/{alert_id}/decision", response_model=Alerta, responses=RESPUESTAS_ERROR)
def decidir(alert_id: str, decision: DecisionHumana, tareas: BackgroundTasks) -> Alerta:
    _alerta_o_404(alert_id)
    paquete = almacen.paquetes.get(alert_id)
    if decision.accion_id and paquete and decision.accion_id not in {a.accion_id for a in paquete.alternativas}:
        raise HTTPException(409, ("accion_no_permitida", f"La acción {decision.accion_id} no está entre las alternativas"))
    reanudar = orquestador is not None and orquestador.en_pausa(alert_id)
    if reanudar:
        try:
            orquestador.validar_decision(alert_id, decision)
        except AccionNoPermitida as exc:
            raise HTTPException(409, ("accion_no_permitida", str(exc))) from exc
    try:
        alerta = almacen.decidir(alert_id, decision)
    except TransicionInvalida as exc:
        raise HTTPException(409, ("transicion_invalida", str(exc))) from exc
    if reanudar:
        tareas.add_task(orquestador.reanudar, alert_id, decision)
    return alerta


@app.get("/bitacora", response_model=Bitacora)
def bitacora(alert_id: str | None = None) -> Bitacora:
    eventos = [e for e in almacen.bitacora if alert_id is None or e.alert_id == alert_id]
    return Bitacora(integra=almacen.bitacora_integra(), eventos=eventos)


@app.get("/eventos", response_class=EventSourceResponse)
async def eventos() -> AsyncIterable[ServerSentEvent]:
    cola = almacen.suscribir()
    try:
        while True:
            evento, datos = await cola.get()
            yield ServerSentEvent(event=evento, data=datos)
    finally:
        almacen.desuscribir(cola)
