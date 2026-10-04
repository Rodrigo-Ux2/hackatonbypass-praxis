"""Endpoints de soporte; importar la aplicación dentro del handler evita estado duplicado."""
import os
from fastapi import APIRouter, HTTPException
from fastapi.sse import EventSourceResponse, ServerSentEvent

from agentes.chat import seleccionar, consultar
from agentes.modelos import ClaudeAnthropic
from agentes.errores import FalloAgente
from contratos.chat import SolicitudChat, ConfiguracionDemo, RespuestaChat
from contratos.consumo import ConsumoIA

router=APIRouter()


@router.get('/consumo-ia', response_model=ConsumoIA)
def consumo_ia():
    from plataforma import app as api
    from plataforma.consumo import resumir
    with api.almacen.transaccion():
        return resumir(api.almacen.bitacora, persistente=api.almacen.persistente)


@router.get('/config',response_model=ConfiguracionDemo)
def configuracion():
    return ConfiguracionDemo(reglas={
        'churn':'>3 intervalos entre pedidos no cancelados, mínimo 10 pedidos; comparación sin redondeo.',
        'mora':'>15 días vencido o saldo sobre cupo o aumento >50% del plazo observado de pago.',
        'descuentos':'Control semanal por vendedor conforme a COM-POL-002; descuento efectivo y aprobación especial.',
        'quiebre':'Cobertura = existencia ÷ salidas de 30 días contra el mínimo de su clase (A 10, B 7, C 5 días); crítico con '
                  'menos de 5 días y pedidos pendientes; orden vencida sin llegar (OPE-POL-007). El peligro se proyecta con '
                  'LightGBM contra la próxima llegada; JEV valida el peligro y evalúa cada opción de reposición.',
        'bajo_costo':'Cada línea facturada con valor neto menor que cantidad por costo unitario avisa en Bandeja '
                     'y en vivo al evaluar las ventas. Informe inmediato con pérdida, posible causa y margen bruto '
                     'del vendedor de 30 días; Claude lo redacta en segundo plano. COM-POL-002 exige aprobación '
                     'escrita de Gerencia General. Gravedad orientativa: media desde 1% y alta desde 5% del margen, '
                     'o alta cuando no hay margen positivo; estos umbrales no vienen de la política.',
        'margen':'Alza de costo >5% sin ajuste de lista en 10 días hábiles (OPE-POL-007; salto a Bandeja, acumulado a Digest); '
                 'precio bajo la lista sin descuento registrado; caída >3 puntos del margen de 7 días frente a 8 semanas '
                 '(metricas.yaml) atribuida con el puente contable.'},
        autoridades={'gerencia':'CFO: aprueba planes dentro de política; no concede excepciones implícitas.',
            'gerencia_comercial':'Excepciones de descuento dentro del máximo especial de COM-POL-002.',
            'direccion_financiera':'Excepción expresa por exceso de cupo; no levanta bloqueos por mora.',
            'gerencia_general':'Venta bajo costo requiere atribución específica de Gerencia General.'},
        limitaciones=['Aprobar genera tareas y borradores; Centinela no modifica precios, órdenes ni pedidos.',
            'El inicio de sesión corporativo no está integrado: la identidad se declara por rol.',
            'No se alteran umbrales en el perfil oficial.', 'Cupo y atributos del catálogo son la foto actual.'])


@router.post('/chat',response_class=EventSourceResponse,
    responses={200: {'model': RespuestaChat, 'description': 'SSE: estado, respuesta (payload RespuestaChat), error y fin.'}})
def chat(solicitud:SolicitudChat):
    from plataforma import app as api
    with api.almacen.transaccion():
        corte=api.almacen.fecha_simulada
        contexto=api._alerta_o_404(solicitud.alert_id) if solicitud.alert_id else None
        cid=contexto.entidad.entidad_id if contexto and contexto.entidad.tipo_entidad=='cliente' else None
    if api.fuente is None:
        raise HTTPException(503,('sin_fuente','Configure una fuente para consultar datos'))
    def eventos():
        yield ServerSentEvent(event='estado',data={'mensaje':'Consultando evidencia de solo lectura'})
        try:
            modelo=ClaudeAnthropic(registrar_uso=api.almacen.registrar_uso_ia) if os.getenv('ANTHROPIC_API_KEY') else None
            plan=seleccionar(solicitud.pregunta,cid,modelo)
            if plan.hasta and plan.hasta>corte:
                raise ValueError('No se permiten consultas posteriores a la fecha de corte')
            snapshot=api.fuente(plan.hasta or corte)
            respuesta=consultar(plan,snapshot)
            with api.almacen.transaccion():
                if api.almacen.fecha_simulada!=corte:
                    raise ValueError('La fecha de corte cambió; repita la consulta')
                for q in respuesta.consultas:api.almacen.consultas[q.query_id]=q
                api.almacen.registrar('chat_consultado',solicitud.alert_id,
                    {'consulta':plan.model_dump(mode='json'),'query_ids':[q.query_id for q in respuesta.consultas],
                     'modo':'modelo_selector' if modelo else 'catalogo_local'})
            yield ServerSentEvent(event='respuesta',data=respuesta.model_dump(mode='json'))
        except (ValueError,FalloAgente) as exc:
            yield ServerSentEvent(event='error',data={'mensaje':str(exc)})
        except Exception:
            yield ServerSentEvent(event='error',data={'mensaje':'No se pudo consultar la fuente. Revise su disponibilidad.'})
        yield ServerSentEvent(event='fin',data={})
    return eventos()
