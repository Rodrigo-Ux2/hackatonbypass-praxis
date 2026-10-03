import asyncio
import threading

from contratos.alerta import EstadoAlerta, transicion_valida
from plataforma.app import almacen


def test_error_permite_reintentar_el_analisis():
    assert transicion_valida(EstadoAlerta.error, EstadoAlerta.en_analisis)


def test_a0001_arranca_nueva_y_sin_paquete():
    assert almacen.alertas["A-0001"].estado == EstadoAlerta.nueva
    assert "A-0001" not in almacen.paquetes


def test_memoria_de_rechazos_por_tipo_y_entidad():
    alerta = almacen.alertas["A-0001"]
    almacen.recordar_rechazo(alerta, "El cliente firmó un acuerdo de pago la semana pasada")
    assert [r.motivo for r in almacen.rechazos(alerta)] == ["El cliente firmó un acuerdo de pago la semana pasada"]
    assert almacen.rechazos(almacen.alertas["A-0005"]) == []


def test_publicar_desde_otro_hilo_llega_a_la_cola():
    async def escuchar():
        cola = almacen.suscribir()
        hilo = threading.Thread(target=almacen.publicar, args=("paso_agente", {"nodo": "analista"}))
        hilo.start()
        hilo.join()
        try:
            return await asyncio.wait_for(cola.get(), timeout=1)
        finally:
            almacen.desuscribir(cola)

    assert asyncio.run(escuchar()) == ("paso_agente", {"nodo": "analista"})


def test_reiniciar_limpia_memoria_y_sandbox():
    alerta = almacen.alertas["A-0001"]
    almacen.recordar_rechazo(alerta, "Motivo de prueba suficiente")
    almacen.sandbox["A-0001:x"] = {"clave": "A-0001:x"}
    almacen.reiniciar(None)
    assert almacen.rechazos(alerta) == [] and almacen.sandbox == {}
