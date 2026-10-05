"""Serializable unit of work for the kit's volume.

The snapshot is durable and protected by a transactional advisory lock between processes.
The additional event log is append-only for the runtime role. Checkpoints use their own
schema. Migrate to per-aggregate tables when the volume requires per-customer concurrency.

The database may be hundreds of milliseconds away: each transaction reuses the process connection and
makes a fixed number of round trips, no matter how many events the log has.
"""
import json
from contextlib import contextmanager

import psycopg
from psycopg.types.json import Jsonb

# Keepalives keep the idle connection alive behind NAT and detect a down database within seconds.
OPTIONS = {'connect_timeout': 5, 'options': '-c lock_timeout=15s',
            'keepalives': 1, 'keepalives_idle': 30, 'keepalives_interval': 10, 'keepalives_count': 3}


class PostgresRepository:
    def __init__(self,url):
        self.url=url
        self._connection=None

    def _read(self,known):
        if self._connection is None or self._connection.closed:
            self._connection=psycopg.connect(self.url,**OPTIONS)
        c=self._connection
        # In a pipeline they travel together; the server reads the state only after obtaining the lock.
        with c.pipeline():
            c.execute('SELECT pg_advisory_xact_lock(78345192)')
            cur=c.execute('SELECT actualizado_en, CASE WHEN actualizado_en IS DISTINCT FROM %s::timestamptz '
                          'THEN contenido END FROM centinela_app.estado WHERE id=1',(known,))
        return cur.fetchone() or (None,None)

    @contextmanager
    def unit(self,known=None):
        """Yields (connection, content, version). The content is None with no saved state (version None) or
        when the saved version is `known`: whoever knows it already has that state in memory.
        A process's transactions are sequential (the Store lock serializes them)."""
        try:
            try:
                version,content=self._read(known)
            except psycopg.OperationalError:
                if not self._drop(): raise  # e.g. lock_timeout: the connection is still healthy
                # The database closed the idle connection: a new one, before anything has been done.
                self._connection=None
                version,content=self._read(known)
            c=self._connection
            yield c, content, version
            c.commit()
        except BaseException:
            self._revert()
            raise

    def _drop(self):
        return self._connection is None or self._connection.closed or self._connection.broken

    def _revert(self):
        try:
            if not self._drop(): self._connection.rollback()
        except psycopg.Error:
            pass
        if self._drop() or self._connection.info.transaction_status != psycopg.pq.TransactionStatus.IDLE:
            self.close()

    def close(self):
        if self._connection is not None:
            self._connection.close()
        self._connection=None

    def save(self,c,content,events):
        """Writes the state and the new audit; returns the written version."""
        with c.pipeline():
            # clock_timestamp: two transactions never share a version, even if they start at the same time.
            status=c.execute('INSERT INTO centinela_app.estado(id,contenido,actualizado_en) VALUES(1,%s,clock_timestamp()) '
                             'ON CONFLICT(id) DO UPDATE SET contenido=excluded.contenido,actualizado_en=excluded.actualizado_en '
                             'RETURNING actualizado_en',(Jsonb(content),))
            cur=c.execute('SELECT secuencia,huella FROM centinela_app.auditoria WHERE secuencia=ANY(%s)',
                          ([e.sequence for e in events],))
        version=status.fetchone()[0]
        existing=dict(cur.fetchall())
        if any(existing.get(e.sequence,e.fingerprint)!=e.fingerprint for e in events):
            raise ValueError('Intento de modificar auditoría persistida')
        new=[(e.sequence,Jsonb(e.model_dump(mode='json')),e.fingerprint) for e in events if e.sequence not in existing]
        if new:
            with c.cursor() as cur:
                cur.executemany('INSERT INTO centinela_app.auditoria VALUES(%s,%s,%s)',new)
        return version


def serializable(value):
    return json.loads(json.dumps(value,default=lambda x:x.model_dump(mode='json') if hasattr(x,'model_dump') else str(x)))
