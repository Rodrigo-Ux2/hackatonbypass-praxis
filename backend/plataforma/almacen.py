"""Estado en memoria de la API mientras no existan Vigía y base de datos de aplicación.

ponytail: todo vive en memoria y se pierde al reiniciar; Plataforma lo reemplaza por Postgres
(alertas, bitácora, memoria, sandbox y checkpointer de LangGraph) en un solo cambio.
"""

import asyncio
import hashlib
import json
import threading
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from contratos.alerta import Alerta, CambioEstado, EstadoAlerta, transicion_valida
from contratos.api import EventoBitacora
from contratos.consulta import ConsultaRegistrada
from contratos.paquete import DecisionHumana, DecisionPackage, RechazoPrevio, TipoDecision
from contratos.seguimiento import Seguimiento
from plataforma.persistencia import RepositorioPostgres, serializable

DATOS_EJEMPLO = Path(__file__).with_name("datos_ejemplo.json")
FECHA_INICIO = date(2025, 10, 1)
FECHA_FIN = date(2026, 9, 30)
HUELLA_INICIAL = "0" * 64


class TransicionInvalida(Exception):
    pass


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _huella(anterior: str, cuerpo: dict[str, Any]) -> str:
    return hashlib.sha256((anterior + json.dumps(cuerpo, sort_keys=True, default=str)).encode()).hexdigest()


