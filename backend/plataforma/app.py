"""API pública de Centinela (plan, sección 6.3). Sirve datos de ejemplo hasta que existan Vigía y Orquestador."""

import os
import threading
import uuid
from contextlib import asynccontextmanager
from functools import wraps
from datetime import datetime, timezone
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
from contratos.descuentos import ControlSemanal
from contratos.api import Bitacora, DetalleAlerta, Error, EstadoSimulacion, ListaAlertas, ResultadoAvance
from contratos.paquete import DecisionHumana
from contratos.pricing import ResultadoPricing, SolicitudPricing
from contratos.seguimiento import SeguimientoEntrada, Seguimiento, Seguimientos
from plataforma.trabajos import procesar_uno
from plataforma.seguimiento import resultados
from datos.clientes import fuente_configurada
from vigia.clientes import barrer
from vigia import descuentos as vigia_descuentos
from plataforma.almacen import FECHA_FIN, FECHA_INICIO, Almacen, TransicionInvalida
from plataforma.inventario import router as inventario_router
from plataforma.politicas import router as politicas_router

@asynccontextmanager
async def ciclo_vida(app):
    detener = threading.Event()
    def worker():
        while not detener.is_set():
            try:
                if not procesar_uno(almacen, orquestador): detener.wait(1)
            except Exception:
                import logging
                logging.getLogger(__name__).exception('Worker no disponible')
                detener.wait(5)
    hilo = threading.Thread(target=worker, daemon=True, name='centinela-trabajos') if almacen.persistente else None
    if hilo: hilo.start()
    yield
    detener.set()
    if hilo: hilo.join(timeout=5)


app = FastAPI(title="Centinela API", version="0.2.0", lifespan=ciclo_vida)
app.include_router(inventario_router)
app.include_router(politicas_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)
fuente = fuente_configurada()
almacen = Almacen(os.getenv('APP_DATABASE_URL'), ejemplos=fuente is None)
orquestador = crear_orquestador(almacen)

def atomico(funcion):
    @wraps(funcion)
    def envuelta(*args, **kwargs):
        with almacen.transaccion():
            return funcion(*args, **kwargs)
    return envuelta


def programar(tipo, alert_id, tareas, decision=None):
    if almacen.persistente:
        almacen.encolar(tipo, alert_id, decision.model_dump(mode='json') if decision else None)
    elif tipo == 'analizar': tareas.add_task(orquestador.analizar, alert_id)
    else: tareas.add_task(orquestador.reanudar, alert_id, decision)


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
@atomico
def estado_simulacion() -> EstadoSimulacion:
    return _estado_simulacion()


@app.post('/pricing/simular',response_model=ResultadoPricing,responses=RESPUESTAS_ERROR)
@atomico
def simular_pricing(solicitud: SolicitudPricing):
    from pricing.datos import DatosInsuficientes, VERSION
    from pricing.servicio import simular_configurado
    from datos.clientes import evidencia
    if solicitud.fecha_corte != almacen.fecha_simulada:
        raise HTTPException(409,('corte_inconsistente','Use el corte del reloj simulado'))
    try:
        resultado = simular_configurado(solicitud)
    except FileNotFoundError as exc:
        raise HTTPException(503,('pricing_no_preparado','Falta el modelo entrenado o la fuente local; revise la configuración de pricing')) from exc
    except DatosInsuficientes as exc:
        raise HTTPException(422,('pricing_sin_evidencia',str(exc))) from exc
    q = evidencia('pricing_simulacion',solicitud.fecha_corte,[resultado.model_dump(mode='json')],
                  {'formula_version':VERSION,**solicitud.model_dump(mode='json')})
    almacen.consultas[q.query_id] = q
    resultado.consulta_id = q.query_id
    almacen.registrar('pricing_simulado',None,{'sku':resultado.sku,'estado':resultado.estado,
        'query_id':q.query_id,'modelo_id':resultado.modelo_id,'nuevo_costo':resultado.nuevo_costo})
    return resultado


def _barrer_todo(snapshot):
    return [*barrer(almacen, snapshot), *vigia_descuentos.barrer(almacen, snapshot)]


