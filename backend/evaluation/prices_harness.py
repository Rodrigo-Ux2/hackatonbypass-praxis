"""Precision harness of the prices module (plan, section 10): are the detectors generic or
memorized from the official dataset?

For each seed of the kit generator:
1. generates a new dataset and saves the truth of the scenarios (GUARDAR_ESCENARIOS);
2. injects a "wrongly loaded price" in a random SKU and window (the generator does not produce it; it imitates
   the hidden-scenario candidate) to also measure that detector;
3. runs the detectors at 2026-09-30 and compares the Inbox with the truth: precision, recall and extra
   alerts (overfitting to noise = false alarms; underfitting = scenarios it does not see);
4. measures on which simulated day each scenario appears and that there are no alerts in a quiet period.

Usage from backend/ (takes ~20 s per seed):
    uv run python -m evaluation.prices_harness --seeds 7 11 23 42 101
"""

from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import subprocess
import sys
from datetime import date as Date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from contracts.alert import Inbox  # noqa: E402
from prices import config, detectors  # noqa: E402
from prices.queries import Record  # noqa: E402
from prices.source import SourceDuckDB  # noqa: E402

KIT = Path(os.environ.get("KIT_DIR", ROOT.parent / "data" / "Kit_Equipos"))
CUTOFF = Date(2026, 9, 30)


def generate(seed: int, destination: Path) -> dict:
    csv = destination / "datos" / "csv"
    scenarios = destination / "escenarios.json"
    if not scenarios.exists():
        csv.mkdir(parents=True, exist_ok=True)
        env = {**os.environ, "SEMILLA": str(seed), "SALIDA": str(csv), "GUARDAR_ESCENARIOS": str(scenarios)}
        generator = KIT / "generador" / "generar_dataset.py"
        if not generator.exists():
            raise FileNotFoundError(f"No está el generador del kit en {generator}")
        # The kit generator uses pandas 2; it is run isolated so as not to depend on the backend environment.
        command = (["uv", "run", "--no-project", "--with", "pandas<3", "--with", "numpy", "python", str(generator)]
                   if shutil.which("uv") else [sys.executable, str(generator)])
        subprocess.run(command, env=env, check=True, capture_output=True)
        for ref in ("ref_topes_descuento.csv", "ref_margen_minimo_linea.csv"):
            shutil.copy(KIT / "datos" / "csv" / ref, csv / ref)
        inject_wrongly_loaded_price(seed, csv, scenarios)
    return json.loads(scenarios.read_text(encoding="utf-8"))


def inject_wrongly_loaded_price(seed: int, csv: Path, scenarios: Path) -> None:
    import pandas as pd

    rnd = random.Random(seed * 7919)
    # Raw kit files: they keep the original (Spanish) column names.
    det = pd.read_csv(csv / "pedidos_detalle.csv")
    ped = pd.read_csv(csv / "pedidos.csv", usecols=["pedido_id", "fecha"])
    det = det.merge(ped, on="pedido_id")
    start = Date(2026, 8, 1) + timedelta(days=rnd.randint(0, 40))
    end = start + timedelta(days=13)
    candidates = det[(det.fecha >= start.isoformat()) & (det.fecha <= end.isoformat())].sku.value_counts()
    sku = rnd.choice(list(candidates[candidates >= 15].index))
    factor = round(rnd.uniform(0.55, 0.8), 3)
    m = (det.sku == sku) & (det.fecha >= start.isoformat()) & (det.fecha <= end.isoformat())
    det.loc[m, "precio_unitario"] = (det.loc[m, "precio_lista"] * factor).round(0)
    det.loc[m, "valor_neto"] = (det.loc[m, "cantidad"] * det.loc[m, "precio_unitario"] * (1 - det.loc[m, "descuento_pct"] / 100)).round(0)
    det.drop(columns=["fecha"]).to_csv(csv / "pedidos_detalle.csv", index=False)
    data = json.loads(scenarios.read_text(encoding="utf-8"))
    data["loaded_wrongly_price"] = {"sku": sku, "since": start.isoformat(), "until": end.isoformat(),
                                   "factor": factor, "lines": int(m.sum())}
    scenarios.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def first_day(reg: Record, detector, key: str, since: Date, days: int = 21) -> Date | None:
    for i in range(days):
        d = since + timedelta(days=i)
        if any(a.cause_key == key and a.inbox == Inbox.inbox for a in detector(reg, d)):
            return d
    return None


def evaluate(seed: int, folder: Path) -> dict:
    v = generate(seed, folder)
    reg = Record(SourceDuckDB(folder))
    pm = v["loaded_wrongly_price"]
    truth = {f"supplier:{v['s1_supplier']}": (detectors.supplier_cost_rise, Date.fromisoformat(v["s1_date"])),
              f"salesperson:{v['s4_salesperson']}": (detectors.salesperson_discounts, Date.fromisoformat(v["s4_from"])),
              f"sku:{pm['sku']}:price": (detectors.price_vs_list, Date.fromisoformat(pm["since"]))}
    alerts = detectors.detect(reg, CUTOFF)
    inbox = {a.cause_key for a in alerts if a.inbox == Inbox.inbox}
    tp, fp, fn = inbox & truth.keys(), inbox - truth.keys(), truth.keys() - inbox
    calm = min(d for _, d in truth.values()) - timedelta(days=7)
    calm_false = sorted(a.cause_key for a in detectors.detect(reg, calm) if a.inbox == Inbox.inbox)
    delay = {}
    for key, (detector, since) in truth.items():
        d = first_day(reg, detector, key, since)
        delay[key] = (d - since).days if d else None
    return {"seed": seed, "true": sorted(tp), "positive_false": sorted(fp), "not_detected": sorted(fn),
            "digest": sum(1 for a in alerts if a.inbox == Inbox.digest),
            "days_until_detect": delay, "calm_day": calm.isoformat(),
            "false_in_calm_period": calm_false}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, nargs="+", default=[7, 11, 23, 42, 101])
    ap.add_argument("--folder", default=str(ROOT.parent / "data" / "evaluacion"))
    ap.add_argument("--min-precision", type=float, default=0.9)
    args = ap.parse_args(argv)
    results = [evaluate(s, Path(args.folder) / f"semilla_{s}") for s in args.seeds]
    tp = sum(len(r["true"]) for r in results)
    fp = sum(len(r["positive_false"]) + len(r["false_in_calm_period"]) for r in results)
    fn = sum(len(r["not_detected"]) for r in results)
    precision, recall = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
    print(f"{'seed':>8} {'detected':>11} {'fakes':>7} {'lost':>9} {'digest':>7}  días hasta detectar")
    for r in results:
        print(f"{r['seed']:>8} {len(r['true']):>11} {len(r['positive_false']) + len(r['false_in_calm_period']):>7} "
              f"{len(r['not_detected']):>9} {r['digest']:>7}  {r['days_until_detect']}")
    print(f"\nPrecisión {precision:.0%} · recall {recall:.0%} · umbrales de política sin ajustar al dataset "
          f"(alza > {config.COST_RISE_THRESHOLD:.0%}, {config.PENALTY_CONSECUTIVE_WEEKS} semanas)")
    report = Path(args.folder) / "prices_report.json"
    report.write_text(json.dumps({"precision": precision, "recall": recall, "seeds": results},
                                  ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Reporte: {report}")
    return 0 if recall == 1 and precision >= args.min_precision else 1


if __name__ == "__main__":
    sys.exit(main())
