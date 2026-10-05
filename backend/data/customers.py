"""Shared metrics at the cutoff; the receivables domain does not create commercial alerts.

The CSV adapter is exclusively for replay/local. Production uses RO views.
The cancellation date is not reconstructed: the kit does not contain that event.
"""
import csv
import functools
import hashlib
import json
import os
import statistics
import threading
import time
from collections import defaultdict
from datetime import date as Date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from adapters.db import column_names, english_cells
from adapters.ids import legacy_form
from adapters.kit import legacy_column, read_rows
from agents.queries import connect
from contracts.query import RecordedQuery

VERSION = "cliente-metricas-3"
POLICY_FROM = Date(2026, 1, 1)
LIMITATION = "Cancelación, cupo y clase ABC son la foto actual del maestro de clientes; no hay versiones históricas de esos atributos."
WAREHOUSES = {"Medellín": "BOD-MDE", "Pereira": "BOD-MDE", "Barranquilla": "BOD-MDE",
           "Cartagena": "BOD-MDE", "Bogotá": "BOD-BOG", "Bucaramanga": "BOD-BOG", "Cali": "BOD-BOG"}
MARGINS = {"Hogar": 25, "Aseo": 22, "Alimentos": 15, "Bebidas": 18,
            "Cuidado personal": 25, "Mascotas": 22, "Papelería": 28}
CAPS = {"Grandes superficies": 18, "Mayoristas": 15, "Minoristas": 10, "Institucional": 12}


def decimal(v):
    return Decimal(str(v))


def date(v):
    return v if isinstance(v, Date) else Date.fromisoformat(str(v)[:10])


def _legacy(rows):
    return [{legacy_column(k): v for k, v in r.items()} for r in rows]


def evidence(name, cutoff, rows, parameters=None):
    columns = list(rows[0]) if rows else []
    # Hashed in the original wording so evidence IDs (and their order in the annexes) stay as before the translation.
    content = json.dumps(legacy_form([VERSION, name, str(cutoff), parameters, rows]), sort_keys=True, default=str)
    fingerprint = hashlib.sha256(content.encode()).hexdigest()
    return RecordedQuery(query_id=f"QC-{fingerprint[:20]}", name=name,
        parameters={"cutoff": str(cutoff), "formula_version": VERSION, **(parameters or {})},
        cutoff_date=cutoff, columns=columns,
        rows=[[float(v) if isinstance(v, Decimal) else str(v) if isinstance(v, Date) else v
                for v in row.values()] for row in rows], sql_hash=fingerprint,
        executed_at=datetime.now(timezone.utc))