@app.get('/descuentos/control', response_model=ControlSemanal, responses=RESPUESTAS_ERROR)
@atomico
def control_descuentos(semana_fin: date | None = None) -> ControlSemanal:
    """Pasa o no pasa de cada vendedor en una semana cerrada al día simulado (por defecto, la última)."""
    from datos.descuentos import control_semanal, semana_cerrada
    if fuente is None:
        raise HTTPException(503, ('sin_fuente', 'Configure DATABASE_URL o CENTINELA_DATOS=csv y KIT_DIR'))
    inicio, fin = semana_cerrada(semana_fin or almacen.fecha_simulada)
    if fin > almacen.fecha_simulada:
        raise HTTPException(409, ('semana_abierta', 'La semana todavía no termina en el reloj simulado'))
    control = control_semanal(fuente(almacen.fecha_simulada), fin)
    if control is None:
        raise HTTPException(422, ('politica_no_vigente', f'COM-POL-002 no estaba vigente la semana del {inicio}'))
    vendedores = [{**v, 'alert_id': ident if (ident := vigia_descuentos.id_alerta(v['vendedor_id'], inicio))
                   in almacen.alertas else None} for v in control['vendedores']]
    no_pasan = sum(v['resultado'] == 'NO PASA' for v in vendedores)
    return ControlSemanal(**{**control, 'vendedores': vendedores}, pasan=len(vendedores)-no_pasan, no_pasan=no_pasan)


@app.post("/simulacion/avanzar", response_model=ResultadoAvance)
@atomico
def avanzar(tareas: BackgroundTasks, dias: int = Query(1, ge=1, le=31)) -> ResultadoAvance:
    nuevas = []
    for _ in range(dias):
        if almacen.fecha_simulada >= FECHA_FIN:
            break
        corte = almacen.avanzar(1)
        if fuente:
            nuevas.extend(_barrer_todo(fuente(corte)))
    for ident in nuevas:
        if orquestador and almacen.alertas[ident].bandeja == 'bandeja':
            almacen.cambiar_estado(ident, EstadoAlerta.en_analisis, 'vigia')
            programar('analizar', ident, tareas)
    return ResultadoAvance(fecha_simulada=almacen.fecha_simulada, alertas_creadas=nuevas)


@app.post('/simulacion/evaluar', response_model=ResultadoAvance)
@atomico
def evaluar_corte(tareas: BackgroundTasks):
    if fuente is None:
        raise HTTPException(503, ('sin_fuente', 'Configure DATABASE_URL o CENTINELA_DATOS=csv y KIT_DIR'))
    nuevas = _barrer_todo(fuente(almacen.fecha_simulada))
    for ident in nuevas:
        if orquestador and almacen.alertas[ident].bandeja == 'bandeja':
            almacen.cambiar_estado(ident, EstadoAlerta.en_analisis, 'vigia')
            programar('analizar', ident, tareas)
    return ResultadoAvance(fecha_simulada=almacen.fecha_simulada, alertas_creadas=nuevas)


@app.post("/simulacion/reiniciar", response_model=EstadoSimulacion, responses=RESPUESTAS_ERROR)
@atomico
def reiniciar(dia: date | None = None) -> EstadoSimulacion:
    if dia and not FECHA_INICIO <= dia <= FECHA_FIN:
        raise HTTPException(422, ("fuera_de_rango", f"El día debe estar entre {FECHA_INICIO} y {FECHA_FIN}"))
    if orquestador is not None:
        orquestador.reiniciar()
    almacen.reiniciar(dia)
    return _estado_simulacion()


@app.get("/alertas", response_model=ListaAlertas)
@atomico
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
    alertas.sort(key=lambda a: a.impacto.monto_cop or 0, reverse=True)
    exposiciones = {}
    for a in alertas:
        if not a.cerrada_por_recompra:
            clave = a.impacto.exposicion_id or a.alert_id
            exposiciones[clave] = max(exposiciones.get(clave, 0), a.impacto.monto_cop or 0)
    return ListaAlertas(total_en_riesgo_cop=sum(exposiciones.values()), alertas=alertas)


@app.get("/alertas/{alert_id}", response_model=DetalleAlerta, responses=RESPUESTAS_ERROR)
@atomico
def detalle_alerta(alert_id: str) -> DetalleAlerta:
    alerta = _alerta_o_404(alert_id)
    paquete = almacen.paquetes.get(alert_id)
    ids = set(alerta.evidence_refs) | set(alerta.impacto.query_ids) | {m.query_id for m in alerta.metricas}
    if paquete:
        ids |= {a.query_id for a in paquete.afirmaciones} | set(paquete.causa.query_ids)
        ids |= {q for alt in paquete.alternativas for q in alt.impacto_esperado.query_ids}
    consultas = [almacen.consultas[q] for q in sorted(ids) if q in almacen.consultas]
    return DetalleAlerta(alerta=alerta, paquete=paquete, consultas=consultas)