class Almacen:
    def __init__(self, app_url: str | None = None, ejemplos: bool = True) -> None:
        # El grafo corre en otro hilo: el candado protege estados y la cadena de huellas.
        self._candado = threading.RLock()
        self._suscriptores: dict[asyncio.Queue, asyncio.AbstractEventLoop] = {}
        self._repositorio = RepositorioPostgres(app_url) if app_url else None
        self._local = threading.local()
        self.ejemplos = ejemplos
        self._cargar()
        with self.transaccion():
            pass

    def _cargar(self) -> None:
        crudo = json.loads(DATOS_EJEMPLO.read_text(encoding="utf-8"))
        self.alertas = {a["alert_id"]: Alerta.model_validate(a) for a in crudo["alertas"]}
        self.paquetes = {p["alert_id"]: DecisionPackage.model_validate(p) for p in crudo["paquetes"]}
        self.consultas = {c["query_id"]: ConsultaRegistrada.model_validate(c) for c in crudo["consultas"]}
        self.fecha_simulada = date.fromisoformat(crudo["fecha_corte"])
        self.bitacora: list[EventoBitacora] = []
        # Memoria de decisiones: motivos de rechazo por "tipo:entidad".
        self.memoria: dict[str, list[RechazoPrevio]] = {}
        # Acciones ejecutadas en sandbox, por clave de idempotencia "alerta:accion".
        self.sandbox: dict[str, dict[str, Any]] = {}
        self.seguimientos: dict[str, list[Seguimiento]] = {}
        self.decisiones: list[dict[str, Any]] = []
        self.hilos: dict[str, str] = {}
        self.trabajos: dict[str, dict[str, Any]] = {}
        if not self.ejemplos:
            self.alertas.clear(); self.paquetes.clear(); self.consultas.clear()
            self.fecha_simulada = FECHA_INICIO

    @property
    def persistente(self):
        return self._repositorio is not None

    def _snapshot(self):
        return serializable({k:getattr(self,k) for k in ('alertas','paquetes','consultas','fecha_simulada',
            'bitacora','memoria','sandbox','seguimientos','decisiones','hilos','trabajos')})

    def _restaurar(self,d):
        for nombre,tipo in [('alertas',Alerta),('paquetes',DecisionPackage),('consultas',ConsultaRegistrada)]:
            setattr(self,nombre,{k:tipo.model_validate(v) for k,v in d[nombre].items()})
        self.fecha_simulada=date.fromisoformat(d['fecha_simulada'])
        self.bitacora=[EventoBitacora.model_validate(x) for x in d['bitacora']]
        self.memoria={k:[RechazoPrevio.model_validate(x) for x in v] for k,v in d['memoria'].items()}
        self.seguimientos={k:[Seguimiento.model_validate(x) for x in v] for k,v in d.get('seguimientos',{}).items()}
        for k,default in [('sandbox',{}),('decisiones',[]),('hilos',{}),('trabajos',{})]: setattr(self,k,d.get(k,default))

    @contextmanager
    def transaccion(self):
        with self._candado:
            if getattr(self._local,'activa',False):
                yield
                return
            self._local.activa=True
            anterior=self._snapshot()
            try:
                if not self._repositorio:
                    yield
                    return
                with self._repositorio.unidad() as (c,d):
                    self._local.conexion=c
                    if d is not None: self._restaurar(d)
                    yield
                    self._repositorio.guardar(c,self._snapshot(),self.bitacora)
            except BaseException:
                self._restaurar(anterior)
                raise
            finally:
                self._local.activa=False
                self._local.conexion=None

    def encolar(self,tipo,alert_id,datos=None):
        existente=next((t for t in self.trabajos.values() if t['tipo']==tipo and t['alert_id']==alert_id
                        and (tipo != 'informar' or t['datos'] == (datos or {}))
                        and t['estado'] in ('pendiente','ejecutando')),None)
        if existente:
            return existente['id']
        clave=f"{tipo}:{alert_id}:{uuid.uuid4().hex}"
        self.trabajos.setdefault(clave,{'id':clave,'tipo':tipo,'alert_id':alert_id,'datos':datos or {},
            'estado':'pendiente','intentos':0,'lease_hasta':None})
        return clave

    # --- reloj
    def avanzar(self, dias: int) -> date:
        with self._candado:
            self.fecha_simulada = min(self.fecha_simulada + timedelta(days=dias), FECHA_FIN)
            self.registrar("reloj_avanzado", None, {"fecha_simulada": self.fecha_simulada.isoformat()})
            return self.fecha_simulada

    def reiniciar(self, dia: date | None) -> date:
        with self._candado:
            if any(t['estado']=='ejecutando' for t in self.trabajos.values()):
                raise TransicionInvalida('Espere a que termine el trabajo en curso antes de reiniciar')
            if self.persistente and getattr(self._local,'conexion',None):
                from psycopg.types.json import Jsonb
                self._local.conexion.execute('INSERT INTO centinela_app.simulaciones(id,contenido) VALUES(%s,%s)',
                                            (uuid.uuid4(),Jsonb(self._snapshot())))
            auditoria = self.bitacora if self.persistente else []
            self._cargar()
            self.bitacora = auditoria
            self.fecha_simulada = dia or self.fecha_simulada
            self.registrar("simulacion_reiniciada", None, {"fecha_simulada": self.fecha_simulada.isoformat()})
            return self.fecha_simulada

    # --- alertas
    def cambiar_estado(self, alert_id: str, hacia: EstadoAlerta, actor: str) -> Alerta:
        with self._candado:
            alerta = self.alertas[alert_id]
            if not transicion_valida(alerta.estado, hacia):
                raise TransicionInvalida(f"No se puede pasar de {alerta.estado} a {hacia}")
            desde = alerta.estado
            alerta.estado = hacia
            alerta.historial_estados.append(CambioEstado(estado=hacia, actor=actor, en=_ahora()))
            self.registrar("cambio_estado", alert_id, {"desde": desde, "hacia": hacia, "actor": actor})
        self.publicar("alerta_estado", {"alert_id": alert_id, "desde": desde, "hacia": hacia})
        return alerta

    def decidir(self, alert_id: str, decision: DecisionHumana) -> Alerta:
        with self._candado:
            if self.alertas[alert_id].estado != EstadoAlerta.propuesta:
                raise TransicionInvalida("Solo se decide sobre alertas en estado propuesta")
            paquete=self.paquetes.get(alert_id)
            if paquete and decision.version_paquete is not None and decision.version_paquete!=paquete.version_paquete:
                raise TransicionInvalida('La versión del paquete cambió; revise la propuesta actual')
            if self.alertas[alert_id].cerrada_por_recompra and decision.decision!='rechazar':
                raise TransicionInvalida('El cliente ya recompró; esta propuesta quedó obsoleta')
            hacia = EstadoAlerta.rechazada if decision.decision == TipoDecision.rechazar else EstadoAlerta.aprobada
            alerta = self.cambiar_estado(alert_id, hacia, actor=decision.usuario)
            self.registrar("decision_humana", alert_id, decision.model_dump(mode="json"))
            self.decisiones.append({'decision_id':uuid.uuid4().hex,'alert_id':alert_id,
                'fecha_simulada':str(self.fecha_simulada),'version_paquete':paquete.version_paquete if paquete else None,
                **decision.model_dump(mode='json')})
            return alerta

    # --- memoria de decisiones
    @staticmethod
    def _clave_memoria(alerta: Alerta) -> str:
        return f"{alerta.tipo}:{alerta.entidad.entidad_id}"

    def recordar_rechazo(self, alerta: Alerta, motivo: str) -> None:
        with self._candado:
            previo = RechazoPrevio(alert_id=alerta.alert_id, motivo=motivo, decidido_en=_ahora())
            self.memoria.setdefault(self._clave_memoria(alerta), []).append(previo)

    def rechazos(self, alerta: Alerta) -> list[RechazoPrevio]:
        return list(self.memoria.get(self._clave_memoria(alerta), []))

    # --- bitácora encadenada
    def registrar(self, tipo: str, alert_id: str | None, datos: dict[str, Any]) -> EventoBitacora:
        with self._candado:
            anterior = self.bitacora[-1].huella if self.bitacora else HUELLA_INICIAL
            cuerpo = {"secuencia": len(self.bitacora) + 1, "tipo": tipo, "alert_id": alert_id, "datos": datos, "en": _ahora()}
            evento = EventoBitacora(**cuerpo, huella_anterior=anterior, huella=_huella(anterior, cuerpo))
            self.bitacora.append(evento)
            return evento

    def bitacora_integra(self) -> bool:
        anterior = HUELLA_INICIAL
        for e in self.bitacora:
            cuerpo = e.model_dump(exclude={"huella_anterior", "huella"})
            if e.huella_anterior != anterior or e.huella != _huella(anterior, cuerpo):
                return False
            anterior = e.huella
        return True

    # --- eventos en vivo
    def suscribir(self) -> asyncio.Queue:
        cola: asyncio.Queue = asyncio.Queue(maxsize=100)
        self._suscriptores[cola] = asyncio.get_running_loop()
        return cola

    def desuscribir(self, cola: asyncio.Queue) -> None:
        self._suscriptores.pop(cola, None)

    def publicar(self, evento: str, datos: dict[str, Any]) -> None:
        # Puede llamarse desde el hilo del grafo: cada cola se alimenta dentro de su propio event loop.
        for cola, loop in list(self._suscriptores.items()):
            try:
                loop.call_soon_threadsafe(self._encolar, cola, (evento, datos))
            except RuntimeError:
                self.desuscribir(cola)

    def _encolar(self, cola: asyncio.Queue, item: tuple[str, dict[str, Any]]) -> None:
        try:
            cola.put_nowait(item)
        except asyncio.QueueFull:
            self.desuscribir(cola)