class Snapshot:
    def __init__(self, cutoff, orders, lines, customers, invoices=(), payments=(), stock=(), prices=(), costs=()):
        self.cutoff = cutoff
        self.orders = [r for r in orders if date(r['date']) <= cutoff]
        self.lines = [r for r in lines if date(r['date']) <= cutoff]
        self.customers = {r['customer_id']: r for r in customers if date(r['signup_date']) <= cutoff}
        self.invoices = [r for r in invoices if date(r['invoice_date']) <= cutoff]
        self.payments = [r for r in payments if date(r['payment_date']) <= cutoff]
        self.stock = [r for r in stock if cutoff-timedelta(days=29) <= date(r['date']) <= cutoff]
        self.prices = [r for r in prices if date(r['effective_date']) <= cutoff]
        self.costs = [r for r in costs if date(r['effective_date']) <= cutoff]
        self.by_customer = defaultdict(list)
        self.customer_lines = defaultdict(list)
        for r in self.orders:
            if r['status'] != 'Cancelado': self.by_customer[r['customer_id']].append(r)
        for r in self.lines:
            if r['status'] != 'Cancelado': self.customer_lines[r['customer_id']].append(r)
        self.start = min((date(r['date']) for r in self.orders), default=cutoff)
        # Hashed with the source's original column names: versions stored in packages before the translation stay valid.
        payload = [_legacy(self.orders), _legacy(self.lines), {k: _legacy([r])[0] for k, r in self.customers.items()},
                   *(_legacy(t) for t in (self.invoices, self.payments, self.stock, self.prices, self.costs))]
        self.version = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
        self.cache = {}

    def activity(self, cid):
        orders = self.by_customer[cid]
        dates = sorted(date(r['date']) for r in orders)
        days = sorted(set(dates))
        intervals = [(b-a).days for a,b in zip(days,days[1:])]
        # Official rule: intervals between orders, including same-day orders.
        mean = (dates[-1]-dates[0]).days/(len(dates)-1) if len(dates)>1 else None
        mean_days = statistics.mean(intervals) if intervals else None
        cv = statistics.stdev(intervals)/mean_days if len(intervals)>1 and mean_days else None
        last = days[-1] if days else None
        r = {"customer_id": cid, "orders": len(orders), "purchase_days": len(days),
             "last_purchase": last, "avg_interval_days": round(mean,4) if mean else None,
             "median_interval_days": statistics.median(intervals) if intervals else None,
             "cv": round(cv,4) if cv is not None else None,
             "days_without_purchase": (self.cutoff-last).days if last else None,
              "interval_times": (self.cutoff-last).days/mean if mean else None,
              "distinct_days_interval": mean_days,
              "violates_cadence_rule": len(dates)>=10 and bool(mean) and
                  (self.cutoff-last).days*(len(dates)-1)>3*(dates[-1]-dates[0]).days,
              "sufficient_history": len(orders)>=10 and bool(mean), "limitation": LIMITATION}
        for n in (30,60,90):
            selection = [x for x in self.customer_lines[cid] if date(x['date'])>self.cutoff-timedelta(days=n)]
            r[f'orders_{n}d'] = len({x['order_id'] for x in selection})
            r[f'sales_{n}d_cop'] = round(sum((decimal(x['net_value']) for x in selection), Decimal(0)))
        return r

    def exposure(self,cid):
        a=self.activity(cid); last=a['last_purchase']; since=last-timedelta(days=89) if last else self.cutoff
        rows=[r for r in self.customer_lines[cid] if since<=date(r['date'])<=last] if last else []
        sales=sum((decimal(r['net_value']) for r in rows),Decimal(0))
        margin=sum((decimal(r['net_value'])-decimal(r['quantity'])*decimal(r['unit_cost']) for r in rows),Decimal(0))
        sufficient=last is not None and (last-max(self.start,date(self.customers[cid]['signup_date']))).days>=89
        return {'customer_id':cid,'reference_start':since,'reference_end':last,
                'base_sales_90d_cop':round(sales),'base_margin_90d_cop':round(margin),
                'exposure_30d_cop':max(0,round(sales/3)) if sufficient else None,
                'reference_margin_30d_cop':round(margin/3) if sufficient else None,
                'assumption':'Continuidad del ritmo de los últimos días activos; no es beneficio atribuible ni pérdida confirmada.'}

    def receivables(self,cid):
        paid=defaultdict(Decimal)
        for p in self.payments: paid[p['invoice_id']]+=decimal(p['value'])
        open=[(f,max(Decimal(0),decimal(f['total_value'])-paid[f['invoice_id']]))
                  for f in self.invoices if f['customer_id']==cid]
        open=[(f,s) for f,s in open if s>0]
        days=max(((self.cutoff-date(f['due_date'])).days for f,s in open),default=0)
        customer=self.customers[cid]; balance=sum((s for f,s in open),Decimal(0))
        return {'customer_id':cid,'segment':customer['segment'],'open_balance_cop':round(balance),
                'overdue_balance_cop':round(sum((s for f,s in open if date(f['due_date'])<self.cutoff),Decimal(0))),
                'max_overdue_days':max(0,days),'credit_limit_cop':decimal(customer['credit_limit']),
                'exceeds_credit_limit':balance>decimal(customer['credit_limit']),
                'restriction': 'policy_unavailable' if self.cutoff<POLICY_FROM else
                               'dispatches_block' if days>60 else 'cash_only' if days>30 else 'without_restriction_by_arrears',
                'current_policy':self.cutoff>=POLICY_FROM}

    def products(self,cid):
        groups=defaultdict(list)
        for r in self.customer_lines[cid]: groups[r['sku']].append(r)
        result=[]
        warehouse=WAREHOUSES.get(self.customers[cid]['city'])
        for sku,ls in groups.items():
            ls.sort(key=lambda r:date(r['date'])); last=ls[-1]
            stock=[r for r in self.stock if r['sku']==sku and r['warehouse_id']==warehouse]
            today=next((r for r in stock if date(r['date'])==self.cutoff),None)
            demand=sum(float(r['outflows']) for r in stock)/30 if len({date(r['date']) for r in stock})==30 else None
            coverage=float(today['final_stock'])/demand if today and demand else None
            prices=sorted((r for r in self.prices if r['sku']==sku),key=lambda r:date(r['effective_date']))
            costs=sorted((r for r in self.costs if r['sku']==sku),key=lambda r:date(r['effective_date']))
            result.append({'sku':sku,'line':last['line'],'warehouse_id':warehouse,
                'historical_sales_cop':round(sum(decimal(r['net_value']) for r in ls)),
                'last_sku_purchase':date(last['date']),
                'previous_price':decimal(last['unit_price']),
                'current_price':decimal(prices[-1]['list_price']) if prices else None,
                'current_cost':decimal(costs[-1]['unit_cost']) if costs else None,
                'previous_discount_pct':decimal(last['discount_pct']),
                'stock':float(today['final_stock']) if today else None,
                'coverage_days':round(coverage,2) if coverage is not None else None,
                'low_coverage':coverage is not None and coverage<{'A':10,'B':7,'C':5}[last['abc_class']],
                'min_margin_pct':MARGINS[last['line']]})
        return sorted(result,key=lambda r:-r['historical_sales_cop'])[:10]

    def query(self,name,cid):
        key=(name,cid)
        if key not in self.cache:
            from data.churn import cohorts, mix, previous_arrears, prices, signals, windows
            catalog={'customer_activity':lambda:[self.activity(cid)],'commercial_exposure':lambda:[self.exposure(cid)],
                      'receivables_context':lambda:[self.receivables(cid)],'usual_products':lambda:self.products(cid),
                      'churn_windows':lambda:windows(self,cid),
                      'churn_signals':lambda:[signals(self,cid)],
                      'mix_and_migration':lambda:mix(self,cid),
                      'basket_prices':lambda:[prices(self,cid)],
                      'previous_arrears':lambda:previous_arrears(self,cid),
                      'purchases_history':lambda:[{'date':date(p['date']),'order_id':p['order_id']}
                          for p in sorted(self.by_customer[cid],key=lambda x:date(x['date']))]}
            if name=='churn_cohorts':
                # Shared evidence: one fingerprint per cutoff, without multiplying monetary exposure.
                shared=(name,'*')
                if shared not in self.cache:
                    self.cache[shared]=evidence(name,self.cutoff,cohorts(self),{'data_version':self.version})
                return self.cache[shared]
            if name not in catalog: raise ValueError('Consulta no permitida')
            self.cache[key]=evidence(name,self.cutoff,catalog[name](),{'customer_id':cid,'data_version':self.version})
        return self.cache[key]


