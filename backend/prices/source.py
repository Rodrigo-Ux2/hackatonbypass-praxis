"""Read-only data source for the named queries.

- Postgres (DATABASE_URL): the role `centinela_ro` only reads `v_*` views; the views this module
  needs besides the kit's are in `infra/db/02_vistas_precios.sql`.
- DuckDB over the kit CSVs (KIT_DIR): for development and tests without Docker. It creates views with the
  same names and columns, so the same SQL runs on both engines.

SQL is written with `:name` parameters and only with functions common to both engines.
"""

from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

from adapters.db import column_names, connect, english_cells
from adapters.names import english_column, english_value, sql_parameters

_PARAM = re.compile(r"(?<![:\w]):([a-z_][a-z0-9_]*)")


class Source(Protocol):
    engine: str

    def execute(self, sql: str, parameters: dict[str, Any]) -> tuple[list[str], list[tuple]]: ...


class SourceDuckDB:
    engine = "duckdb"

    def __init__(self, kit_dir: str | Path):
        import duckdb

        csv = Path(kit_dir) / "datos" / "csv"
        if not csv.is_dir():
            raise FileNotFoundError(f"No se encontró {csv}. Defina KIT_DIR con la carpeta Kit_Equipos.")
        self.con = duckdb.connect()
        for f in sorted(csv.glob("*.csv")):
            self.con.execute(f"CREATE TABLE {f.stem} AS SELECT * FROM read_csv_auto('{f.as_posix()}')")
        self.con.execute(_DUCKDB_VIEWS)

    def execute(self, sql: str, parameters: dict[str, Any]) -> tuple[list[str], list[tuple]]:
        used = set(_PARAM.findall(sql))
        params = sql_parameters(parameters)
        r = self.con.execute(_PARAM.sub(r"$\1", sql), {k: v for k, v in params.items() if k in used})
        return [english_column(d[0]) for d in r.description], [tuple(map(english_value, row)) for row in r.fetchall()]


class PostgresSource:
    engine = "postgres"

    def __init__(self, dsn: str):
        self.con = connect(dsn, autocommit=True, options="-c search_path=centinela")
        self.con.read_only = True

    def execute(self, sql: str, parameters: dict[str, Any]) -> tuple[list[str], list[tuple]]:
        used = set(_PARAM.findall(sql))
        params = sql_parameters(parameters)
        with self.con.cursor() as cur:
            cur.execute(_PARAM.sub(r"%(\1)s", sql), {k: v for k, v in params.items() if k in used})
            return column_names(cur), [tuple(english_cells(row)) for row in cur.fetchall()]


@lru_cache(maxsize=4)
def default_source(dsn: str | None = None, kit_dir: str | None = None) -> Source:
    """DATABASE_URL if it exists; otherwise, the kit CSVs in KIT_DIR (by default ../data/Kit_Equipos)."""
    dsn = dsn or os.environ.get("DATABASE_URL")
    if dsn:
        return PostgresSource(dsn)
    return SourceDuckDB(kit_dir or os.environ.get("KIT_DIR", Path(__file__).resolve().parents[2] / "data" / "Kit_Equipos"))


# Equivalent views in DuckDB. In Postgres v_ventas is the kit's (03_capa_semantica.sql) and the
# others are created by infra/db/02_vistas_precios.sql with the same columns.
_DUCKDB_VIEWS = """
CREATE VIEW v_ventas AS
SELECT p.pedido_id, p.fecha, p.cliente_id, c.segmento, p.vendedor_id, p.ciudad, c.region, d.linea_n, d.sku,
       pr.linea, d.cantidad, d.precio_lista, d.precio_unitario, d.descuento_pct, d.aprobacion_especial, d.valor_neto,
       d.cantidad * d.costo_unitario AS costo_total, d.valor_neto - d.cantidad * d.costo_unitario AS margen_bruto, p.estado
FROM pedidos p JOIN pedidos_detalle d USING (pedido_id) JOIN clientes c USING (cliente_id) JOIN productos pr USING (sku)
WHERE p.estado <> 'Cancelado';
CREATE VIEW v_productos AS SELECT sku, nombre, linea, proveedor_id, clase_abc FROM productos;
CREATE VIEW v_costos_proveedor AS SELECT sku, proveedor_id, fecha_vigencia, costo_unitario FROM costos_proveedor;
CREATE VIEW v_lista_precios AS SELECT sku, fecha_vigencia, precio_lista FROM lista_precios;
CREATE VIEW v_vendedores AS SELECT vendedor_id, region FROM vendedores;
CREATE VIEW v_topes_descuento AS SELECT segmento, tope_descuento_pct FROM ref_topes_descuento;
CREATE VIEW v_margen_minimo_linea AS SELECT linea, margen_minimo_pct FROM ref_margen_minimo_linea;
"""
