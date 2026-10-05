import asyncio
import threading

from contracts.alert import AlertStatus, valid_transition
from core.app import store


def test_error_allows_retrying_the_analysis():
    assert valid_transition(AlertStatus.error, AlertStatus.in_analysis)


def test_a0001_starts_new_and_without_package():
    assert store.alerts["A-0001"].status == AlertStatus.new
    assert "A-0001" not in store.packages


def test_rejection_memory_by_type_and_entity():
    alert = store.alerts["A-0001"]
    store.remember_rejection(alert, "El cliente firmó un acuerdo de pago la semana pasada")
    assert [r.reason for r in store.rejections(alert)] == ["El cliente firmó un acuerdo de pago la semana pasada"]
    assert store.rejections(store.alerts["A-0005"]) == []


def test_publishing_from_another_thread_reaches_the_queue():
    async def listen():
        queue = store.subscribe()
        thread = threading.Thread(target=store.publish, args=("agent_step", {"node": "analyst"}))
        thread.start()
        thread.join()
        try:
            return await asyncio.wait_for(queue.get(), timeout=1)
        finally:
            store.unsubscribe(queue)

    assert asyncio.run(listen()) == ("agent_step", {"node": "analyst"})


def test_restart_clears_memory_and_sandbox():
    alert = store.alerts["A-0001"]
    store.remember_rejection(alert, "Motivo de prueba suficiente")
    store.sandbox["A-0001:x"] = {"key": "A-0001:x"}
    store.restart(None)
    assert store.rejections(alert) == [] and store.sandbox == {}