def load_csv(root: Path,cutoff:Date):
    root=root/'datos'/'csv'
    def read(name):
        yield from read_rows(root, name)
    # Only necessary columns; no names or personal data are sent to the models.
    orders=[{k:r[k] for k in ('order_id','date','customer_id','salesperson_id','city','status','channel')}
             for r in read('orders') if date(r['date'])<=cutoff]
    by_id={r['order_id']:r for r in orders}
    products={r['sku']:r for r in read('products')}
    lines=[]
    for r in read('detail_orders'):
        if r['order_id'] in by_id:
            lines.append({**by_id[r['order_id']],**r,'line':products[r['sku']]['line'],
                           'abc_class':products[r['sku']]['abc_class'],
                           'supplier_id':products[r['sku']]['supplier_id']})
    customers=[{k:r[k] for k in ('customer_id','segment','salesperson_id','city','signup_date','term_days','credit_limit')}
              for r in read('customers')]
    return Snapshot(cutoff,orders,lines,customers,read('invoices'),read('payments'),read('daily_inventory'),
                    read('price_list'),read('supplier_costs'))


def load_postgres(url,cutoff):
    # Downloads whole views: with a remote database and other readers, 10 s is not enough for v_lineas_cliente.
    with connect(url, limit_s=60) as c:
        def read(view,field):
            # Both identifiers belong to this fixed list, never to agent input.
            from psycopg import sql
            q=sql.SQL('SELECT * FROM centinela.{} WHERE {} <= %s').format(sql.Identifier(view),sql.Identifier(legacy_column(field)))
            parameters=(cutoff,)
            if view=='v_stock_historico':
                q+=sql.SQL(' AND fecha > %s'); parameters=(cutoff,cutoff-timedelta(days=30))
            cur=c.execute(q,parameters); columns=column_names(cur)
            return [dict(zip(columns,english_cells(r))) for r in cur.fetchall()]
        return Snapshot(cutoff,read('v_eventos_pedidos','date'),read('v_lineas_cliente','date'),
            read('v_catalogo_cliente','signup_date'),read('v_facturas','invoice_date'),read('v_pagos','payment_date'),
            read('v_stock_historico','date'),read('v_precios_historicos','effective_date'),read('v_costos_historicos','effective_date'))


class CachedSource:
    """Reuses the Snapshot of a cutoff for a few minutes: reading the views of a remote database takes seconds and
    each screen requests its own. `refresh` forces a re-read (when reviewing new data). The Snapshot is not modified
    after being built; its calculation `cache` is shareable."""
    VALIDITY_S = 300
    CUTOFFS = 2

    def __init__(self, load):
        self._load = load
        self._lock = threading.Lock()
        self._saved: dict[Date, tuple[float, Snapshot]] = {}

    def __call__(self, cutoff):
        with self._lock:  # whoever arrives during a read waits for the same result instead of repeating it
            saved = self._saved.pop(cutoff, None)
            if saved is None or time.monotonic() - saved[0] > self.VALIDITY_S:
                saved = (time.monotonic(), self._load(cutoff))
            self._saved[cutoff] = saved
            while len(self._saved) > self.CUTOFFS:
                self._saved.pop(next(iter(self._saved)))
            return saved[1]

    def refresh(self):
        with self._lock:
            self._saved.clear()


@functools.cache
def _source(mode, location):
    load = load_csv if mode == 'csv' else load_postgres
    return CachedSource(lambda cutoff: load(Path(location) if mode == 'csv' else location, cutoff))


def configured_source():
    """The API, the monitor and the agents share the same source and its cache."""
    if os.getenv('CENTINELA_DATOS')=='csv':
        return _source('csv', os.environ['KIT_DIR'])
    if os.getenv('DATABASE_URL'):
        return _source('postgres', os.environ['DATABASE_URL'])
    return None
