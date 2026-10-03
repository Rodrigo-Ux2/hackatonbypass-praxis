"""Ejecutar con MIGRATION_DATABASE_URL; nunca requiere privilegios DDL en el runtime."""
import os
from pathlib import Path

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row


def migrar(url):
    sql=Path(__file__).resolve().parents[2]/'infra/db/04_plataforma.sql'
    with psycopg.connect(url,autocommit=True,row_factory=dict_row,prepare_threshold=0) as c:
        c.execute(sql.read_text(encoding='utf-8'), prepare=False)
        c.execute((sql.parent/'06_churn_dimensiones.sql').read_text(encoding='utf-8'), prepare=False)
        c.execute((sql.parent/'07_vistas_pricing.sql').read_text(encoding='utf-8'), prepare=False)
        c.execute((sql.parent/'08_politicas_vector.sql').read_text(encoding='utf-8'), prepare=False)
        c.execute('SET search_path TO centinela_app')
        PostgresSaver(c).setup()


if __name__=='__main__':
    migrar(os.environ['MIGRATION_DATABASE_URL'])
    print('Esquema de aplicación y checkpoints actualizados.')
