"""Run with MIGRATION_DATABASE_URL; it never requires DDL privileges at runtime."""
import os
from pathlib import Path

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row


# Idempotent and in order: they also bring up to date volumes created before any of these scripts. 01 (kit load)
# and 05 (application role, needs its password) only run when the volume is created.
SCRIPTS = ('02_vistas_agentes.sql', '03_vistas_clientes.sql', '04_plataforma.sql', '06_churn_dimensiones.sql',
           '07_vistas_pricing.sql', '08_politicas_vector.sql')


def migrate(url):
    folder=Path(__file__).resolve().parents[2]/'infra/db'
    with psycopg.connect(url,autocommit=True,row_factory=dict_row,prepare_threshold=0) as c:
        for name in SCRIPTS:
            c.execute((folder/name).read_text(encoding='utf-8'), prepare=False)
        c.execute('SET search_path TO centinela_app')
        PostgresSaver(c).setup()


if __name__=='__main__':
    migrate(os.environ['MIGRATION_DATABASE_URL'])
    print('Esquema de aplicación y checkpoints actualizados.')
