"""Daily replay of the receivables SQL Lookout over the official kit and generator seeds, without LLM or credentials.

Each dataset is loaded into a disposable PostgreSQL database (dropped at the end; it never touches the app's database):
  - advances the clock day by day like the API and records which alerts appear, when and in which inbox;
  - compares open balance, overdue amount and days overdue against the kit's own view (v_cartera_cliente) at close;
  - on the seeds, reads the generator's labels only after detecting and measures whether it found the seeded customer.

    uv run python -m tools.evaluate_arrears --kit ../data/Kit_Equipos --admin-url postgresql://centinela:...@localhost:5432/postgres         --seeds 7 17 29 123 --output ../docs/escenarios/mora/evaluacion-kit.json
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import uuid
from collections import Counter
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from core.store import Store
from lookout import postgres_lookout
from lookout.receivables import RECEIVABLES_STATUS, THRESHOLDS as RECEIVABLES_THRESHOLDS
from lookout.arrears import THRESHOLDS as ARREARS_THRESHOLDS

INFRA = Path(__file__).resolve().parents[2] / 'infra/db'
COPY = re.compile(r"^\\copy (\w+) \(([^)]*)\) FROM '([^']+)' WITH \((.*)\);$")


@contextmanager
def disposable_base(admin_url: str, kit: Path, csv: Path):
    """Kit schema and views, its CSVs and the agent views from infra/db/02, in a database that is dropped on exit."""
    name = 'centinela_eval_' + uuid.uuid4().hex[:12]
    with psycopg.connect(admin_url, autocommit=True) as admin:
        admin.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(name)))
        url = make_conninfo(admin_url, dbname=name)
        try:
            with psycopg.connect(url, autocommit=True) as c:
                c.execute((kit / 'datos/sql/01_esquema.sql').read_text(encoding='utf-8'), prepare=False)
                c.execute('SET search_path TO centinela')
                for line in (kit / 'datos/sql/02_carga.sql').read_text(encoding='utf-8').splitlines():
                    if not (m := COPY.match(line.strip())):
                        continue
                    table, columns, file, options = m.groups()
                    # The generator does not write the policy reference tables (caps and minimum margins):
                    # they are policy constants, taken from the official kit.
                    origin = csv / Path(file).name
                    if not origin.exists() and table.startswith('ref_'):
                        origin = kit / 'datos/csv' / Path(file).name
                    with c.cursor().copy(f'COPY {table} ({columns}) FROM STDIN WITH ({options})') as copy:
                        copy.write(origin.read_bytes())
                c.execute((kit / 'datos/sql/03_capa_semantica.sql').read_text(encoding='utf-8'), prepare=False)
                # Without GRANT: the replay uses the administrator and the read role may not exist in this instance.
                views = '\n'.join(l for l in (INFRA / '02_vistas_agentes.sql').read_text(encoding='utf-8').splitlines()
                                   if not l.startswith('GRANT'))
                c.execute(views, prepare=False)
            yield url
        finally:
            admin.execute(sql.SQL('DROP DATABASE {} WITH (FORCE)').format(sql.Identifier(name)))


def replay(url: str, since: date, until: date) -> dict:
    """Same path as POST /simulation/advance with days=1: one Lookout sweep per day."""
    store = Store(None, examples=False)
    store.simulated_date = since - timedelta(days=1)
    lookout = postgres_lookout(url)
    created = {}
    while store.simulated_date < until:
        day, new = store.advance(1, lookout, None)
        created.update({a.alert_id: day for a in new})
    alerts = sorted(store.alerts.values(), key=lambda a: (created[a.alert_id], a.alert_id))
    digest = [a for a in alerts if a.inbox == 'digest']
    return {
        'inbox': [{'created': created[a.alert_id].isoformat(), 'alert_id': a.alert_id, 'type': str(a.type),
                     'customer': a.entity.entity_id, 'severity': str(a.severity), 'amount_cop': a.impact.amount_cop,
                     'title': a.title, 'merged_notices': a.grouped_alerts}
                    for a in alerts if a.inbox == 'inbox'],
        'digest': {'total': len(digest), 'customers': len({a.entity.entity_id for a in digest}),
                   'by_type': dict(Counter(str(a.type) for a in digest)),
                   'by_severity': dict(Counter(str(a.severity) for a in digest))},
        'trends': [{'customer': a.entity.entity_id, 'created': created[a.alert_id].isoformat()}
                       for a in alerts if a.type == 'growing_arrears'],
        'merges': [{'alert_id': e.alert_id, **e.data} for e in store.event_log if e.type == 'merged_alert'],
    }


def kit_contrast(url: str) -> dict:
    """Independent oracle: the kit's v_cartera_cliente view, written by its authors, at its cutoff date."""
    with psycopg.connect(url) as c:
        cutoff = c.execute('SELECT centinela.fecha_corte()').fetchone()[0]
        our = {r[0]: r[1:] for r in c.execute(
            'SELECT cliente_id, saldo_abierto_cop, saldo_vencido_cop, max_dias_vencido FROM (' + RECEIVABLES_STATUS + ') x',
            {'cutoff': cutoff, 'customer_id': None})}
        kit = {r[0]: r[1:] for r in c.execute(
            'SELECT cliente_id, round(saldo_abierto)::bigint, round(saldo_vencido)::bigint, max_dias_vencido '
            'FROM centinela.v_cartera_cliente WHERE saldo_abierto > 0')}
    differences = sorted(k for k in our.keys() | kit.keys() if our.get(k) != kit.get(k))
    return {'cutoff': cutoff.isoformat(), 'customers_with_balance': len(kit), 'customers_with_differences': len(differences),
            'differences_examples': differences[:5],
            'total_overdue_cop': {'centinela': sum(v[1] for v in our.values()), 'kit': sum(v[1] for v in kit.values())}}


