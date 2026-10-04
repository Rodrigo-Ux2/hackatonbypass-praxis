"""Genera un archivo de datos para la API con las alertas y Decision Packages REALES del módulo de precios.

Uso desde backend/:
    KIT_DIR=../data/Kit_Equipos uv run python herramientas/generar_datos_precios.py --corte 2026-09-30 --combinar
    CENTINELA_DATOS_EJEMPLO=plataforma/datos_precios.json uv run uvicorn plataforma.app:app --reload --port 8000

--combinar agrega las alertas de ejemplo de los otros dominios (las que tienen la misma clave de causa que
una alerta de este módulo se reemplazan por la real). El archivo generado no se versiona.
"""

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from contratos.alerta import CambioEstado, EstadoAlerta
from precios.servicio import ModuloPrecios

ap = argparse.ArgumentParser()
ap.add_argument("--corte", default="2026-09-30")
ap.add_argument("--combinar", action="store_true", help="incluir las alertas de ejemplo de otros dominios")
ap.add_argument("--salida", default=str(RAIZ / "plataforma" / "datos_precios.json"))
ap.add_argument("--con-digest", action="store_true", help="proponer también las alertas del Digest")
args = ap.parse_args()

corte = date.fromisoformat(args.corte)
m = ModuloPrecios()
alertas, paquetes = [], []
for a in m.detectar(corte):
    if a.bandeja.value == "bandeja" or args.con_digest:
        res = m.proponer(a)
        ahora = datetime.now(timezone.utc)
        a.historial_estados += [CambioEstado(estado=EstadoAlerta.en_analisis, actor="orquestador", en=ahora)]
        if res.evidencia_suficiente:
            a.estado = EstadoAlerta.propuesta
            paquetes.append(res.paquete.model_dump(mode="json"))
        else:
            a.estado = EstadoAlerta.evidencia_insuficiente
        a.historial_estados.append(CambioEstado(estado=a.estado, actor="orquestador", en=ahora))
    alertas.append(a.model_dump(mode="json"))
    print(f"{a.alert_id} {a.tipo.value:26s} {a.severidad.value:8s} {a.bandeja.value:8s} {a.estado.value:12s} {a.titulo}")

consultas = [c.model_dump(mode="json") for c in m.consultas.values()]
if args.combinar:
    ejemplo = json.loads((RAIZ / "plataforma" / "datos_ejemplo.json").read_text(encoding="utf-8"))
    propias = {a["clave_causa"] for a in alertas}
    otras = [a for a in ejemplo["alertas"] if a["clave_causa"] not in propias]
    ids = {a["alert_id"] for a in otras}
    alertas = otras + alertas
    paquetes = [p for p in ejemplo["paquetes"] if p["alert_id"] in ids] + paquetes
    consultas = ejemplo["consultas"] + consultas

Path(args.salida).write_text(json.dumps({
    "aviso": f"Alertas del módulo de precios al {args.corte}" + (" combinadas con datos de ejemplo" if args.combinar else ""),
    "fecha_corte": args.corte, "alertas": alertas, "paquetes": paquetes, "consultas": consultas},
    ensure_ascii=False, indent=1), encoding="utf-8")
print(f"\n{len(alertas)} alertas, {len(paquetes)} paquetes → {args.salida}")
