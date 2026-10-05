"""Named queries: fixed, parametrized SQL. The model never writes SQL."""

import hashlib
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

import psycopg

from adapters import db
from contracts.query import RecordedQuery


@contextmanager
def connect(url: str, limit_s: int = 10) -> Iterator[psycopg.Connection]:
    with db.connect(url, connect_timeout=5, autocommit=True) as connection:
        connection.execute(f"SET statement_timeout = '{int(limit_s)}s'")
        yield connection


def _value(value: Any) -> Any:
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def execute(connection: psycopg.Connection, name: str, sql: str, parameters: dict[str, Any]) -> RecordedQuery:
    start = time.perf_counter()
    cursor = connection.execute(sql, parameters)
    columns = db.column_names(cursor)
    return recorded(name, sql, parameters, columns, [db.english_cells(r) for r in cursor.fetchall()], start)


def recorded(name: str, fingerprint: str, parameters: dict[str, Any], columns: list[str],
               rows: list[Any], start: float) -> RecordedQuery:
    """Records a result as evidence. `fingerprint` is the SQL, or whatever identifies the computation if it is Python."""
    return RecordedQuery(
        query_id=f"Q-{uuid.uuid4().hex[:8]}",
        name=name,
        parameters={k: _value(v) for k, v in parameters.items()},
        cutoff_date=parameters["cutoff"],
        columns=columns,
        rows=[[_value(v) for v in row] for row in rows],
        sql_hash=hashlib.sha256(" ".join(fingerprint.split()).encode()).hexdigest()[:16],
        executed_at=datetime.now(timezone.utc),
        duration_ms=round((time.perf_counter() - start) * 1000),
    )


PAYMENT_DAYS_TREND = """
SELECT to_char(date_trunc('month', f.fecha_factura), 'YYYY-MM') AS mes,
       round(avg(p.fecha_pago - f.fecha_factura), 1) AS dias_pago_prom,
       count(*) AS facturas_pagadas
FROM centinela.v_facturas f JOIN centinela.v_pagos p USING (factura_id)
WHERE f.cliente_id = %(cliente_id)s AND f.fecha_factura <= %(corte)s AND p.fecha_pago <= %(corte)s
GROUP BY 1 ORDER BY 1
"""

RECEIVABLES_AGING = """
WITH pagado AS (
  SELECT factura_id, sum(valor) AS pagado FROM centinela.v_pagos WHERE fecha_pago <= %(corte)s GROUP BY 1)
SELECT CASE WHEN %(corte)s::date - f.fecha_vencimiento <= 0 THEN 'al_dia'
            WHEN %(corte)s::date - f.fecha_vencimiento <= 15 THEN '1_15'
            WHEN %(corte)s::date - f.fecha_vencimiento <= 30 THEN '16_30'
            WHEN %(corte)s::date - f.fecha_vencimiento <= 60 THEN '31_60'
            ELSE 'mas_60' END AS tramo,
       count(*) AS facturas,
       round(sum(f.valor_total - coalesce(p.pagado, 0)))::bigint AS saldo_cop
FROM centinela.v_facturas f LEFT JOIN pagado p USING (factura_id)
WHERE f.cliente_id = %(cliente_id)s AND f.fecha_factura <= %(corte)s
  AND f.valor_total > coalesce(p.pagado, 0)
GROUP BY 1 ORDER BY 1
"""

CUSTOMER_EXPOSURE = """
WITH pagado AS (
  SELECT factura_id, sum(valor) AS pagado FROM centinela.v_pagos WHERE fecha_pago <= %(corte)s GROUP BY 1),
abiertas AS (
  SELECT f.cliente_id, f.fecha_vencimiento, f.valor_total - coalesce(p.pagado, 0) AS saldo
  FROM centinela.v_facturas f LEFT JOIN pagado p USING (factura_id)
  WHERE f.fecha_factura <= %(corte)s AND f.valor_total > coalesce(p.pagado, 0)),
por_cliente AS (
  SELECT cliente_id, sum(saldo) AS abierto,
         coalesce(sum(saldo) FILTER (WHERE fecha_vencimiento < %(corte)s), 0) AS vencido,
         max(%(corte)s::date - fecha_vencimiento) AS max_dias_vencido
  FROM abiertas GROUP BY 1)
SELECT c.cliente_id, c.segmento, c.plazo_dias, c.cupo_credito AS cupo_cop,
       round(pc.abierto)::bigint AS saldo_abierto_cop,
       round(pc.vencido)::bigint AS saldo_vencido_cop,
       pc.max_dias_vencido,
       round(100 * pc.vencido / (SELECT sum(vencido) FROM por_cliente), 1) AS pct_vencido_total,
       (SELECT max(fecha_factura) FROM centinela.v_facturas
        WHERE cliente_id = %(cliente_id)s AND fecha_factura <= %(corte)s) AS ultima_factura
FROM centinela.v_clientes_credito c JOIN por_cliente pc USING (cliente_id)
WHERE c.cliente_id = %(cliente_id)s
"""


def arrears_queries(connection: psycopg.Connection, customer_id: str, cutoff: date) -> list[RecordedQuery]:
    parameters = {"customer_id": customer_id, "cutoff": cutoff}
    return [
        execute(connection, "payment_days_trend", PAYMENT_DAYS_TREND, parameters),
        execute(connection, "receivables_aging", RECEIVABLES_AGING, parameters),
        execute(connection, "customer_exposure", CUSTOMER_EXPOSURE, parameters),
    ]
