"""Real run with Claude and Postgres for one alert (A-0001 by default). It spends real tokens.

Usage from backend/:  uv run --env-file ../.env python tools/try_analysis.py A-0001
"""

import sys

from contracts.alert import AlertStatus
from core.app import store, orchestrator


def main(alert_id: str) -> int:
    if orchestrator is None:
        print("Falta ANTHROPIC_API_KEY o DATABASE_URL en el entorno (.env).")
        return 2
    store.change_status(alert_id, AlertStatus.in_analysis, "prueba-manual")
    orchestrator.analyze(alert_id)
    print(f"Estado final: {store.alerts[alert_id].status}")
    for event in store.event_log:
        if event.type in ("agent_error", "insufficient_evidence", "decider_unavailable"):
            print(f"{event.type}: {event.data}")
    package = store.packages.get(alert_id)
    if package is None:
        return 1
    print(f"Resumen: {package.summary}")
    for alternative in package.alternatives:
        mark = " (recomendada)" if alternative.action_id == package.recommendation.action_strategist_id else ""
        amount = f"{alternative.expected_impact.amount_cop:,}".replace(",", ".")
        print(f"- {alternative.action_id}{mark}: $ {amount} · {alternative.allowed_by}")
    decider = package.recommendation.decider
    print(f"Decisor: {decider.action_id if decider else 'sin respuesta'} · discrepancia: {package.recommendation.discrepancy}")
    print(f"Cifras verificadas: {package.verification.verified_figures}")
    print(f"Modelos: {', '.join(package.traces.models)} · tokens: {package.traces.tokens} · costo: US$ {package.traces.cost_usd}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "A-0001"))
