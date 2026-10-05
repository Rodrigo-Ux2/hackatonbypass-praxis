"""Generates a data file for the API with the REAL alerts and Decision Packages of the prices module.

Usage from backend/:
    KIT_DIR=../data/Kit_Equipos uv run python tools/generate_prices_data.py --cutoff 2026-09-30 --merge
    CENTINELA_DATOS_EJEMPLO=core/pricing_data.json uv run uvicorn core.app:app --reload --port 8000

--merge adds the example alerts of the other domains (those with the same cause key as
an alert of this module are replaced by the real one). The generated file is not versioned.
"""

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from contracts.alert import StatusChange, AlertStatus
from prices.service import PricesModule

ap = argparse.ArgumentParser()
ap.add_argument("--cutoff", default="2026-09-30")
ap.add_argument("--combine", action="store_true", help="incluir las alertas de ejemplo de otros dominios")
ap.add_argument("--output", default=str(ROOT / "core" / "pricing_data.json"))
ap.add_argument("--with-digest", action="store_true", help="proponer también las alertas del Digest")
args = ap.parse_args()

cutoff = date.fromisoformat(args.cutoff)
m = PricesModule()
alerts, packages = [], []
for a in m.detect(cutoff):
    if a.inbox.value == "inbox" or args.with_digest:
        res = m.propose(a)
        now = datetime.now(timezone.utc)
        a.statuses_history += [StatusChange(status=AlertStatus.in_analysis, actor="orchestrator", at=now)]
        if res.sufficient_evidence:
            a.status = AlertStatus.proposal
            packages.append(res.package.model_dump(mode="json"))
        else:
            a.status = AlertStatus.insufficient_evidence
        a.statuses_history.append(StatusChange(status=a.status, actor="orchestrator", at=now))
    alerts.append(a.model_dump(mode="json"))
    print(f"{a.alert_id} {a.type.value:26s} {a.severity.value:8s} {a.inbox.value:8s} {a.status.value:12s} {a.title}")

queries = [c.model_dump(mode="json") for c in m.queries.values()]
if args.combine:
    example = json.loads((ROOT / "core" / "example_data.json").read_text(encoding="utf-8"))
    own = {a["cause_key"] for a in alerts}
    other = [a for a in example["alerts"] if a["cause_key"] not in own]
    ids = {a["alert_id"] for a in other}
    alerts = other + alerts
    packages = [p for p in example["packages"] if p["alert_id"] in ids] + packages
    queries = example["queries"] + queries

Path(args.output).write_text(json.dumps({
    "notice": f"Alertas del módulo de precios al {args.cutoff}" + (" combinadas con datos de ejemplo" if args.combine else ""),
    "cutoff_date": args.cutoff, "alerts": alerts, "packages": packages, "queries": queries},
    ensure_ascii=False, indent=1), encoding="utf-8")
print(f"\n{len(alerts)} alertas, {len(packages)} paquetes → {args.output}")