@app.post("/alertas/{alert_id}/analizar", status_code=202, response_model=Alerta, responses=RESPUESTAS_ERROR)
@atomico
def analizar(alert_id: str, tareas: BackgroundTasks) -> Alerta:
    alerta = _alerta_o_404(alert_id)
    if orquestador is None:
        raise HTTPException(503, ("sin_credenciales", "Falta ANTHROPIC_API_KEY o DATABASE_URL en el entorno de la API"))
    if not orquestador.soporta(alerta):
        raise HTTPException(409, ("tipo_no_soportado", f"Todavía no hay agentes para alertas de tipo {alerta.tipo}"))
    if alerta.estado == EstadoAlerta.propuesta and alerta.tipo == 'cliente_en_fuga':
        almacen.cambiar_estado(alert_id, EstadoAlerta.error, 'reanalisis_solicitado')
    if alerta.estado not in (EstadoAlerta.nueva, EstadoAlerta.error):
        raise HTTPException(409, ("transicion_invalida", f"No se puede analizar una alerta en estado {alerta.estado}"))
    if alerta.tipo == 'cliente_en_fuga' and fuente:
        snapshot = fuente(almacen.fecha_simulada)
        if alerta.cerrada_por_recompra:
            raise HTTPException(409, ('episodio_cerrado', 'El cliente ya recompró'))
        alerta.fecha_simulada = almacen.fecha_simulada
        alerta.data_version = snapshot.version
    almacen.cambiar_estado(alert_id, EstadoAlerta.en_analisis, "orquestador")
    programar('analizar', alert_id, tareas)
    return alerta


@app.post("/alertas/{alert_id}/decision", response_model=Alerta, responses=RESPUESTAS_ERROR)
@atomico
def decidir(alert_id: str, decision: DecisionHumana, tareas: BackgroundTasks) -> Alerta:
    _alerta_o_404(alert_id)
    paquete = almacen.paquetes.get(alert_id)
    if decision.accion_id and paquete and decision.accion_id not in {a.accion_id for a in paquete.alternativas}:
        raise HTTPException(409, ("accion_no_permitida", f"La acción {decision.accion_id} no está entre las alternativas"))
    reanudar = orquestador is not None and orquestador.en_pausa(alert_id)
    alerta = almacen.alertas[alert_id]
    if alerta.tipo == 'cliente_en_fuga' and decision.decision != 'rechazar' and not reanudar:
        raise HTTPException(409, ('sin_pausa', 'El análisis debe terminar antes de decidir'))
    if reanudar:
        try:
            orquestador.validar_decision(alert_id, decision)
        except AccionNoPermitida as exc:
            raise HTTPException(409, ("accion_no_permitida", str(exc))) from exc
    if decision.decision == 'editar' and alerta.tipo == 'cliente_en_fuga':
        alternativa = next(a for a in paquete.alternativas if a.accion_id == decision.accion_id)
        alternativa.parametros = decision.parametros
        paquete.version_paquete += 1
        almacen.registrar('propuesta_editada', alert_id, {'version_paquete': paquete.version_paquete,
            'accion_id': decision.accion_id, 'parametros': decision.parametros, 'usuario': decision.usuario,
            'impacto': 'no_cuantificado; nota/plazo no modifica condiciones comerciales'})
        almacen.decisiones.append({'alert_id': alert_id, 'fecha_simulada': str(almacen.fecha_simulada),
                                  **decision.model_dump(mode='json')})
        return alerta
    try:
        alerta = almacen.decidir(alert_id, decision)
    except TransicionInvalida as exc:
        raise HTTPException(409, ("transicion_invalida", str(exc))) from exc
    if reanudar:
        programar('reanudar', alert_id, tareas, decision)
    return alerta


@app.get("/bitacora", response_model=Bitacora)
@atomico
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


@app.post('/alertas/{alert_id}/seguimientos', response_model=Seguimiento, status_code=201)
@atomico
def registrar_seguimiento(alert_id: str, entrada: SeguimientoEntrada):
    alerta = _alerta_o_404(alert_id)
    if alerta.tipo != 'cliente_en_fuga':
        raise HTTPException(409, ('dominio_incorrecto', 'Este seguimiento pertenece al caso comercial'))
    if entrada.fecha > almacen.fecha_simulada or entrada.fecha < alerta.fecha_simulada:
        raise HTTPException(422, ('fecha_invalida', 'El seguimiento debe estar entre el corte de la alerta y el día simulado'))
    seguimiento = Seguimiento(**entrada.model_dump(), seguimiento_id=uuid.uuid4().hex,
                              alert_id=alert_id, registrado_en=datetime.now(timezone.utc))
    almacen.seguimientos.setdefault(alert_id, []).append(seguimiento)
    almacen.registrar('seguimiento_registrado', alert_id, seguimiento.model_dump(mode='json'))
    return seguimiento


@app.get('/alertas/{alert_id}/seguimientos', response_model=Seguimientos)
@atomico
def obtener_seguimiento(alert_id: str):
    alerta = _alerta_o_404(alert_id)
    observados = resultados(almacen, alert_id, fuente(almacen.fecha_simulada)) if fuente and alerta.tipo == 'cliente_en_fuga' else []
    return Seguimientos(registros=almacen.seguimientos.get(alert_id, []), resultados=observados)
