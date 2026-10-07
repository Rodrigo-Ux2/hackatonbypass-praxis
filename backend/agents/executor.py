"""Guardrails and sandbox execution: no action touches real systems."""

from datetime import datetime, timedelta, timezone
from typing import Any

from agents.actions import rows, by_name
from contracts.alert import Alert
from contracts.query import RecordedQuery
from contracts.package import Alternative
from core.store import Store

IMMUTABLE = ("customer_id", "salesperson_id", "offer", "supplier_id", "sku", "skus", "line", "list_prices",
              "warehouse_id", "quantity")


class ActionNotAllowed(Exception):
    pass


def validate(alternative: Alternative, parameters: dict[str, Any]) -> None:
    surplus = set(parameters) - set(alternative.parameters)
    if surplus:
        raise ActionNotAllowed(f"Parámetros no permitidos: {', '.join(sorted(surplus))}")
    for key in IMMUTABLE:
        if key in alternative.parameters and parameters.get(key) != alternative.parameters[key]:
            raise ActionNotAllowed(f"No se puede cambiar {key} de la acción propuesta")
    if alternative.steps:
        seen=set()
        for step in alternative.steps:
            if step.step_id in seen or any(d not in seen for d in step.depends_of):
                raise ActionNotAllowed('Dependencias inválidas o pasos duplicados')
            if step.type not in ('contact_draft','task','commercial_condition','draft_offer'):
                raise ActionNotAllowed('Tipo de paso no permitido')
            seen.add(step.step_id)
        if set(parameters) != set(alternative.parameters):
            raise ActionNotAllowed('Faltan parámetros de la acción')
        if not isinstance(parameters.get('note'),str) or len(parameters['note'])>1000:
            raise ActionNotAllowed('La nota debe ser texto de hasta 1000 caracteres')
        term=parameters.get('term_days')
        if isinstance(term,bool) or not isinstance(term,int) or not 1<=term<=30:
            raise ActionNotAllowed('El plazo debe estar entre 1 y 30 días')


def _format_cop(amount: int) -> str:
    return "$ " + f"{amount:,}".replace(",", ".")


def _artifacts(alert: Alert, alternative: Alternative, parameters: dict[str, Any],
                queries: dict[str, RecordedQuery]) -> list[dict[str, Any]]:
    customer = parameters.get("customer_id", alert.entity.entity_id)
    since = alert.simulated_date.isoformat()
    if alternative.steps:
        return [{'step_id':p.step_id,'type':p.type,'owner':p.owner,
                 'description':p.description,'depends_of':p.depends_of,'status':'draft',
                  'note':parameters['note'],
                  **({'offer':parameters['offer']} if p.type=='draft_offer' and 'offer' in parameters else {}),
                 'expires':(alert.simulated_date+timedelta(days=parameters['term_days'])).isoformat()}
                for p in alternative.steps]
    task = {"type": "task", "owner": alternative.owner, "description": alternative.description,
             "expires": (alert.simulated_date + timedelta(days=2)).isoformat()}
    if alternative.action_id == "payment_reminder":
        overdue = rows(by_name(queries, "customer_exposure"))[0]["overdue_balance_cop"]
        return [{"type": "email_draft", "para": f"Cliente {customer}", "copy": "Vendedor responsable",
                 "asunto": "Recordatorio de pago",
                 "body": (f"Estimado cliente: a la fecha registramos un saldo vencido de {_format_cop(overdue)}. "
                            "Le agradecemos ponerse al día o contactarnos para acordar un plan de pago.")}]
    if alternative.action_id == "cash_only_orders":
        return [{"type": "commercial_condition", "customer_id": customer, "condition": "cash_only", "since": since}, task]
    if alternative.action_id == "dispatches_block":
        return [{"type": "commercial_condition", "customer_id": customer, "condition": "dispatches_bloqueados", "since": since}, task]
    return [task]


def execute(store: Store, alert: Alert, alternative: Alternative, parameters: dict[str, Any],
             queries: dict[str, RecordedQuery]) -> dict[str, Any]:
    key = f"{alert.alert_id}:{alternative.action_id}"
    if alternative.steps or (alert.alert_id in store.packages and store.packages[alert.alert_id].analysis_id):
        package=store.packages[alert.alert_id]
        key=f'{key}:v{package.package_version}'
    if key in store.sandbox:  # idempotent per alert and action
        return store.sandbox[key]
    artifacts = _artifacts(alert, alternative, parameters, queries)
    for i, artifact in enumerate(artifacts):
        artifact.setdefault('step_id', f'{alternative.action_id}-{i}')
        artifact.setdefault('status', 'draft')
        artifact.setdefault('owner', alternative.owner)
        artifact.setdefault('depends_of', [artifacts[i-1]['step_id']] if i else [])
    result = {"key": key, "action_id": alternative.action_id, 'alert_id':alert.alert_id,
                 'simulated_date':str(store.simulated_date),  # result verification counts from here
                 'package_version':store.packages[alert.alert_id].package_version if alert.alert_id in store.packages else None,
                 "artifacts": artifacts,
                 "executed_at": datetime.now(timezone.utc).isoformat()}
    store.sandbox[key] = result
    return result
