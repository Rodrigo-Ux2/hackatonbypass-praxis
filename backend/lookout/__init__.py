"""Lookout: deterministic detection over the views at the simulated day (plan, section 8; ADR-01)."""

import os
from collections.abc import Callable
from datetime import date, timedelta

import psycopg

from agents.queries import connect
from contracts.alert import Alert, AlertType
from data.customers import configured_source
from lookout.receivables import detect_receivables
from lookout.detection import Detection
from lookout.arrears import detect_arrears
from lookout.results import VERIFIERS, SNAPSHOT_VERIFIERS, Review

# Order matters: the trend alert is created before the receivables detectors are suppressed or merged into it.
DETECTORS = {AlertType.growing_arrears: detect_arrears, AlertType.overdue_receivables: detect_receivables}

Lookout = Callable[[date], list[Detection]]
# Result verification of an executed alert at a horizon; None if its type does not have a verifier yet.
Monitor = Callable[[Alert, date, int], Review | None]


class DataUnavailable(Exception):
    pass


def postgres_lookout(url: str) -> Lookout:
    def review(cutoff: date) -> list[Detection]:
        try:
            with connect(url) as connection:
                return [d for detect in DETECTORS.values() for d in detect(connection, cutoff)]
        except psycopg.Error as error:
            raise DataUnavailable(f"No se pudo consultar la base de datos ({error.__class__.__name__})") from error
    return review


def monitor_postgres(url: str) -> Monitor:
    def verify(alert: Alert, execution: date, horizon: int) -> Review | None:
        verifier = VERIFIERS.get(alert.type)
        if verifier is None:
            return None
        try:
            with connect(url) as connection:
                return verifier(connection, alert, execution, horizon)
        except psycopg.Error as error:
            raise DataUnavailable(f"No se pudo consultar la base de datos ({error.__class__.__name__})") from error
    return verify


def create_lookout() -> Lookout | None:
    """Without a database there is no Lookout: the clock advances without detecting."""
    url = os.environ.get("DATABASE_URL")
    return postgres_lookout(url) if url else None


def monitor_snapshot(source: Callable) -> Monitor:
    def verify(alert: Alert, execution: date, horizon: int) -> Review | None:
        verifier = SNAPSHOT_VERIFIERS.get(alert.type)
        if verifier is None:
            return None
        try:
            data = source(execution + timedelta(days=horizon))
        except psycopg.Error as error:
            raise DataUnavailable(f"No se pudo consultar la base de datos ({error.__class__.__name__})") from error
        return verifier(data, alert, execution, horizon)
    return verify


def create_monitor() -> Monitor | None:
    """A single monitor: each alert type uses its verifier and its source (SQL for receivables, snapshot for churn).
    Without the source a type needs, its executed alerts stay in that state."""
    url, source = os.environ.get("DATABASE_URL"), configured_source()
    sql = monitor_postgres(url) if url else None
    snapshot = monitor_snapshot(source) if source else None
    if sql is None and snapshot is None:
        return None

    def verify(alert: Alert, execution: date, horizon: int) -> Review | None:
        monitor = snapshot if alert.type in SNAPSHOT_VERIFIERS else sql
        return monitor(alert, execution, horizon) if monitor else None
    return verify
