from fastapi.testclient import TestClient

from agentes.orquestador import Orquestador
from contratos.alerta import EstadoAlerta, transicion_valida
from plataforma import app as aplicacion
from plataforma.app import almacen, app
from tests.falsos import ClaudeFalso, guion_ok

cliente = TestClient(app)
USUARIO = {"usuario": "gerente", "rol": "gerencia"}


def test_datos_de_ejemplo_cumplen_contratos_y_referencias():
    assert almacen.alertas
    for alerta in almacen.alertas.values():
        refs = set(alerta.evidence_refs) | set(alerta.impacto.query_ids) | {m.query_id for m in alerta.metricas}
        assert refs <= almacen.consultas.keys(), alerta.alert_id


def test_paquete_de_prueba_cita_consultas_existentes(propuesta_a0001):
    paquete = almacen.paquetes["A-0001"]
    assert {a.query_id for a in paquete.afirmaciones} <= almacen.consultas.keys()


def test_bandeja_ordenada_por_impacto_y_total():
    cuerpo = cliente.get("/alertas", params={"bandeja": "bandeja"}).json()
    montos = [a["impacto"]["monto_cop"] for a in cuerpo["alertas"]]
    assert montos == sorted(montos, reverse=True)
    assert cuerpo["total_en_riesgo_cop"] == sum(montos)
    assert all(a["bandeja"] == "bandeja" for a in cuerpo["alertas"])


def test_detalle_trae_paquete_y_consultas_citadas(propuesta_a0001):
    cuerpo = cliente.get("/alertas/A-0001").json()
    citadas = {a["query_id"] for a in cuerpo["paquete"]["afirmaciones"]}
    assert citadas <= {c["query_id"] for c in cuerpo["consultas"]}


def test_alerta_inexistente_devuelve_error_uniforme():
    r = cliente.get("/alertas/NO-EXISTE")
    assert r.status_code == 404
    assert r.json()["codigo"] == "no_encontrada"


def test_aprobar_cambia_estado_y_queda_en_bitacora_integra(propuesta_a0001):
    r = cliente.post("/alertas/A-0001/decision", json={"decision": "aprobar", "accion_id": "pedidos_solo_contado", **USUARIO})
    assert r.status_code == 200 and r.json()["estado"] == "aprobada"
    bit = cliente.get("/bitacora", params={"alert_id": "A-0001"}).json()
    assert bit["integra"] is True
    assert {e["tipo"] for e in bit["eventos"]} == {"cambio_estado", "decision_humana"}


def test_rechazar_sin_motivo_es_invalido(propuesta_a0001):
    r = cliente.post("/alertas/A-0001/decision", json={"decision": "rechazar", **USUARIO})
    assert r.status_code == 422 and r.json()["codigo"] == "validacion"


def test_decidir_fuera_de_propuesta_es_conflicto():
    r = cliente.post("/alertas/A-0003/decision", json={"decision": "rechazar", "motivo": "No aplica en esta bodega", **USUARIO})
    assert r.status_code == 409 and r.json()["codigo"] == "transicion_invalida"


def test_accion_fuera_de_alternativas_es_conflicto(propuesta_a0001):
    r = cliente.post("/alertas/A-0001/decision", json={"decision": "aprobar", "accion_id": "bloquear_todo", **USUARIO})
    assert r.status_code == 409 and r.json()["codigo"] == "accion_no_permitida"


def test_bitacora_detecta_manipulacion(propuesta_a0001):
    cliente.post("/alertas/A-0001/decision", json={"decision": "aprobar", "accion_id": "pedidos_solo_contado", **USUARIO})
    almacen.bitacora[0].datos["hacia"] = "rechazada"
    assert cliente.get("/bitacora").json()["integra"] is False


def test_reloj_no_pasa_del_ultimo_dia():
    almacen.reiniciar(None)
    assert cliente.post("/simulacion/avanzar", params={"dias": 5}).json()["fecha_simulada"] == "2026-09-30"
    assert cliente.post("/simulacion/reiniciar", params={"dia": "2027-01-01"}).status_code == 422


def test_ciclo_de_vida():
    assert transicion_valida(EstadoAlerta.propuesta, EstadoAlerta.aprobada)
    assert not transicion_valida(EstadoAlerta.nueva, EstadoAlerta.aprobada)
    assert transicion_valida(EstadoAlerta.resuelta, EstadoAlerta.error)



def _con_orquestador_falso(monkeypatch):
    def evidencia(alerta, escenario):
        return [almacen.consultas[q] for q in ("Q-0001", "Q-0002", "Q-0003")]
    monkeypatch.setattr(aplicacion, "orquestador", Orquestador(ClaudeFalso(guion_ok()), almacen, evidencia))


def test_analizar_sin_credenciales_responde_503(monkeypatch):
    monkeypatch.setattr(aplicacion, "orquestador", None)
    r = cliente.post("/alertas/A-0001/analizar")
    assert r.status_code == 503 and r.json()["codigo"] == "sin_credenciales"


def test_analizar_tipo_no_soportado_es_conflicto(monkeypatch):
    _con_orquestador_falso(monkeypatch)
    r = cliente.post("/alertas/A-0007/analizar")
    assert r.status_code == 409 and r.json()["codigo"] == "tipo_no_soportado"


def test_analizar_y_aprobar_extremo_a_extremo(monkeypatch):
    _con_orquestador_falso(monkeypatch)
    assert cliente.post("/alertas/A-0001/analizar").status_code == 202
    detalle = cliente.get("/alertas/A-0001").json()
    assert detalle["alerta"]["estado"] == "propuesta" and detalle["paquete"]["recomendacion"]["estratega_accion_id"]
    r = cliente.post("/alertas/A-0001/decision", json={"decision": "aprobar", "accion_id": "pedidos_solo_contado", **USUARIO})
    assert r.status_code == 200
    assert cliente.get("/alertas/A-0001").json()["alerta"]["estado"] == "ejecutada"


def test_reanalizar_propuesta_genera_otra_version(monkeypatch):
    _con_orquestador_falso(monkeypatch)
    cliente.post("/alertas/A-0001/analizar")
    version = almacen.paquetes['A-0001'].version_paquete
    _con_orquestador_falso(monkeypatch)
    r = cliente.post("/alertas/A-0001/analizar")
    assert r.status_code == 202
    assert almacen.paquetes['A-0001'].version_paquete == version + 1


def test_decision_durante_el_analisis_es_conflicto(monkeypatch):
    _con_orquestador_falso(monkeypatch)
    almacen.cambiar_estado("A-0001", EstadoAlerta.en_analisis, "prueba")
    r = cliente.post("/alertas/A-0001/decision", json={"decision": "aprobar", "accion_id": "pedidos_solo_contado", **USUARIO})
    assert r.status_code == 409 and r.json()["codigo"] == "transicion_invalida"


def test_editar_con_parametros_no_permitidos_es_conflicto(monkeypatch):
    _con_orquestador_falso(monkeypatch)
    cliente.post("/alertas/A-0001/analizar")
    r = cliente.post("/alertas/A-0001/decision", json={
        "decision": "editar", "accion_id": "pedidos_solo_contado", "parametros": {"cliente_id": "C9999"}, **USUARIO})
    assert r.status_code == 409 and r.json()["codigo"] == "accion_no_permitida"
    assert cliente.get("/alertas/A-0001").json()["alerta"]["estado"] == "propuesta"
