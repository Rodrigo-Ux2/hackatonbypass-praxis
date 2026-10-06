"""Centinela public API (plan, section 6.3). Operates on the last day with data from the source; without a source, example data."""

from core.env import load_env

load_env()  # before importing modules that read the configuration on load

import asyncio
import logging
import os
import threading
import uuid
from contextlib import asynccontextmanager
from functools import wraps
from datetime import datetime, timedelta, timezone
from collections.abc import AsyncIterable
from datetime import date as Date

import psycopg
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent

from agents.executor import ActionNotAllowed, validate as validate_action
from agents.orchestrator import create_orchestrator
from adapters.vocabulary import spanish
from contracts.alert import Alert, Inbox, AlertStatus, Severity, AlertType
from contracts.discounts import WeeklyControl
from contracts.margin import MarginControl
from contracts.inventory import ReplenishmentControl
from contracts.receivables import ReceivablesControl
from contracts.dashboard import DashboardOverview
from contracts.api import Log, AlertDetail, Error, SimulationStatus, AlertsList, ProgressResult
from contracts.package import HumanDecision
from contracts.offer import OfferRequest
from contracts.execution import SandboxArtifact
from contracts.pricing import PricingResult, PricingRequest
from contracts.follow_up import (InputFollowUp, FollowUp, FollowUps, EpisodeClosure, TaskUpdate,
                                   NotificationReview)
from core.jobs import process_one
from data.customers import configured_source
from lookout.customers import sweep
from lookout import discounts as discounts_lookout
from lookout import margin as margin_lookout
from lookout import stockout as stockout_lookout
from lookout import below_cost as lookout_below_cost
from core.store import END_DATE, START_DATE, Store, InvalidTransition
from lookout import DataUnavailable, create_monitor, create_lookout
from core.inventory import router as inventory_router
from core.policies import router as policies_router
from core.support import router as support_router

@asynccontextmanager
async def life_cycle(app):
    tasks = BackgroundTasks()
    try:
        with store.transaction():
            if source is not None and store.simulated_date < END_DATE:
                _update_cutoff(tasks)
    except Exception:
        logging.getLogger(__name__).exception('No se pudo llevar el estado al último día con datos al iniciar')
    # Without persistence, the analyses of new alerts run after startup, they do not delay it.
    analysis = asyncio.create_task(tasks()) if tasks.tasks else None
    stop = threading.Event()
    def worker():
        while not stop.is_set():
            try:
                if not process_one(store, orchestrator): stop.wait(1)
            except Exception:
                import logging
                logging.getLogger(__name__).exception('Worker no disponible')
                stop.wait(5)
    thread = threading.Thread(target=worker, daemon=True, name='centinela-trabajos') if store.persistent else None
    if thread: thread.start()
    yield
    stop.set()
    if analysis: analysis.cancel()
    if thread: thread.join(timeout=5)


app = FastAPI(title="Centinela API", version="0.2.0", lifespan=life_cycle)
app.include_router(inventory_router)
app.include_router(policies_router)
app.include_router(support_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)
source = configured_source()
store = Store(os.getenv('APP_DATABASE_URL'), examples=source is None)
orchestrator = create_orchestrator(store)
lookout = create_lookout()
monitor = create_monitor()

