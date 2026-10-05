"""Support endpoints; importing the application inside the handler avoids duplicated state."""
import logging
import os

import psycopg
from fastapi import APIRouter, HTTPException
from fastapi.sse import EventSourceResponse, ServerSentEvent

from agents.assistant import Context, respond, respond_basic
from agents.models import ClaudeAnthropic
from agents.errors import AgentFailure
from contracts.chat import ChatRequest, DemoConfig, ChatResponse
from contracts.usage import AIUsage

router=APIRouter()
log=logging.getLogger(__name__)


@router.get('/ai-usage', response_model=AIUsage)
def ai_usage():
    from core import app as api
    from core.usage import summarize
    with api.store.transaction():
        return summarize(api.store.event_log, persistent=api.store.persistent)


@router.get('/config',response_model=DemoConfig)
def config():
    return DemoConfig(rules={
        'churn':'>3 intervalos entre pedidos no cancelados, mínimo 10 pedidos; comparación sin redondeo.',
        'arrears':'>15 días vencido o saldo sobre cupo o aumento >50% del plazo observado de pago.',
        'discounts':'Control semanal por vendedor conforme a COM-POL-002; descuento efectivo y aprobación especial.',
        'stockout':'Cobertura = existencia ÷ salidas de 30 días contra el mínimo de su clase (A 10, B 7, C 5 días); crítico con '
                  'menos de 5 días y pedidos pendientes; orden vencida sin llegar (OPE-POL-007). El peligro se proyecta con '
                  'LightGBM contra la próxima llegada; JEV valida el peligro y evalúa cada opción de reposición.',
        'below_cost':'Cada línea facturada con valor neto menor que cantidad por costo unitario avisa en Bandeja '
                     'y en vivo al evaluar las ventas. Informe inmediato con pérdida, posible causa y margen bruto '
                     'del vendedor de 30 días; Claude lo redacta en segundo plano. COM-POL-002 exige aprobación '
                     'escrita de Gerencia General. Gravedad orientativa: media desde 1% y alta desde 5% del margen, '
                     'o alta cuando no hay margen positivo; estos umbrales no vienen de la política.',
        'margin':'Alza de costo >5% sin ajuste de lista en 10 días hábiles (OPE-POL-007; salto a Bandeja, acumulado a Digest); '
                 'precio bajo la lista sin descuento registrado; caída >3 puntos del margen de 7 días frente a 8 semanas '
                 '(metricas.yaml) atribuida con el puente contable.'},
        authorities={'management':'CFO: aprueba planes dentro de política; no concede excepciones implícitas.',
            'commercial_management':'Excepciones de descuento dentro del máximo especial de COM-POL-002.',
            'financial_direction':'Excepción expresa por exceso de cupo; no levanta bloqueos por mora.',
            'general_management':'Venta bajo costo requiere atribución específica de Gerencia General.'},
        limitations=['Aprobar genera tareas y borradores; Centinela no modifica precios, órdenes ni pedidos.',
            'El inicio de sesión corporativo no está integrado: la identidad se declara por rol.',
            'No se alteran umbrales en el perfil oficial.', 'Cupo y atributos del catálogo son la foto actual.'])


@router.post('/chat',response_class=EventSourceResponse,
    responses={200: {'model': ChatResponse, 'description': 'SSE: estado, respuesta (payload RespuestaChat), error y fin.'}})
def chat(request:ChatRequest):
    from core import app as api
    with api.store.transaction():
        cutoff=api.store.simulated_date
        context=api._alert_or_404(request.alert_id) if request.alert_id else None
        cid=context.entity.entity_id if context and context.entity.entity_type=='customer' else None
    if api.source is None:
        raise HTTPException(503,('without_source','Configure una fuente para consultar datos'))
    ctx=Context(cutoff=cutoff,snapshot=api.source,alerts=api.list_alerts,control=_control,alert=context)
    def events():
        yield ServerSentEvent(event='status',data={'message':'Consultando evidencia de solo lectura'})
        try:
            response,reason=None,'El asistente con IA no está configurado; respondo con la consulta más cercana del catálogo.'
            if os.getenv('ANTHROPIC_API_KEY'):
                steps=respond(request.question,request.history,ctx,
                                ClaudeAnthropic(record_use=api.store.record_ai_use))
                try:
                    while True:
                        yield ServerSentEvent(event='status',data={'message':next(steps)})
                except StopIteration as end:
                    response=end.value
                except AgentFailure as failure:
                    # Without a model (key, quota, network) the chat keeps answering from the local catalog.
                    log.warning('Asistente no disponible (%s): %s',failure.code,failure.message)
                    reason='El asistente con IA no está disponible en este momento; respondo con la consulta más cercana del catálogo.'
            if response is None:
                response=respond_basic(request.question,cid,ctx,reason)
            entry={'query_ids':[q.query_id for q in response.queries],'policies':[p.id for p in response.policies],
                   'tools':response.tools,'mode':response.mode,'category':response.category}
            try:
                with api.store.transaction():
                    if api.store.simulated_date!=cutoff:
                        raise ValueError('La fecha de corte cambió; repita la consulta')
                    for q in response.queries:api.store.queries[q.query_id]=q
                    api.store.record('queried_chat',request.alert_id,entry)
            except psycopg.Error:
                # A busy database must not cost the person their answer: the record stays in the log.
                log.warning('No se pudo registrar la consulta del chat en la bitácora: %s',entry,exc_info=True)
            yield ServerSentEvent(event='response',data=response.model_dump(mode='json'))
        except (ValueError,AgentFailure) as exc:
            yield ServerSentEvent(event='error',data={'message':str(exc)})
        except Exception:
            log.exception('Chat no disponible')
            yield ServerSentEvent(event='error',data={'message':'No se pudo consultar la fuente. Revise su disponibilidad.'})
        yield ServerSentEvent(event='end',data={})
    return events()


def _control(area):
    """Same control as its screen; an availability error returns to the assistant as data, not as a failure."""
    import psycopg
    from core import app as api
    function={'receivables':api.receivables_control,'margin':api.margin_control,'discounts':api.discounts_control,
             'stockout':api.replenishment_risk}[area]
    try:
        return function().model_dump(mode='json')
    except HTTPException as exc:
        raise ValueError(exc.detail[1] if isinstance(exc.detail,tuple) else str(exc.detail)) from exc
    except psycopg.Error as exc:
        raise ValueError('No se pudo consultar la base de datos para este control') from exc
