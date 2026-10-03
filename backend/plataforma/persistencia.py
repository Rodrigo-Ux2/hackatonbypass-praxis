"""Unidad de trabajo serializable para el volumen del kit.

La instantánea es durable y protegida por un advisory lock transaccional entre procesos.
La bitácora adicional es append-only para el rol runtime. Los checkpoints usan su propio
esquema. Migrar a tablas por agregado cuando el volumen exija concurrencia por cliente.
"""
import json
from contextlib import contextmanager

import psycopg
from psycopg.types.json import Jsonb


class RepositorioPostgres:
    def __init__(self,url): self.url=url

    @contextmanager
    def unidad(self):
        with psycopg.connect(self.url,connect_timeout=5) as c:
            c.execute("SET LOCAL lock_timeout = '15s'")
            c.execute('SELECT pg_advisory_xact_lock(78345192)')
            row=c.execute('SELECT contenido FROM centinela_app.estado WHERE id=1').fetchone()
            yield c, row[0] if row else None

    def guardar(self,c,contenido,eventos):
        c.execute('INSERT INTO centinela_app.estado(id,contenido) VALUES(1,%s) '
                  'ON CONFLICT(id) DO UPDATE SET contenido=excluded.contenido,actualizado_en=now()',
                  (Jsonb(contenido),))
        for e in eventos:
            existente=c.execute('SELECT huella FROM centinela_app.auditoria WHERE secuencia=%s',(e.secuencia,)).fetchone()
            if existente and existente[0]!=e.huella: raise ValueError('Intento de modificar auditoría persistida')
            if not existente:
                c.execute('INSERT INTO centinela_app.auditoria VALUES(%s,%s,%s)',
                          (e.secuencia,Jsonb(e.model_dump(mode='json')),e.huella))


def serializable(valor):
    return json.loads(json.dumps(valor,default=lambda x:x.model_dump(mode='json') if hasattr(x,'model_dump') else str(x)))