def atomic(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        with store.transaction():
            return function(*args, **kwargs)
    return wrapped


def with_data(function):
    """Reads the cutoff snapshot before taking the lock. With a remote database it takes seconds, and inside the
    transaction it would make every other request wait, including the assistant's usage record."""
    @wraps(function)
    def wrapped(*args, **kwargs):
        if source is not None:
            source(store.simulated_date)
        return function(*args, **kwargs)
    return wrapped


def _current_cutoff() -> Date:
    with store.transaction():
        return store.simulated_date


def schedule(type, alert_id, tasks, decision=None):
    if store.persistent:
        store.enqueue(type, alert_id, decision.model_dump(mode='json') if decision else None)
    elif type == 'analyze': tasks.add_task(orchestrator.analyze, alert_id)
    else: tasks.add_task(orchestrator.resume, alert_id, decision)


ERROR_RESPONSES = {code: {"model": Error} for code in (404, 409, 422, 503)}


def _error(status: int, code: str, message: str, detail=None) -> JSONResponse:
    return JSONResponse(status_code=status, content=Error(code=code, message=message, detail=detail).model_dump())


@app.exception_handler(HTTPException)
async def _http_error(_: Request, exc: HTTPException) -> JSONResponse:
    code, message = exc.detail if isinstance(exc.detail, tuple) else ("error", str(exc.detail))
    return _error(exc.status_code, code, message)


@app.exception_handler(RequestValidationError)
async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    detail = [{"field": ".".join(map(str, e["loc"])), "message": e["msg"]} for e in exc.errors()]
    return _error(422, "validation", "La solicitud no cumple el contrato", detail)


@app.exception_handler(psycopg.Error)
async def _base_unavailable(_: Request, exc: psycopg.Error) -> JSONResponse:
    """Source or PostgreSQL persistence: 503 with cause, not a mute 500. The @atomic endpoints already rolled back."""
    logging.getLogger(__name__).exception("Error de PostgreSQL al atender la solicitud")
    message = f"No se pudo consultar la base de datos ({exc.__class__.__name__})"
    if isinstance(exc, (psycopg.errors.UndefinedTable, psycopg.errors.UndefinedObject, psycopg.errors.UndefinedColumn)):
        message += ". Falta un objeto del esquema: aplique las migraciones con docker compose run --rm migraciones"
    return _error(503, "data_unavailable", message)


def _alert_or_404(alert_id: str) -> Alert:
    if alert_id not in store.alerts:
        raise HTTPException(404, ("not_found", f"No existe la alerta {alert_id}"))
    return store.alerts[alert_id]


def _simulation_status() -> SimulationStatus:
    return SimulationStatus(simulated_date=store.simulated_date, start_date=START_DATE, end_date=END_DATE)


@app.get("/simulation", response_model=SimulationStatus)
@atomic
def simulation_status() -> SimulationStatus:
    return _simulation_status()


@app.get('/dashboard', response_model=DashboardOverview, responses=ERROR_RESPONSES)
def dashboard(start: Date | None = None, end: Date | None = None,
              inactive_months: int = Query(3, ge=1, le=12)) -> DashboardOverview:
    from data.dashboard import configured_source as dashboard_source, load_inventory, months_before, overview
    cutoff = _current_cutoff()
    end = end or cutoff
    start = start or max(START_DATE, months_before(end, 3) + timedelta(days=1))
    if start < START_DATE or end > cutoff or start > end:
        raise HTTPException(422, ('invalid_period', 'El período debe estar dentro del historial y no superar el corte vigente'))
    data_source = dashboard_source()
    if data_source is None:
        raise HTTPException(503, ('without_source', 'Configure DATABASE_URL o CENTINELA_DATOS=csv y KIT_DIR'))
    try:
        snapshot = data_source(end)
        key = ('dashboard:inventory', start, end)
        if key not in snapshot.cache:
            # Bound range-specific inventory copies within the shared snapshot cache.
            previous = [k for k in snapshot.cache if isinstance(k, tuple) and k[0] == 'dashboard:inventory']
            if len(previous) >= 4:
                snapshot.cache.pop(previous[0], None)
            snapshot.cache[key] = load_inventory(start, end)
        products, stock = snapshot.cache[key]
        return overview(snapshot, products, stock, start, end, inactive_months, START_DATE, cutoff)
    except (FileNotFoundError, KeyError, ValueError) as error:
        raise HTTPException(503, ('dashboard_unavailable', 'No se pudieron leer los datos completos del dashboard')) from error


@app.post('/pricing/simulate',response_model=PricingResult,responses=ERROR_RESPONSES)
@atomic
def simulate_pricing(request: PricingRequest):
    from pricing.data import InsufficientData, VERSION
    from pricing.service import simulate_configured
    from data.customers import evidence
    if request.cutoff_date != store.simulated_date:
        raise HTTPException(409,('inconsistent_cutoff','Use la fecha de corte vigente'))
    try:
        result = simulate_configured(request)
    except FileNotFoundError as exc:
        raise HTTPException(503,('pricing_not_prepared','Falta el modelo entrenado o la fuente local; revise la configuración de pricing')) from exc
    except InsufficientData as exc:
        raise HTTPException(422,('pricing_without_evidence',str(exc))) from exc
    q = evidence('simulation_pricing',request.cutoff_date,[result.model_dump(mode='json')],
                  {'formula_version':VERSION,**request.model_dump(mode='json')})
    store.queries[q.query_id] = q
    result.query_id = q.query_id
    store.record('simulated_pricing',None,{'sku':result.sku,'status':result.status,
        'query_id':q.query_id,'model_id':result.model_id,'new_cost':result.new_cost})
    return result


def _dispatch(new, tasks):
    """Inbox alerts with agents go to analysis; the day's below-cost sale notifications get
    their report written by Claude in the background (the template is already saved)."""
    for ident in new:
        alert = store.alerts[ident]
        if orchestrator and alert.inbox == 'inbox' and orchestrator.supports(alert):
            store.change_status(ident, AlertStatus.in_analysis, 'lookout')
            schedule('analyze', ident, tasks)
    _dispatch_reports(tasks)


def _dispatch_reports(tasks):
    if not os.getenv('ANTHROPIC_API_KEY'):
        return
    for alert in store.alerts.values():
        if (alert.type == 'sale_below_cost' and alert.report and alert.report.generated_by == 'template'
                and not alert.report.attempted_drafting and alert.episode_status != 'closed'):
            store.enqueue('inform', alert.alert_id, {'version': alert.report.generated_at.isoformat()})
            if not store.persistent:
                tasks.add_task(process_one, store, orchestrator)


def _sweep_all(snapshot):
    # Arrears is detected by the SQL Lookout (lookout/arrears.py) as the clock advances; here churn, discounts, margin and stockout.
    # Margin goes after discounts: it links the off-list price with the cases of each salesperson.
    new = [*sweep(store, snapshot), *discounts_lookout.sweep(store, snapshot),
              *margin_lookout.sweep(store, snapshot), *stockout_lookout.sweep(store, snapshot),
              *lookout_below_cost.sweep(store, snapshot)]
    from lookout.customers import relate
    for alert in store.alerts.values():
        if alert.type == 'churning_customer' and alert.entity.entity_id in snapshot.customers:
            alert.related = relate(alert, store.alerts.values(), snapshot)
    return new


# The controls are read-only: they compute outside the transaction and only link the cases inside it.
@app.get('/discounts/control', response_model=WeeklyControl, responses=ERROR_RESPONSES)
def discounts_control(end_week: Date | None = None) -> WeeklyControl:
    """Pass or fail of each salesperson in a closed week at the simulated day (by default, the last one)."""
    from data.discounts import weekly_control, closed_week
    if source is None:
        raise HTTPException(503, ('without_source', 'Configure DATABASE_URL o CENTINELA_DATOS=csv y KIT_DIR'))
    cutoff = _current_cutoff()
    start, end = closed_week(end_week or cutoff)
    if end > cutoff:
        raise HTTPException(409, ('open_week', 'La semana todavía no termina en la fecha de corte'))
    control = weekly_control(source(cutoff), end)
    if control is None:
        raise HTTPException(422, ('policy_not_in_force', f'COM-POL-002 no estaba vigente la semana del {start}'))
    with store.transaction():
        salespeople = [{**v, 'alert_id': ident if (ident := discounts_lookout.alert_id(v['salesperson_id'], start))
                       in store.alerts else None} for v in control['salespeople']]
    not_pass = sum(v['result'] == 'NO PASA' for v in salespeople)
    return WeeklyControl(**{**control, 'salespeople': salespeople}, pass_=len(salespeople)-not_pass, not_pass=not_pass)


@app.get('/margin/control', response_model=MarginControl, responses=ERROR_RESPONSES)
def margin_control() -> MarginControl:
    """Margin per line, OPE-POL-007 price reviews and off-list prices at the simulated day."""
    from data.margin import margin_control as compute
    if source is None:
        raise HTTPException(503, ('without_source', 'Configure DATABASE_URL o CENTINELA_DATOS=csv y KIT_DIR'))
    cutoff = _current_cutoff()
    control = compute(source(cutoff))
    if control is None:
        raise HTTPException(422, ('policy_not_in_force', f'OPE-POL-007 no estaba vigente el {cutoff}'))
    with store.transaction():
        return _link_margin(control)


def _link_margin(control) -> MarginControl:
    def existing(episode):
        ident = margin_lookout.alert_id(margin_lookout.type_of(episode), episode)
        return ident if ident in store.alerts else None

    lines = []
    for l in control['lines']:
        own = next((a.alert_id for a in store.alerts.values() if a.type == 'erosion_margin'
                       and a.episode_status == 'active' and (a.episode or '').startswith(f"margin:line:{l['line']}:")), None)
        cause = l['explained_by_episode']
        lines.append({**l, 'alert_id': own,
                       'explained_by': (existing(cause) if cause and cause.startswith('margin:') else cause),
                       'explanation_causes': [{**c, 'alert_id': existing(c['episode']) if c['episode'].startswith('margin:') else None}
                                              for c in l['explanation_causes']]})
    from data.margin import rise_episode, price_episode
    reviews = [{**e, 'skus': e['rows'], 'alert_id': existing(rise_episode(e['supplier_id'], e['rise_date']))}
                  for e in control['reviews']]
    prices = [{**p, 'alert_id': existing(price_episode(p['sku'], p['unit_price_cop']))}
               for p in control['prices_outside_list']]
    return MarginControl(**{**control, 'lines': lines, 'reviews': reviews, 'prices_outside_list': prices})


@app.get('/receivables/control', response_model=ReceivablesControl, responses=ERROR_RESPONSES)
def receivables_control() -> ReceivablesControl:
    """Aging, credit limit, concentration and payment trend at the simulated day, with the cases of each customer."""
    from agents.queries import connect
    from lookout.receivables import RECEIVABLES_TYPES, receivables_control as compute
    url = os.environ.get('DATABASE_URL')
    if not url:
        raise HTTPException(503, ('without_base', 'El control de cartera usa el Vigía SQL: configure DATABASE_URL'))
    alerts: dict[str, list[str]] = {}
    with store.transaction():
        cutoff = store.simulated_date
        for a in sorted(store.alerts.values(), key=lambda a: a.alert_id):
            if a.type in RECEIVABLES_TYPES:
                alerts.setdefault(a.entity.entity_id, []).append(a.alert_id)
    with connect(url) as connection:
        return compute(connection, cutoff, alerts)


@app.get('/inventory/risk', response_model=ReplenishmentControl, responses=ERROR_RESPONSES)
def replenishment_risk() -> ReplenishmentControl:
    """SKUs and warehouses below the minimum coverage or with overdue orders at the simulated day, with their projection."""
    from data.stockout import replenishment_control
    if source is None:
        raise HTTPException(503, ('without_source', 'Configure DATABASE_URL o CENTINELA_DATOS=csv y KIT_DIR'))
    cutoff = _current_cutoff()
    data_inv, inventory_model = stockout_lookout.load_inventory(cutoff)
    if data_inv is None:
        raise HTTPException(503, ('inventory_not_configured', 'Configure INVENTARIO_KIT_DIR o KIT_DIR con los CSV del kit'))
    control = replenishment_control(source(cutoff), data_inv, inventory_model)
    if control is None:
        raise HTTPException(422, ('policy_not_in_force', f'OPE-POL-007 no estaba vigente el {cutoff}'))
    with store.transaction():
        active = {a.entity.entity_id: a for a in store.alerts.values()
                   if a.type == 'stockout_stock' and a.episode_status == 'active'}
    rows = []
    for f in control['rows']:
        alert = active.get(f"{f['sku']}:{f['warehouse_id']}")
        rows.append({**f, 'alert_id': alert.alert_id if alert else None, 'inbox': str(alert.inbox) if alert else None})
    return ReplenishmentControl(**{**control, 'rows': rows})


@app.post("/simulation/advance", response_model=ProgressResult, responses=ERROR_RESPONSES)
@atomic
def advance(tasks: BackgroundTasks, days: int = Query(1, ge=1, le=31)) -> ProgressResult:
    """Detects, verifies the result of executed alerts and automatically analyzes new Inbox alerts.
    The receivables SQL Lookout detects once, on the final day; snapshot sweeps run for every day.
    Without DATABASE_URL the receivables Lookout neither detects nor verifies."""
    start = store.simulated_date
    try:
        date, created = store.advance(days, lookout, monitor)
    except DataUnavailable as exc:
        raise HTTPException(503, ("data_unavailable", str(exc))) from exc
    new = [a.alert_id for a in created]
    if source:
        for day in range(1, (date - start).days + 1):
            new.extend(_sweep_all(source(start + timedelta(days=day))))
    _dispatch(new, tasks)
    return ProgressResult(simulated_date=date, created_alerts=new)


def _releer_source():
    """Explicit reviews read the source again, without the screens' cache."""
    if refresh := getattr(source, 'refresh', None):
        refresh()


def _update_cutoff(tasks) -> ProgressResult:
    """The operation works on the last day with data. An earlier state (a new installation starts at START_DATE)
    is brought to that day with a single detection; once there, detection is repeated to pick up new data of the day.
    It includes the receivables SQL Lookout, which /simulation/evaluate does not run. Causes already alerted are not duplicated."""
    _releer_source()
    try:
        if store.simulated_date < END_DATE:
            _, created = store.advance((END_DATE - store.simulated_date).days, lookout, monitor)
        else:
            created = store.detect(lookout)
    except DataUnavailable as exc:
        raise HTTPException(503, ("data_unavailable", str(exc))) from exc
    new = [a.alert_id for a in created] + _sweep_all(source(store.simulated_date))
    # Analyses that failed (for example, without access to the model) are retried on every review.
    failed = [a.alert_id for a in store.alerts.values() if a.status == AlertStatus.error
                and a.episode_status in ('active', 'under_observation') and a.alert_id not in new]
    _dispatch(new + failed, tasks)
    return ProgressResult(simulated_date=store.simulated_date, created_alerts=new)


@app.post('/cutoff/update', response_model=ProgressResult, responses=ERROR_RESPONSES)
@atomic
def update_cutoff(tasks: BackgroundTasks) -> ProgressResult:
    """Checks the source on the last day with data: detects, verifies expired results and analyzes the new alerts."""
    if source is None:
        raise HTTPException(503, ('without_source', 'Configure DATABASE_URL o CENTINELA_DATOS=csv y KIT_DIR'))
    return _update_cutoff(tasks)


@app.post('/simulation/evaluate', response_model=ProgressResult)
@atomic
def evaluate_cutoff(tasks: BackgroundTasks):
    if source is None:
        raise HTTPException(503, ('without_source', 'Configure DATABASE_URL o CENTINELA_DATOS=csv y KIT_DIR'))
    _releer_source()
    new = _sweep_all(source(store.simulated_date))
    _dispatch(new, tasks)
    return ProgressResult(simulated_date=store.simulated_date, created_alerts=new)


@app.post('/sales/evaluate', response_model=ProgressResult, responses=ERROR_RESPONSES)
@atomic
def evaluate_sales(tasks: BackgroundTasks):
    """Invoke after invoicing in the source: evaluates losses at the current clock without waiting for the general sweep or for Claude."""
    if source is None:
        raise HTTPException(503, ('without_source', 'Configure DATABASE_URL o CENTINELA_DATOS=csv y KIT_DIR'))
    _releer_source()
    new = lookout_below_cost.sweep(store, source(store.simulated_date))
    _dispatch_reports(tasks)
    return ProgressResult(simulated_date=store.simulated_date, created_alerts=new)


@app.post("/simulation/restart", response_model=SimulationStatus, responses=ERROR_RESPONSES)
@atomic
def restart(day: Date | None = None) -> SimulationStatus:
    if day and not START_DATE <= day <= END_DATE:
        raise HTTPException(422, ("outside_range", f"El día debe estar entre {START_DATE} y {END_DATE}"))
    try:
        store.restart(day)
    except InvalidTransition as exc:
        raise HTTPException(409, ('active_job', str(exc))) from exc
    return _simulation_status()


@app.get("/alerts", response_model=AlertsList)
@atomic
def list_alerts(
    status: AlertStatus | None = None,
    inbox: Inbox | None = None,
    type: AlertType | None = None,
    severity: Severity | None = None,
) -> AlertsList:
    filters = {"status": status, "inbox": inbox, "type": type, "severity": severity}
    alerts = [
        a for a in store.alerts.values()
        if all(value is None or getattr(a, field) == value for field, value in filters.items())
    ]
    alerts.sort(key=lambda a: a.impact.amount_cop or 0, reverse=True)
    exposures = {}
    for a in alerts:
        if (a.episode_status in ('active','under_observation') and not a.closed_by_repurchase
                and a.impact.impact_type != 'realized_loss'):
            key = a.impact.exposure_id or a.alert_id
            exposures[key] = max(exposures.get(key, 0), a.impact.amount_cop or 0)
    return AlertsList(total_in_risk_cop=sum(exposures.values()), alerts=alerts)


@app.get("/alerts/{alert_id}", response_model=AlertDetail, responses=ERROR_RESPONSES)
@atomic
def alert_detail(alert_id: str) -> AlertDetail:
    alert = _alert_or_404(alert_id)
    package = store.packages.get(alert_id)
    ids = set(alert.evidence_refs) | set(alert.impact.query_ids) | {m.query_id for m in alert.metrics} | set(alert.closure_query_ids)
    # Contextual chat queries can also support the explicit closure.
    ids |= {q for e in store.event_log if e.alert_id == alert_id and e.type == 'queried_chat'
            for q in e.data.get('query_ids', [])}
    if package:
        ids |= {a.query_id for a in package.claims} | set(package.cause.query_ids)
        ids |= {q for alt in package.alternatives for q in alt.expected_impact.query_ids}
    verifications = store.verifications.get(alert_id, [])
    ids |= {m.query_id for v in verifications for m in v.metrics}
    queries = [store.queries[q] for q in sorted(ids) if q in store.queries]
    executions=[v for v in store.sandbox.values() if v.get('alert_id')==alert_id or v['key'].startswith(alert_id+':')]
    return AlertDetail(alert=alert, package=package, queries=queries, verifications=verifications,
                         executions=executions)


@app.post("/alerts/{alert_id}/analyze", status_code=202, response_model=Alert, responses=ERROR_RESPONSES)
@with_data
@atomic
def analyze(alert_id: str, tasks: BackgroundTasks) -> Alert:
    alert = _alert_or_404(alert_id)
    if orchestrator is None:
        raise HTTPException(503, ("without_credentials", "Falta ANTHROPIC_API_KEY o DATABASE_URL en el entorno de la API"))
    if not orchestrator.supports(alert):
        raise HTTPException(409, ("type_not_supported", f"Todavía no hay agentes para alertas de tipo {spanish(str(alert.type))}"))
    if alert.status not in (AlertStatus.new, AlertStatus.error, AlertStatus.proposal, AlertStatus.insufficient_evidence):
        raise HTTPException(409, ("invalid_transition", f"No se puede analizar una alerta en estado {spanish(str(alert.status))}"))
    if alert.episode_status not in ('active','under_observation'):
        raise HTTPException(409, ('closed_episode', 'El episodio está cerrado'))
    if alert.data_version and source:
        snapshot = source(store.simulated_date)
        if alert.closed_by_repurchase:
            raise HTTPException(409, ('closed_episode', 'El cliente ya recompró'))
        alert.simulated_date = store.simulated_date
        alert.data_version = snapshot.version
        if alert.type == 'churning_customer':
            from lookout.customers import CHURN_QUERIES, detect as detect_churn
            current=next((a for a in detect_churn(snapshot) if a.entity.entity_id==alert.entity.entity_id),None)
            if current:
                for field in ('title','metrics','impact','evidence_refs','confidence','detector'):
                    setattr(alert,field,getattr(current,field))
            qs=[snapshot.query(n,alert.entity.entity_id) for n in CHURN_QUERIES]
            if current is None:
                alert.episode_status='under_observation'
                alert.title=f'{alert.entity.entity_id}: revisar desaparición de las señales'
                alert.metrics=[]
                alert.impact.amount_cop=None
            alert.evidence_refs=[q.query_id for q in qs]
            for q in qs: store.queries[q.query_id]=q
        elif alert.type == 'discount_outside_policy':
            from data.discounts import weekly_control, salesperson_evidence
            end = discounts_lookout.week_of(alert)
            control = weekly_control(snapshot, end)
            row = next((v for v in control['salespeople'] if v['salesperson_id'] == alert.entity.entity_id), None) if control else None
            if row is None:
                raise HTTPException(409, ('without_evidence', 'No hay control vigente para este vendedor'))
            qs = salesperson_evidence(snapshot, alert.entity.entity_id, end)
            current = discounts_lookout._alert(row, control, qs, snapshot, datetime.now(timezone.utc))
            for field in ('title', 'metrics', 'impact', 'evidence_refs', 'confidence'):
                setattr(alert, field, getattr(current, field))
            if row['result'] == 'PASA':
                alert.episode_status = 'under_observation'
                alert.title = f'{alert.entity.entity_id}: el control actualizado pasa; revisar el cierre'
            for q in qs: store.queries[q.query_id] = q
        elif alert.type == 'stockout_stock':
            data_inv, inventory_model = stockout_lookout.load_inventory(snapshot.cutoff)
            result = stockout_lookout.build(snapshot, data_inv, inventory_model, alert.episode) if data_inv is not None else None
            if result is None:
                raise HTTPException(409, ('without_evidence', 'El SKU ya no está bajo el mínimo ni tiene órdenes vencidas'))
            current, qs = result
            for field in ('title', 'metrics', 'impact', 'evidence_refs', 'confidence', 'severity'):
                setattr(alert, field, getattr(current, field))
            for q in qs: store.queries[q.query_id] = q
        elif alert.type in ('erosion_margin', 'price_outside_list'):
            result = margin_lookout.build(snapshot, alert.episode)
            if result is None:
                raise HTTPException(409, ('without_evidence', 'La causa ya no tiene evidencia al corte actual'))
            current, qs = result
            for field in ('title', 'metrics', 'impact', 'evidence_refs', 'confidence', 'severity', 'episode_status'):
                setattr(alert, field, getattr(current, field))
            for q in qs: store.queries[q.query_id] = q
    store.change_status(alert_id, AlertStatus.in_analysis, "orchestrator")
    schedule('analyze', alert_id, tasks)
    return alert


@app.post("/alerts/{alert_id}/decision", response_model=Alert, responses=ERROR_RESPONSES)
@with_data
@atomic
def decide(alert_id: str, decision: HumanDecision, tasks: BackgroundTasks) -> Alert:
    alert = _alert_or_404(alert_id)
    package = store.packages.get(alert_id)
    if alert.status != AlertStatus.proposal or package is None:
        raise HTTPException(409, ('invalid_transition', 'Solo se decide sobre una propuesta disponible'))
    if alert.episode_status not in ('active', 'under_observation'):
        raise HTTPException(409, ('closed_episode', 'El episodio está cerrado'))
    if (alert.data_version or decision.package_version is not None) and decision.package_version != package.package_version:
        raise HTTPException(409, ('obsolete_version', 'Revise la versión vigente de la propuesta'))
    roles = {r for a in package.alternatives for r in a.allowed_roles} or {'management', 'receivables'}
    if decision.role not in roles:
        raise HTTPException(409, ('action_not_allowed', 'El rol no puede decidir este plan'))
    if decision.action_id and package and decision.action_id not in {a.action_id for a in package.alternatives}:
        raise HTTPException(409, ("action_not_allowed", f"La acción {decision.action_id} no está entre las alternativas"))
    if decision.decision != 'reject':
        alternative = next(a for a in package.alternatives if a.action_id == decision.action_id)
        try:
            validate_action(alternative, decision.parameters if decision.parameters is not None else alternative.parameters)
            if alternative.allowed_roles and decision.role not in alternative.allowed_roles:
                raise ActionNotAllowed('El rol no está habilitado para esta alternativa')
            if decision.decision == 'approve' and decision.parameters is not None and decision.parameters != alternative.parameters:
                raise ActionNotAllowed('Guarde los cambios como una nueva versión antes de aprobar')
        except ActionNotAllowed as exc:
            raise HTTPException(409, ('action_not_allowed', str(exc))) from exc
    resume = orchestrator is not None and orchestrator.paused(alert_id)
    alert = store.alerts[alert_id]
    if alert.data_version and decision.decision != 'reject' and not resume:
        raise HTTPException(409, ('without_pause', 'El análisis debe terminar antes de decidir'))
    if resume:
        try:
            orchestrator.validate_decision(alert_id, decision)
        except ActionNotAllowed as exc:
            raise HTTPException(409, ("action_not_allowed", str(exc))) from exc
    if decision.decision == 'edit':
        alternative = next(a for a in package.alternatives if a.action_id == decision.action_id)
        previous_items = alternative.parameters
        alternative.parameters = decision.parameters
        package.package_version += 1
        store.record('edited_proposal', alert_id, {'package_version': package.package_version,
            'action_id': decision.action_id, 'parameters': decision.parameters, 'user': decision.user,
            'impact': 'not_quantified; nota/plazo no modifica condiciones comerciales'})
        store.decisions.append({'alert_id': alert_id, 'simulated_date': str(store.simulated_date),
                                  'recommended_action': package.recommendation.action_strategist_id,
                                  'previous_params': previous_items, **decision.model_dump(mode='json')})
        return alert
    try:
        alert = store.decide(alert_id, decision)
    except InvalidTransition as exc:
        raise HTTPException(409, ("invalid_transition", str(exc))) from exc
    if resume:
        schedule('resume', alert_id, tasks, decision)
    return alert


@app.get("/event_log", response_model=Log)
@atomic
def event_log(alert_id: str | None = None) -> Log:
    events = [e for e in store.event_log if alert_id is None or e.alert_id == alert_id]
    return Log(integrates=store.integrates_log(), events=events)


@app.get("/events", response_class=EventSourceResponse)
async def events() -> AsyncIterable[ServerSentEvent]:
    queue = store.subscribe()
    try:
        # Without a first byte, the frontend proxy holds the response and the browser does not mark the connection open.
        yield ServerSentEvent(comment='connected')
        while True:
            event, data = await queue.get()
            yield ServerSentEvent(event=event, data=data)
    finally:
        store.unsubscribe(queue)


@app.post('/alerts/{alert_id}/follow_ups', response_model=FollowUp, status_code=201)
@atomic
def record_follow_up(alert_id: str, input: InputFollowUp):
    alert = _alert_or_404(alert_id)
    if alert.type != 'churning_customer':
        raise HTTPException(409, ('incorrect_domain', 'Este seguimiento pertenece al caso comercial'))
    if input.date > store.simulated_date or input.date < alert.simulated_date:
        raise HTTPException(422, ('invalid_date', 'El seguimiento debe estar entre el corte de la alerta y la fecha de corte actual'))
    follow_up = FollowUp(**input.model_dump(), follow_up_id=uuid.uuid4().hex,
                              alert_id=alert_id, recorded_at=datetime.now(timezone.utc))
    store.follow_ups.setdefault(alert_id, []).append(follow_up)
    store.record('recorded_follow_up', alert_id, follow_up.model_dump(mode='json'))
    return follow_up


@app.get('/alerts/{alert_id}/follow_ups', response_model=FollowUps)
@atomic
def get_follow_up(alert_id: str):
    _alert_or_404(alert_id)
    return FollowUps(records=store.follow_ups.get(alert_id, []))


@app.post('/alerts/{alert_id}/reviewed', response_model=Alert, responses={**ERROR_RESPONSES, 403: {'model': Error}})
@atomic
def mark_reviewed(alert_id: str, input: NotificationReview):
    """Acknowledges the consulted version; it does not recover the loss nor run measures on the salesperson."""
    alert = _alert_or_404(alert_id)
    if alert.type != 'sale_below_cost':
        raise HTTPException(409, ('incorrect_domain', 'Solo las notificaciones de venta bajo costo se marcan como revisadas'))
    if input.role != 'management':
        raise HTTPException(403, ('role_not_allowed', 'La notificación es para la gerencia'))
    if input.generated_report_at and (alert.report is None or input.generated_report_at != alert.report.generated_at):
        raise HTTPException(409, ('updated_report', 'El informe cambió; revise la versión actual antes de marcarla como revisada'))
    if alert.episode_status == 'closed':
        return alert
    alert.episode_status = 'closed'
    alert.date_closure = store.simulated_date
    alert.reason_closure = input.note or 'Revisada por la gerencia'
    alert.closure_query_ids = list(alert.evidence_refs)
    store.record('reviewed_notification', alert_id, input.model_dump(mode='json'))
    store.publish('reviewed_notification', {'alert_id': alert_id})
    return alert


@app.post('/alerts/{alert_id}/closure', response_model=Alert)
@atomic
def close_episode(alert_id: str, input: EpisodeClosure):
    alert=_alert_or_404(alert_id)
    if alert.type not in ('churning_customer','growing_arrears'):
        raise HTTPException(409,('incorrect_domain','El cierre requiere un episodio de cliente'))
    if alert.status in ('in_analysis','approved'):
        raise HTTPException(409,('active_job','Espere a que termine el trabajo antes de cerrar'))
    allowed={'management','commercial'} if alert.type=='churning_customer' else {'management','receivables'}
    if input.role not in allowed:
        raise HTTPException(403,('role_not_allowed','El rol no corresponde al escenario'))
    for ident in input.query_ids:
        q=store.queries.get(ident)
        if q is None or q.cutoff_date!=store.simulated_date or q.parameters.get('customer_id')!=alert.entity.entity_id:
            raise HTTPException(422,('invalid_evidence','El cierre necesita evidencia actual del cliente'))
    if alert.episode_status=='closed':
        return alert
    alert.episode_status='closed'; alert.date_closure=store.simulated_date
    alert.reason_closure=input.reason; alert.closure_query_ids=input.query_ids
    store.record('closed_episode',alert_id,input.model_dump(mode='json'))
    return alert


@app.post('/alerts/{alert_id}/tasks/{step_id}', response_model=SandboxArtifact)
@atomic
def update_task(alert_id: str, step_id: str, input: TaskUpdate):
    alert=_alert_or_404(alert_id)
    if not alert.simulated_date<=input.date<=store.simulated_date:
        raise HTTPException(422,('invalid_date','La fecha debe estar dentro del período observable'))
    artifacts=[p for v in store.sandbox.values() if v.get('alert_id')==alert_id
                for p in v['artifacts']]
    task=next((p for p in artifacts if p.get('step_id')==step_id),None)
    if task is None:
        raise HTTPException(404,('task_not_found','No existe una tarea aprobada con ese identificador'))
    owner=task['owner'].lower()
    if input.role!='management' and input.role not in owner:
        raise HTTPException(403,('role_not_allowed','Solo el responsable o el CFO puede registrar la tarea'))
    if task['status']=='realized':
        return task
    for dependency in task.get('depends_of',[]):
        previous=next((p for p in artifacts if p.get('step_id')==dependency),None)
        if not previous or previous['status']!='realized' or previous.get('realization_date','')>str(input.date):
            raise HTTPException(409,('pending_dependency','Complete los pasos previos en orden cronológico'))
    task.update(status=input.status,realization_date=str(input.date),result=input.note,user=input.user)
    store.record('updated_task',alert_id,{'step_id':step_id,**input.model_dump(mode='json')})
    if input.status=='realized' and task['type']=='contact_draft':
        follow_up=FollowUp(date=input.date,type='contact',note=input.note,user=input.user,
            follow_up_id=uuid.uuid4().hex,alert_id=alert_id,recorded_at=datetime.now(timezone.utc))
        store.follow_ups.setdefault(alert_id,[]).append(follow_up)
    return task


@app.post('/alerts/{alert_id}/offer', response_model=AlertDetail)
@with_data
@atomic
def prepare_offer(alert_id: str, request: OfferRequest):
    from agents.offers import simulate
    from contracts.package import ActionStep
    alert=_alert_or_404(alert_id); package=store.packages.get(alert_id)
    if alert.type!='churning_customer' or alert.status!='proposal' or not package or source is None:
        raise HTTPException(409,('without_proposal','Se requiere una propuesta comercial con fuente disponible'))
    if request.package_version!=package.package_version or package.cutoff_date!=store.simulated_date or alert.episode_status not in ('active','under_observation'):
        raise HTTPException(409,('obsolete_context','Actualice el análisis y la versión antes de simular'))
    alternative=next((a for a in package.alternatives if a.action_id==request.action_id),None)
    if not alternative or not alternative.steps:
        raise HTTPException(422,('invalid_plan','Seleccione un plan comercial con pasos'))
    snapshot=source(store.simulated_date)
    if snapshot.version!=package.data_version:
        raise HTTPException(409,('obsolete_context','Los datos cambiaron; vuelva a analizar'))
    try:
        q, offer=simulate(snapshot,alert.entity.entity_id,request)
    except ValueError as exc:
        raise HTTPException(422,('offer_not_allowed',str(exc))) from exc
    store.queries[q.query_id]=q
    alternative.steps=[p for p in alternative.steps if p.type!='draft_offer']
    alternative.steps.append(ActionStep(step_id=f'{alternative.action_id}-offer',type='draft_offer',
        description='Revisar la oferta calculada antes de comunicarla; no garantiza recuperación.',
        owner='Comercial',depends_of=[alternative.steps[-1].step_id]))
    alternative.parameters={**alternative.parameters,'offer':offer}
    alternative.expected_impact.query_ids=list(dict.fromkeys([*alternative.expected_impact.query_ids,q.query_id]))
    alternative.consequences={'margin':'Margen de la oferta calculado en el anexo; beneficio de retención desconocido.',
        'box':'Contado' if request.cash else 'Incrementa exposición de crédito si se formaliza.',
        'customers':'Un incentivo puede subsidiar compras existentes; no se estima conversión.',
        'operation':'Stock observado, sin reserva ni compromiso de entrega.'}
    package.package_version+=1
    store.record('simulated_offer',alert_id,{'package_version':package.package_version,
        'request':request.model_dump(mode='json'),'query_id':q.query_id})
    return alert_detail(alert_id)