def evaluate(admin_url: str, kit: Path, csv: Path, since: date, until: date) -> dict:
    with disposable_base(admin_url, kit, csv) as url:
        return {'replay': replay(url, since, until), 'kit_contrast': kit_contrast(url)}


def seeded(evaluation: dict, customer: str) -> dict:
    """Called after detecting: the detector never sees the label."""
    trend = next((t['created'] for t in evaluation['replay']['trends'] if t['customer'] == customer), None)
    return {'customer': customer, 'detected_trend': trend is not None, 'first_trend_alert': trend,
            'in_inbox': any(b['customer'] == customer for b in evaluation['replay']['inbox']),
            'other_trends': [t for t in evaluation['replay']['trends'] if t['customer'] != customer]}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--kit', type=Path, required=True)
    p.add_argument('--admin-url', default=os.environ.get('TEST_APP_ADMIN_URL'),
                   help='Usuario con CREATE DATABASE; por defecto TEST_APP_ADMIN_URL')
    p.add_argument('--since', type=date.fromisoformat, default=date(2025, 10, 1))
    p.add_argument('--until', type=date.fromisoformat, default=date(2026, 9, 30))
    p.add_argument('--seeds', nargs='*', type=int, default=[])
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    if not args.admin_url:
        p.error('Falta --admin-url o TEST_APP_ADMIN_URL')
    report = {
        'detector': {'arrears_thresholds': vars(ARREARS_THRESHOLDS), 'receivables_thresholds': vars(RECEIVABLES_THRESHOLDS)},
        'since': args.since.isoformat(), 'until': args.until.isoformat(), 'suppliers': 'sin modelos',
        'official': evaluate(args.admin_url, args.kit, args.kit / 'datos/csv', args.since, args.until),
        'seeds': [],
        'interpretation': ('Replay de reglas de FIN-POL-004 y metricas.yaml sobre datos sintéticos. Encontrar al cliente '
                           'sembrado acredita ese escenario; las alertas de vencido, cupo y concentración son '
                           'incumplimientos de política, no errores, y su precisión comercial no se mide aquí. El '
                           'contraste con v_cartera_cliente acredita los saldos, no la tendencia.')}
    for seed in args.seeds:
        # Explicit OUTPUT: the generator never writes to the kit.
        with tempfile.TemporaryDirectory(prefix=f'centinela-mora-{seed}-') as temporary:
            root = Path(temporary)
            env = {**os.environ, 'SEMILLA': str(seed), 'SALIDA': str(root / 'csv'),
                       'GUARDAR_ESCENARIOS': str(root / 'labels.json')}
            subprocess.run([sys.executable, str(args.kit.resolve() / 'generador/generar_dataset.py')],
                           env=env, check=True, capture_output=True, text=True)
            evaluation = evaluate(args.admin_url, args.kit, root / 'csv', args.since, args.until)
            labels = json.loads((root / 'labels.json').read_text(encoding='utf-8'))  # after detecting
        report['seeds'].append({'seed': seed, **evaluation,
                                    'seeded_scenario': seeded(evaluation, labels['s2_customer'])})
        print(f'Semilla {seed}: {report["seeds"][-1]["seeded_scenario"]}', file=sys.stderr)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str) + '\n', encoding='utf-8')
    print(f'Informe guardado en {args.output}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
